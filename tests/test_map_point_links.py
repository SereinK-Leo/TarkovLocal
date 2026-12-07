"""Reference checks for directed point links within a package map."""

import json
import re
import unittest
from zipfile import ZipFile

from test_map_modes import FACTORY, MINIMAL, STANDARD, manifest


def resolve_links(data):
    points = {point["id"]: point for point in data["points"]}
    map_ids = {point_id: point.get("mapId", data["maps"][0]["id"])
               for point_id, point in points.items()}
    result = {}
    for point_id, point in points.items():
        resolved = {}
        for link in point.get("links", []):
            target = link["targetPointId"]
            key = (link["kind"], target)
            if target == point_id or map_ids.get(target) != map_ids[point_id] or key in resolved:
                raise ValueError(f"Invalid link from {point_id} to {target}")
            resolved[key] = points[target]
        result[point_id] = resolved
    return result


class PointLinksTest(unittest.TestCase):
    def test_factory_link_resolves_right_switch_even_after_change(self):
        data = manifest(FACTORY)
        points = {point["id"]: point for point in data["points"]}
        switch = points["power-switch"]
        other = points["process-power-switch"]
        self.assertEqual(switch["name"], other["name"])
        self.assertNotEqual(switch["position"], other["position"])
        for name, position in ((switch["name"], switch["position"]), ("配电间主开关", {"x": 9, "z": 30})):
            with self.subTest(name=name):
                switch.update(name=name, position=position)
                links = resolve_links(data)
                self.assertIs(links["freight-gate"][("requires", "power-switch")], switch)
                self.assertEqual(links["freight-gate"][("requires", "power-switch")]["position"], position)
                self.assertEqual(links["power-switch"], {})
                self.assertEqual(links["east-service-exit"], {})
                self.assertTrue(points["east-service-exit"]["note"])

    def test_documented_link_matches_offline_package(self):
        data = manifest(FACTORY)
        with ZipFile(FACTORY) as archive:
            self.assertIsNone(archive.testzip())
        readme = (STANDARD / "README.md").read_text(encoding="utf-8")
        blocks = [json.loads(block) for block in re.findall(r"^\x60\x60\x60json\n(.*?)^\x60\x60\x60$", readme, re.M | re.S)]
        gate = next(point for point in data["points"] if point["id"] == "freight-gate")
        self.assertIn({key: gate[key] for key in ("id", "links")}, blocks)

    def test_forward_and_reciprocal_links_are_independent(self):
        data = manifest(MINIMAL)
        first = data["points"][0]
        second = dict(first, id="second")
        data["points"].append(second)
        first["links"] = [{"kind": "related", "targetPointId": second["id"]}]
        self.assertIs(resolve_links(data)[first["id"]][("related", second["id"])], second)
        self.assertEqual(resolve_links(data)[second["id"]], {})
        second["links"] = [{"kind": "related", "targetPointId": first["id"]}]
        self.assertIs(resolve_links(data)[second["id"]][("related", first["id"])], first)

    def test_links_reject_missing_self_cross_map_and_duplicate_targets(self):
        for case in ("missing", "self", "cross-map", "duplicate"):
            with self.subTest(case=case):
                data = manifest(FACTORY)
                points = {point["id"]: point for point in data["points"]}
                gate = points["freight-gate"]
                if case == "missing":
                    gate["links"][0]["targetPointId"] = "missing"
                elif case == "self":
                    gate["links"][0]["targetPointId"] = gate["id"]
                elif case == "cross-map":
                    data["maps"].append(dict(data["maps"][0], id="other-map"))
                    for point in data["points"]:
                        point["mapId"] = "factory"
                    points["power-switch"]["mapId"] = "other-map"
                else:
                    gate["links"].append(dict(gate["links"][0], label="打开另一个入口"))
                target = gate["links"][0]["targetPointId"]
                with self.assertRaisesRegex(ValueError, f"freight-gate to {target}"):
                    resolve_links(data)

    def test_point_links_schema(self):
        try:
            from jsonschema import Draft202012Validator
        except ModuleNotFoundError as error:
            if error.name == "jsonschema":
                self.skipTest("Install jsonschema for Draft 2020-12 validation")
            raise
        schema = json.loads((STANDARD / "map-package.schema.json").read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)
        validator.validate(manifest(FACTORY))
        data = manifest(MINIMAL)
        point = data["points"][0]
        validator.validate(data)
        link = {"kind": "related", "targetPointId": "switch"}
        for valid in ([], [link]):
            with self.subTest(valid=valid):
                point["links"] = valid
                validator.validate(data)
        for invalid in (None, link, [{"kind": "requires"}], [dict(link, kind="unknown")],
                        [dict(link, targetPointId="  ")], [dict(link, label=" ")],
                        [dict(link, mapId="other")], [link, link]):
            with self.subTest(invalid=invalid):
                point["links"] = invalid
                self.assertFalse(validator.is_valid(data))
