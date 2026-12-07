"""Run with python tests/test_map_data_examples.py -v from the repository root.

For the optional schema check, install the development dependency with
python -m pip install "jsonschema>=4.18".
"""

from copy import deepcopy
import json
from pathlib import Path
import re
import unittest
from xml.etree import ElementTree
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
STANDARD = ROOT / "standards/map-data/v0.1"
LINKED = STANDARD / "examples/linked.zip"
MINIMAL = ROOT / "tests/fixtures/map-data/v0.1/minimal.zip"


def read_manifest(package):
    with ZipFile(package) as archive:
        return json.loads(archive.read("manifest.json"))


def validate_category_parents(categories, builtin_ids=()):
    """Check each declared parent chain after the record shapes have been validated."""
    resolved = set(builtin_ids)
    for category_id in categories:
        current = category_id
        chain = set()
        while current is not None and current not in resolved:
            if current in chain:
                raise ValueError(f"category cycle at {current}")
            if current not in categories:
                raise ValueError(f"unknown parent {current}")
            chain.add(current)
            current = categories[current].get("parentId")
        resolved.update(chain)


class MapDataExamplesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.readme = (STANDARD / "README.md").read_text(encoding="utf-8")
        cls.linked = read_manifest(LINKED)
        blocks = re.findall(r"^```json\n(.*?)^```$", cls.readme, re.MULTILINE | re.DOTALL)
        cls.documented_examples = [json.loads(block) for block in blocks]

    def test_documented_beacon_is_the_complete_packaged_record(self):
        points = {point["id"]: point for point in self.linked["points"]}
        self.assertIn(points["beacon"], self.documented_examples)

    def test_documented_custom_categories_match_the_packaged_gate(self):
        categories = self.linked["customCategories"]
        self.assertEqual(categories, {
            "harbor:access": {"name": "港区通行"},
            "harbor:service-entry": {"name": "服务道入口", "parentId": "harbor:access"},
        })
        self.assertIn(categories, [block.get("customCategories") for block in self.documented_examples])
        gate = next(point for point in self.linked["points"] if point["id"] == "gate")
        self.assertEqual(gate["type"], "harbor:service-entry")
        self.assertEqual(self.linked["dataVersion"], "4")

    def test_readme_includes_all_three_image_captions(self):
        links = self.linked["pointImages"]
        self.assertEqual(len(links), 3)
        for link in links:
            with self.subTest(point=link["pointId"], image=link["imageId"]):
                self.assertTrue(link["caption"])
                self.assertIn(link["caption"], self.readme)

    def test_embedded_previews_match_package_images(self):
        embeds = re.findall(r"!\[[^\]]*\]\(([^)]+)\)", self.readme)
        with ZipFile(LINKED) as archive:
            for asset in ("assets/beacon-detail.png", "assets/quay-overview.png",
                          "assets/icons/landmark.svg", "assets/icons/beacon.svg"):
                with self.subTest(image=asset):
                    preview = f"examples/preview/{Path(asset).name}"
                    self.assertIn(preview, embeds)
                    self.assertEqual((STANDARD / preview).read_bytes(), archive.read(asset))

    def test_landmark_icon_is_shared_by_category_and_overridden_only_for_beacon(self):
        points = {point["id"]: point for point in self.linked["points"]}
        category_icons = self.linked["categoryIcons"]
        warehouse, beacon, gate = (points[key] for key in ("warehouse", "beacon", "gate"))

        self.assertIn(category_icons, [block.get("categoryIcons") for block in self.documented_examples])
        self.assertEqual(warehouse["type"], "landmark")
        self.assertNotIn("icon", warehouse)
        self.assertEqual(category_icons[warehouse["type"]], "assets/icons/landmark.svg")
        self.assertEqual(beacon["type"], warehouse["type"])
        self.assertEqual(beacon["icon"], "assets/icons/beacon.svg")
        self.assertNotIn("icon", gate)
        self.assertNotIn(gate["type"], category_icons)

    def test_packaged_svg_icons_contain_distinct_artwork(self):
        graphical_elements = {"path", "circle", "ellipse", "rect", "line", "polygon", "polyline", "text", "use", "image"}
        with ZipFile(LINKED) as archive:
            artwork = []
            for name in ("landmark", "beacon"):
                svg = ElementTree.fromstring(archive.read(f"assets/icons/{name}.svg"))
                self.assertEqual(svg.tag, "{http://www.w3.org/2000/svg}svg", name)
                shapes = [(node.tag, node.attrib, node.text) for node in svg.iter()
                          if node.tag.rsplit("}", 1)[-1] in graphical_elements]
                self.assertTrue(shapes, name)
                artwork.append(shapes)
            self.assertNotEqual(artwork[0], artwork[1])

    def test_only_gallery_links_count_toward_photo_coverage(self):
        self.assertCountEqual([p["id"] for p in self.linked["points"]], ["beacon", "warehouse", "gate"])
        images = {image["id"]: image["path"] for image in self.linked["images"]}
        self.assertEqual(images, {"beacon-detail": "assets/beacon-detail.png",
                                  "quay-overview": "assets/quay-overview.png"})
        self.assertCountEqual(
            [(rel["pointId"], rel["imageId"]) for rel in self.linked["pointImages"]],
            [("beacon", "beacon-detail"), ("beacon", "quay-overview"), ("gate", "quay-overview")],
        )

    def test_minimal_fixture_has_a_coordinate_only_point(self):
        manifest = read_manifest(MINIMAL)
        self.assertNotIn("customCategories", manifest)
        points = manifest["points"]
        self.assertEqual(len(points), 1)
        self.assertEqual(set(points[0]), {"id", "position"})
        self.assertEqual(set(points[0]["position"]), {"x", "z"})


class MapDataCategoryTreeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.builtins = json.loads((STANDARD / "builtin-categories.json").read_text(encoding="utf-8"))

    def test_catalog_matches_schema_reserved_ids_and_forms_a_forest(self):
        schema = json.loads((STANDARD / "map-package.schema.json").read_text(encoding="utf-8"))
        self.assertCountEqual(self.builtins.keys(), schema["$defs"]["builtinCategoryId"]["enum"])
        self.assertEqual(self.builtins["spawn.pmc"]["parentId"], "spawn")
        self.assertEqual(self.builtins["extract.scav"]["parentId"], "extract")
        validate_category_parents(self.builtins)

    def test_packaged_categories_resolve_locally(self):
        for package in (LINKED, MINIMAL):
            with self.subTest(package=package.name):
                validate_category_parents(read_manifest(package).get("customCategories", {}), self.builtins)

    def test_forward_parent_references_can_end_at_a_builtin_or_custom_root(self):
        categories = {"leaf": {"name": "子类", "parentId": "middle"},
                      "middle": {"name": "中间层", "parentId": "local-root"},
                      "local-root": {"name": "根"}}
        validate_category_parents(categories, self.builtins)
        categories["local-root"]["parentId"] = "spawn.pmc"
        validate_category_parents(categories, self.builtins)

    def test_parent_from_another_package_is_unresolved(self):
        validate_category_parents({"other-root": {"name": "另一个包的类别"}}, self.builtins)
        categories = {"leaf": {"name": "子类", "parentId": "other-root"}}
        with self.assertRaisesRegex(ValueError, "unknown parent other-root"):
            validate_category_parents(categories, self.builtins)

    def test_self_parent_and_multi_node_cycles_are_invalid(self):
        for parents in ({"a": "a"}, {"leaf": "a", "a": "b", "b": "c", "c": "a"}):
            with self.subTest(parents=parents), self.assertRaisesRegex(ValueError, "category cycle"):
                validate_category_parents({k: {"name": k, "parentId": v} for k, v in parents.items()}, self.builtins)


class MapDataSchemaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from jsonschema import Draft202012Validator
        except ModuleNotFoundError as error:
            if error.name == "jsonschema":
                raise unittest.SkipTest("Install jsonschema for Draft 2020-12 validation") from error
            raise

        schema = json.loads((STANDARD / "map-package.schema.json").read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        cls.validator = Draft202012Validator(schema)
        cls.builtins = json.loads((STANDARD / "builtin-categories.json").read_text(encoding="utf-8"))

    def test_manifests_match_v01_schema(self):
        for package in (LINKED, MINIMAL):
            with self.subTest(package=package.name):
                self.validator.validate(read_manifest(package))

    def test_previous_draft_manifest_without_icons_still_validates(self):
        data = read_manifest(LINKED)
        data.pop("customCategories")
        data.pop("categoryIcons")
        for point in data["points"]:
            point.pop("icon", None)
        self.validator.validate(data)

    def test_builtin_types_and_icons_work_without_category_declarations(self):
        data = read_manifest(MINIMAL)
        data["points"][0]["type"] = "spawn.pmc"
        data["categoryIcons"] = {"spawn.pmc": "icons/spawn.png"}
        self.validator.validate(data)

    def test_custom_only_package_allows_shared_names_and_optional_icons(self):
        data = read_manifest(MINIMAL)
        data["customCategories"] = {"author.group": {"name": "地点"},
                                    "author.item": {"name": "地点", "parentId": "author.group"}}
        data["points"][0]["type"] = "author.item"
        self.validator.validate(data)
        data["categoryIcons"] = {"author.item": "icons/item.svg"}
        self.validator.validate(data)

    def test_catalog_records_are_valid_but_their_ids_cannot_be_redeclared(self):
        data = read_manifest(MINIMAL)
        for category_id, record in self.builtins.items():
            with self.subTest(category_id=category_id):
                data["points"][0]["type"] = category_id
                data["customCategories"] = {"author.copy": record}
                self.validator.validate(data)
                data["customCategories"] = {category_id: record}
                self.assertFalse(self.validator.is_valid(data))
        for record in ({"name": "另起名称"}, {"name": self.builtins["landmark"]["name"], "parentId": "extract"}):
            with self.subTest(record=record):
                data["customCategories"] = {"landmark": record}
                self.assertFalse(self.validator.is_valid(data))

    def test_custom_categories_require_valid_ids_names_and_record_fields(self):
        data = read_manifest(MINIMAL)
        for categories in ([], {"bad id": {"name": "地点"}}, {"author": "地点"}, {"author": {}},
                           {"author": {"name": None}}, {"author": {"name": ""}}, {"author": {"name": " \t"}},
                           {"author": {"name": "地点", "parentId": "bad id"}},
                           {"author": {"name": "地点", "icon": "pin.svg"}}):
            with self.subTest(categories=categories):
                data["customCategories"] = categories
                self.assertFalse(self.validator.is_valid(data))

    def test_optional_icons_can_be_declared_independently(self):
        data = read_manifest(MINIMAL)
        self.assertNotIn("type", data["points"][0])
        self.assertNotIn("categoryIcons", data)
        data["points"][0]["icon"] = "icons/pin.PNG"
        self.validator.validate(data)

        data["points"][0].pop("icon")
        data["points"][0]["type"] = "author:place"
        data["categoryIcons"] = {"author:place": "icons/place.png"}
        self.validator.validate(data)

    def test_category_icons_require_type_ids(self):
        data = read_manifest(MINIMAL)
        for key in ("", "-landmark", "land mark", "place/warehouse"):
            with self.subTest(key=key):
                data["categoryIcons"] = {key: "icons/landmark.svg"}
                self.assertFalse(self.validator.is_valid(data))

    def test_category_and_point_icons_require_local_svg_or_png_paths(self):
        minimal = read_manifest(MINIMAL)
        for path in (None, "", {"path": "pin.svg"}, "pin", "icons/.svg", "pin.webp", "../pin.svg",
                     "/pin.png", "icons\\pin.svg", "icons/con.svg", "https://example.invalid/pin.png"):
            for field in ("categoryIcons", "icon"):
                with self.subTest(field=field, path=path):
                    data = deepcopy(minimal)
                    if field == "categoryIcons":
                        data[field] = {"landmark": path}
                    else:
                        data["points"][0][field] = path
                    self.assertFalse(self.validator.is_valid(data))


if __name__ == "__main__":
    unittest.main()
