"""Conformance checks for optional item catalogs and point-to-item references."""

import json
from pathlib import Path
import re
import unittest
from xml.etree import ElementTree
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
STANDARD = ROOT / "standards/map-data/v0.1"
FACTORY = STANDARD / "examples/factory.zip"
MINIMAL = ROOT / "tests/fixtures/map-data/v0.1/minimal.zip"


def manifest(package):
    with ZipFile(package) as archive:
        return json.loads(archive.read("manifest.json"))


def validate_item_references(data):
    catalog = data.get("items", {})
    for point in data["points"]:
        for item_id in point.get("candidateItemIds", []):
            if item_id not in catalog:
                raise ValueError(f"{point['id']} references unknown item {item_id}")


def item_matches(points, selected_ids):
    """Reference result: the matching item IDs at each distinct point."""
    result = {}
    for point in points:
        matched = selected_ids.intersection(point.get("candidateItemIds", []))
        if matched:
            result[point["id"]] = matched
    return result


class ItemCandidatesTest(unittest.TestCase):
    def test_documented_catalog_and_cabinet_match_the_manifest(self):
        data = manifest(FACTORY)
        readme = (STANDARD / "README.md").read_text(encoding="utf-8")
        blocks = [json.loads(block) for block in re.findall(r"^```json\n(.*?)^```$", readme, re.M | re.S)]
        cabinet = next(p for p in data["points"] if p["id"] == "tool-cabinet")
        self.assertIn({"items": data["items"]}, blocks)
        self.assertIn({key: cabinet[key] for key in ("id", "candidateItemIds")}, blocks)

    def test_factory_item_names_and_packaged_icons(self):
        data = manifest(FACTORY)
        validate_item_references(data)
        with ZipFile(FACTORY) as archive:
            for item_id, name in (("battery", "电池"), ("tape", "胶带")):
                with self.subTest(item_id=item_id):
                    item = data["items"][item_id]
                    self.assertEqual(item["name"], name)
                    self.assertEqual(item["icon"], f"assets/icons/{item_id}.svg")
                    svg = ElementTree.fromstring(archive.read(item["icon"]))
                    self.assertEqual(svg.tag, "{http://www.w3.org/2000/svg}svg")

    def test_factory_normal_view_and_item_selections(self):
        data = manifest(FACTORY)
        loot = [p for p in data["points"] if p.get("type") == "factory:loose-loot"]
        self.assertCountEqual([p["id"] for p in loot], ["tool-cabinet", "unsorted-supplies"])
        unknown = next(p for p in loot if p["id"] == "unsorted-supplies")
        self.assertNotIn("candidateItemIds", unknown)
        for selected in ({"battery"}, {"tape"}, {"battery", "tape"}):
            with self.subTest(selected=selected):
                self.assertEqual(item_matches(data["points"], selected), {"tool-cabinet": selected})
        self.assertEqual(item_matches(data["points"], {"unlisted"}), {})

    def test_distinct_points_with_shared_coordinates_and_same_named_items(self):
        data = manifest(MINIMAL)
        data["items"] = {"battery": {"name": "电池"}, "spare": {"name": "电池"}}
        point = dict(data["points"][0], candidateItemIds=["battery", "spare"])
        data["points"] = [point, dict(point, id="second", candidateItemIds=["spare"])]
        validate_item_references(data)
        self.assertEqual(item_matches(data["points"], {"battery"}), {point["id"]: {"battery"}})
        self.assertEqual(item_matches(data["points"], {"battery", "spare"}),
                         {point["id"]: {"battery", "spare"}, "second": {"spare"}})

    def test_only_explicit_item_references_need_a_catalog_entry(self):
        data = manifest(MINIMAL)
        validate_item_references(data)
        data["points"][0]["candidateItemIds"] = []
        validate_item_references(data)
        data["points"][0]["candidateItemIds"] = ["battery"]
        for items in ({}, {"other": {"name": "battery"}}):
            with self.subTest(items=items), self.assertRaisesRegex(ValueError, "unknown item battery"):
                validate_item_references(dict(data, items=items))
        validate_item_references(dict(data, items={"battery": {}}))

    def test_catalog_and_candidate_shapes(self):
        try:
            from jsonschema import Draft202012Validator
        except ModuleNotFoundError as error:
            if error.name == "jsonschema":
                self.skipTest("Install jsonschema for Draft 2020-12 validation")
            raise
        schema = json.loads((STANDARD / "map-package.schema.json").read_text(encoding="utf-8"))
        validator = Draft202012Validator(schema)
        data = manifest(MINIMAL)
        point = data["points"][0]
        for items in ({}, {"battery": {}}, {"battery": {"icon": "icons/cell.png"}}):
            with self.subTest(items=items):
                validator.validate(dict(data, items=items, points=[dict(point, candidateItemIds=list(items))]))
        for items in ([], {"bad id": {}}, {"battery": "电池"}, {"battery": {"name": " "}},
                      {"battery": {"icon": "../cell.png"}}, {"battery": {"other": "name"}}):
            with self.subTest(items=items):
                self.assertFalse(validator.is_valid(dict(data, items=items)))
        for ids in ("battery", ["battery", "battery"], [None], ["bad id"]):
            with self.subTest(ids=ids):
                self.assertFalse(validator.is_valid(dict(data, points=[dict(point, candidateItemIds=ids)])))


if __name__ == "__main__":
    unittest.main()
