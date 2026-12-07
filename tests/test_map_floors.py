"""Conformance checks for height-based floor inference and map styles."""

import json
import struct
import unittest
from xml.etree import ElementTree
from zipfile import ZipFile

from test_map_modes import FACTORY, STANDARD, manifest, matches, selections


def resolved_floors(point, map_row):
    if point.get("floorIds"):
        return point["floorIds"]
    height = point["position"].get("y")
    if height is None:
        return []
    matches_height = []
    for floor in map_row.get("floors", []):
        if "heightRange" in floor:
            lower, upper = floor["heightRange"]
            if lower <= height < upper:
                matches_height.append(floor["id"])
    return matches_height if len(matches_height) == 1 else []


def available_maps(data, map_id, mode, scene, floor_id):
    return [row for row in data["baseMaps"] if row["mapId"] == map_id
            and matches(row, mode, scene)
            and (floor_id is None or not row.get("floorIds") or floor_id in row["floorIds"])]


def select_base(rows, preferred, floor_id):
    for style in dict.fromkeys((preferred, "abstract", "satellite", None)):
        matching = [row for row in rows if row.get("style") == style]
        if matching:
            if floor_id is None:
                return next((row for row in matching if not row.get("floorIds")), matching[0])
            return matching[0]
    return None


def validate_floor_coverage(data):
    for map_row in data["maps"]:
        floors = map_row.get("floors", [])
        ids = {row["id"] for row in floors}
        for floor in floors:
            if "heightRange" in floor and floor["heightRange"][0] >= floor["heightRange"][1]:
                raise ValueError(f"Invalid height range for {floor['id']}")
        related = [row for row in [*data["points"], *data["baseMaps"]]
                   if row.get("mapId", data["maps"][0]["id"]) == map_row["id"]]
        for row in related:
            if set(row.get("floorIds", [])) - ids:
                raise ValueError(f"Unknown floor for {row['id']}")
        for mode, scene in selections(data, map_row):
            for floor_id in ids or {None}:
                choices = available_maps(data, map_row["id"], mode, scene, floor_id)
                if not choices:
                    raise ValueError(f"No base map for {map_row['id']} {mode} {scene} {floor_id}")
                for style in ("abstract", "satellite"):
                    if sum(row.get("style") == style for row in choices) > 1:
                        raise ValueError(f"Duplicate {style} maps for {map_row['id']} {mode} {scene} {floor_id}")


class MapFloorsTest(unittest.TestCase):
    def test_factory_inference_and_overview(self):
        data = manifest(FACTORY)
        map_row, = data["maps"]
        points = {point["id"]: point for point in data["points"]}
        self.assertEqual(resolved_floors(points["basement-valve"], map_row), ["basement"])
        self.assertEqual(resolved_floors(points["basement-meter"], map_row), ["basement"])
        self.assertEqual(resolved_floors(points["uncertain-hatch"], map_row), [])
        self.assertTrue(matches(points["uncertain-hatch"], "pve", "day"))
        self.assertTrue(available_maps(data, "factory", "pve", "day", None))
        self.assertEqual([f["id"] for f in sorted(map_row["floors"], key=lambda f: f["order"])],
                         ["basement", "ground"])

    def test_boundaries_explicit_labels_and_overlap(self):
        map_row, = manifest(FACTORY)["maps"]
        for value, expected in ((-4, ["basement"]), (-1, ["ground"]), (4, [])):
            with self.subTest(value=value):
                point = {"position": {"y": value}}
                self.assertEqual(resolved_floors(point, map_row), expected)
        point = {"position": {"y": 0}, "floorIds": ["basement"]}
        self.assertEqual(resolved_floors(point, map_row), ["basement"])
        point["floorIds"].append("ground")
        self.assertEqual(resolved_floors(point, map_row), ["basement", "ground"])
        point["floorIds"] = []
        map_row["floors"][1]["heightRange"] = [-4, 2]
        self.assertEqual(resolved_floors(point, map_row), [])

    def test_preference_follows_player_across_fallback(self):
        data = manifest(FACTORY)
        validate_floor_coverage(data)
        for mode, scene in selections(data, data["maps"][0]):
            with self.subTest(mode=mode, scene=scene):
                ground = available_maps(data, "factory", mode, scene, "ground")
                basement = available_maps(data, "factory", mode, scene, "basement")
                overview = available_maps(data, "factory", mode, scene, None)
                for rows, preference, floor, expected in (
                    (ground, None, "ground", "shop-floor"),
                    (ground, "satellite", "ground", "ground-aerial"),
                    (basement, "satellite", "basement", "basement-plan"),
                    (ground, "satellite", "ground", "ground-aerial"),
                    (overview, None, None, "shop-floor"),
                ):
                    self.assertEqual(select_base(rows, preference, floor)["id"], expected)
                self.assertEqual({row["style"] for row in basement}, {"abstract"})
        old = manifest(STANDARD / "examples/linked.zip")
        validate_floor_coverage(old)
        self.assertEqual(select_base(old["baseMaps"], None, "quay")["id"], "plan")

    def test_rejects_coverage_gaps_overlap_and_inverted_ranges(self):
        for case, message in (("missing", "No base map"), ("duplicate", "Duplicate abstract"),
                              ("range", "Invalid height range"), ("floor", "Unknown floor")):
            with self.subTest(case=case):
                data = manifest(FACTORY)
                if case == "missing":
                    data["baseMaps"].pop()
                elif case == "duplicate":
                    data["baseMaps"][0].pop("floorIds")
                elif case == "range":
                    data["maps"][0]["floors"][0]["heightRange"] = [1, 1]
                else:
                    data["points"][0]["floorIds"] = ["unknown"]
                with self.assertRaisesRegex(ValueError, message):
                    validate_floor_coverage(data)

    def test_example_assets_match_viewports(self):
        data = manifest(FACTORY)
        self.assertEqual(data["dataVersion"], "5")
        with ZipFile(FACTORY) as archive:
            self.assertIsNone(archive.testzip())
            for row in data["baseMaps"]:
                with self.subTest(base=row["id"]):
                    payload = archive.read(row["path"])
                    if row["path"].endswith(".png"):
                        self.assertEqual(payload[:8], b"\x89PNG\r\n\x1a\n")
                        self.assertEqual(list(struct.unpack(">II", payload[16:24])), row["viewport"][2:])
                    else:
                        svg = ElementTree.fromstring(payload)
                        self.assertEqual([float(x) for x in svg.get("viewBox").split()], row["viewport"])

    def test_new_fields_and_older_manifests_match_schema(self):
        try:
            from jsonschema import Draft202012Validator
        except ModuleNotFoundError as error:
            if error.name == "jsonschema":
                self.skipTest("Install jsonschema for Draft 2020-12 validation")
            raise
        schema = json.loads((STANDARD / "map-package.schema.json").read_text(encoding="utf-8"))
        schema_validator = Draft202012Validator(schema)
        Draft202012Validator.check_schema(schema)
        schema_validator.validate(manifest(STANDARD / "examples/linked.zip"))
        data = manifest(FACTORY)
        schema_validator.validate(data)
        for invalid in ([], [0], [0, 1, 2], ["0", 4], [None, 4]):
            with self.subTest(invalid=invalid):
                data["maps"][0]["floors"][0]["heightRange"] = invalid
                self.assertFalse(schema_validator.is_valid(data))
        data["maps"][0]["floors"][0]["heightRange"] = [-1, 4]
        for invalid in ("3d", "svg", None):
            with self.subTest(invalid=invalid):
                data["baseMaps"][0]["style"] = invalid
                self.assertFalse(schema_validator.is_valid(data))
