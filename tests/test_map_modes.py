"""Conformance checks for the v0.1 mode and scene declarations and factory example."""

import json
from pathlib import Path
import re
import unittest
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
STANDARD = ROOT / "standards/map-data/v0.1"
FACTORY = STANDARD / "examples/factory.zip"
MINIMAL = ROOT / "tests/fixtures/map-data/v0.1/minimal.zip"
DRILL = "factory:drill"


def manifest(package):
    with ZipFile(package) as archive:
        return json.loads(archive.read("manifest.json"))


def matches(record, mode, scene):
    """A test reader for points and basemaps in a selected map context."""
    if "appliesTo" in record:
        return any(("modeId" not in pair or pair["modeId"] == mode)
                   and ("sceneId" not in pair or pair["sceneId"] == scene)
                   for pair in record["appliesTo"])
    return ((not record.get("modeIds") or mode in record["modeIds"])
            and (not record.get("sceneIds") or scene in record["sceneIds"]))


def selections(data, map_row):
    rules = list(data.get("actorSpawnRules", {}).values())
    rows = [row for row in data["baseMaps"] + data["points"] + rules
            if row.get("mapId", data["maps"][0]["id"]) == map_row["id"]]
    scenes = map_row.get("scenes", {})
    modes = set(map_row.get("modeIds", []))
    if not modes:
        modes.update(mode for scene in scenes.values() for mode in scene.get("modeIds", []))
        modes.update(mode for row in rows for mode in row.get("modeIds", []))
        modes.update(pair["modeId"] for row in rows for pair in row.get("appliesTo", []) if "modeId" in pair)
    legacy_scenes = {scene for row in rows for scene in row.get("sceneIds", [])}
    choices = set()
    for mode in modes or [None]:
        if "scenes" in map_row:
            available = [key for key, row in scenes.items() if matches(row, mode, None)]
        else:
            available = legacy_scenes
        choices.update((mode, scene) for scene in available or [None])
    return choices


def validate_references(data, builtin_modes):
    """JSON Schema checks field shapes; these references depend on the manifest."""
    catalog = set(builtin_modes).union(data.get("customModes", {}))
    maps = {row["id"]: row for row in data["maps"]}

    def require(ids, allowed, field):
        for item in ids:
            if item not in allowed:
                raise ValueError(f"unknown {field}: {item}")

    for map_row in maps.values():
        allowed = map_row.get("modeIds") or catalog
        require(map_row.get("modeIds", []), catalog, "mode")
        for scene in map_row.get("scenes", {}).values():
            require(scene.get("modeIds", []), allowed, "mode")
    for rule in data.get("actorSpawnRules", {}).values():
        require([rule["mapId"]], maps, "map")
        map_row = maps[rule["mapId"]]
        require(rule.get("modeIds", []), map_row.get("modeIds") or catalog, "mode")
        require(rule.get("sceneIds", []), map_row.get("scenes", {}), "scene")
        for pair in rule.get("appliesTo", []):
            if "modeId" in pair:
                require([pair["modeId"]], map_row.get("modeIds") or catalog, "mode")
            if "sceneId" in pair:
                require([pair["sceneId"]], map_row.get("scenes", {}), "scene")
    for row in data["baseMaps"] + data["points"]:
        map_row = maps[row.get("mapId", data["maps"][0]["id"])]
        if map_row.get("modeIds"):
            require(row.get("modeIds", []), map_row["modeIds"], "mode")
        if "scenes" in map_row:
            require(row.get("sceneIds", []), map_row["scenes"], "scene")
        for pair in row.get("appliesTo", []):
            if "modeId" in pair:
                require([pair["modeId"]], map_row.get("modeIds") or catalog, "mode")
            if "sceneId" in pair:
                require([pair["sceneId"]], map_row.get("scenes", {}), "scene")


class ModeSelectionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.builtins = json.loads((STANDARD / "builtin-modes.json").read_text(encoding="utf-8"))

    def test_factory_selections_and_points(self):
        data = manifest(FACTORY)
        validate_references(data, self.builtins)
        factory, = data["maps"]
        self.assertEqual(factory["id"], "factory")
        self.assertCountEqual(factory["modeIds"], ["pvp", "pve", DRILL])
        self.assertEqual(set(factory["scenes"]), {"day", "night", "inspection"})
        self.assertIn(DRILL, data["customModes"])
        shared_points = {"power-switch", "tool-cabinet", "unsorted-supplies",
                         "process-power-switch", "freight-gate", "east-service-exit",
                         "basement-valve", "basement-meter", "uncertain-hatch"}
        assembly = {"assembly-west", "assembly-east"}
        expected = {
            ("pvp", "day"): shared_points | assembly | {"shift-check"},
            ("pvp", "night"): shared_points | assembly,
            ("pve", "day"): shared_points | {"assembly-west"},
            ("pve", "night"): shared_points | assembly | {"night-test"},
            (DRILL, "day"): shared_points,
            (DRILL, "night"): shared_points,
            (DRILL, "inspection"): shared_points | {"shift-check"},
        }
        self.assertEqual(selections(data, factory), set(expected))
        with ZipFile(FACTORY) as archive:
            for base in data["baseMaps"]:
                self.assertEqual(base["mapId"], factory["id"])
                self.assertTrue(archive.read(base["path"]))
        for (mode, scene), ids in expected.items():
            with self.subTest(mode=mode, scene=scene):
                self.assertTrue(all(matches(base, mode, scene) for base in data["baseMaps"]))
                self.assertEqual({r["id"] for r in data["points"] if matches(r, mode, scene)}, ids)

    def test_documented_factory_selectors_match_the_published_example(self):
        data = manifest(FACTORY)
        factory, = data["maps"]
        shift_check = next(point for point in data["points"] if point["id"] == "shift-check")
        readme = (STANDARD / "README.md").read_text(encoding="utf-8")
        blocks = [json.loads(block) for block in re.findall(r"^```json\n(.*?)^```$", readme, re.MULTILINE | re.DOTALL)]
        self.assertIn({key: factory[key] for key in ("modeIds", "scenes")}, blocks)
        self.assertIn({"appliesTo": shift_check["appliesTo"]}, blocks)

    def test_replacement_basemap_and_coverage_for_each_selectable_combination(self):
        data = manifest(FACTORY)
        views = selections(data, data["maps"][0])
        shared = next(base for base in data["baseMaps"] if base["id"] == "shop-floor")
        choices = [dict(shared, sceneIds=["day", "night"]),
                   dict(shared, id="inspection-plan", appliesTo=[{"modeId": DRILL, "sceneId": "inspection"}])]
        for mode, scene in views:
            with self.subTest(mode=mode, scene=scene):
                active = [r["id"] for r in choices if matches(r, mode, scene)]
                self.assertEqual(active, ["inspection-plan" if scene == "inspection" else shared["id"]])
        uncovered = {(mode, scene) for mode, scene in views if not matches(choices[0], mode, scene)}
        self.assertEqual(uncovered, {(DRILL, "inspection")})

        unreachable = {"appliesTo": [{"modeId": "pvp", "sceneId": "inspection"}]}
        data["points"].append(dict(unreachable, id="unused", position={"x": 0, "z": 0}))
        validate_references(data, self.builtins)
        self.assertFalse(any(matches(unreachable, mode, scene) for mode, scene in selections(data, data["maps"][0])))

    def test_filters_match_either_id_within_an_axis_and_require_both_axes(self):
        row = {"modeIds": ["pvp", "pve"], "sceneIds": ["day", "night"]}
        for mode in ("pvp", "pve", DRILL, None):
            for scene in ("day", "night", "inspection", None):
                with self.subTest(mode=mode, scene=scene):
                    self.assertEqual(matches(row, mode, scene), mode in ("pvp", "pve") and scene in ("day", "night"))
        row = {"appliesTo": [{"modeId": "pve"}, {"sceneId": "night"}]}
        self.assertTrue(matches(row, "pve", None))
        self.assertTrue(matches(row, None, "night"))
        self.assertFalse(matches(row, None, None))
        paired = {"appliesTo": [{"modeId": "pve", "sceneId": "night"}]}
        self.assertFalse(matches(paired, "pve", None))
        self.assertFalse(matches(paired, None, "night"))

    def test_seasonal_and_custom_only_maps_and_modes_without_a_scene(self):
        for chosen in ("season", DRILL):
            with self.subTest(mode=chosen):
                data = manifest(MINIMAL)
                data["customModes"] = {DRILL: {"name": "演练"}}
                map_row = data["maps"][0]
                map_row["modeIds"] = [chosen]
                validate_references(data, self.builtins)
                self.assertEqual(selections(data, map_row), {(chosen, None)})
                self.assertTrue(matches(data["baseMaps"][0], chosen, None))
        map_row.update(modeIds=["season", DRILL], scenes={"exam": {"name": "检查", "modeIds": [DRILL]}})
        self.assertEqual(selections(data, map_row), {("season", None), (DRILL, "exam")})

    def test_old_package_and_raw_flat_ids(self):
        data = manifest(MINIMAL)
        for row in data["points"] + data["baseMaps"]:
            self.assertTrue(matches(row, None, None))
            self.assertTrue(matches(dict(row, modeIds=[], sceneIds=[]), None, None))
        data["customModes"] = {DRILL: {"name": "演练"}}
        self.assertEqual(selections(data, data["maps"][0]), {(None, None)})
        data["points"][0].update(modeIds=["old-mode"], sceneIds=["old-scene"])
        data["maps"][0]["modeIds"] = []
        validate_references(data, self.builtins)
        self.assertEqual(selections(data, data["maps"][0]), {("old-mode", "old-scene")})
        point = data["points"][0]
        self.assertTrue(matches(point, "old-mode", "old-scene"))
        self.assertFalse(matches(point, "old-mode", None))

    def test_declared_and_paired_ids_resolve_in_their_own_scope(self):
        data = manifest(MINIMAL)
        map_row = data["maps"][0]
        data["points"][0]["mapId"] = map_row["id"]
        data["maps"].append(dict(map_row, id="other", scenes={"late": {"name": "晚班"}}))
        map_row.update(modeIds=["pve"], scenes={"day": {"name": "白天"}})
        for table in ("baseMaps", "points"):
            original = data[table][0]
            for selectors, unknown in (
                ({"modeIds": ["pvp"]}, "mode"), ({"sceneIds": ["late"]}, "scene"),
                ({"appliesTo": [{"modeId": "pvp"}]}, "mode"),
                ({"appliesTo": [{"sceneId": "late"}]}, "scene"),
            ):
                with self.subTest(table=table, selectors=selectors):
                    data[table][0] = dict(original, **selectors)
                    with self.assertRaisesRegex(ValueError, f"unknown {unknown}"):
                        validate_references(data, self.builtins)
            data[table][0] = original
        map_row["modeIds"] = ["undeclared"]
        with self.assertRaisesRegex(ValueError, "unknown mode"):
            validate_references(data, self.builtins)
        del map_row["modeIds"]
        map_row["scenes"]["day"]["modeIds"] = ["undeclared"]
        with self.assertRaisesRegex(ValueError, "unknown mode"):
            validate_references(data, self.builtins)
        del map_row["scenes"]
        for pair, unknown in (({"sceneId": "late"}, "scene"), ({"modeId": "undeclared"}, "mode")):
            data["points"][0]["appliesTo"] = [pair]
            with self.assertRaisesRegex(ValueError, f"unknown {unknown}"):
                validate_references(data, self.builtins)


class ModeSchemaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from jsonschema import Draft202012Validator
        except ModuleNotFoundError as error:
            if error.name == "jsonschema":
                raise unittest.SkipTest("Install jsonschema for Draft 2020-12 validation") from error
            raise
        schema = json.loads((STANDARD / "map-package.schema.json").read_text(encoding="utf-8"))
        cls.validator = Draft202012Validator(schema)

    def test_builtin_catalog_and_factory_schema(self):
        modes = json.loads((STANDARD / "builtin-modes.json").read_text(encoding="utf-8"))
        self.assertEqual(modes, {"pvp": {"name": "PVP"}, "pve": {"name": "PVE"}, "season": {"name": "赛季服"}})
        self.validator.validate(manifest(FACTORY))
        data = manifest(MINIMAL)
        for mode_id in modes:
            with self.subTest(mode_id=mode_id):
                data["customModes"] = {mode_id: {"name": "同名覆盖"}}
                self.assertFalse(self.validator.is_valid(data))

    def test_declarations_require_valid_ids_names_and_fields(self):
        data = manifest(MINIMAL)
        for target, key in ((data, "customModes"), (data["maps"][0], "scenes")):
            for value in ([], {"bad id": {"name": "名称"}}, {"ok": "名称"}, {"ok": {}},
                          {"ok": {"name": " \t"}}, {"ok": {"name": "名称", "extra": True}}):
                with self.subTest(key=key, value=value):
                    target[key] = value
                    self.assertFalse(self.validator.is_valid(data))
            del target[key]
        for values in ("pve", ["pve", "pve"], ["bad id"]):
            for declaration in ({"modeIds": values}, {"scenes": {"day": {"name": "白天", "modeIds": values}}}):
                with self.subTest(declaration=declaration):
                    candidate = dict(data, maps=[dict(data["maps"][0], **declaration)])
                    self.assertFalse(self.validator.is_valid(candidate))

    def test_both_record_types_allow_either_selector_syntax(self):
        for table in ("points", "baseMaps"):
            data = manifest(MINIMAL)
            original = data[table][0]
            for valid in ({}, {"modeIds": [], "sceneIds": []}, {"modeIds": ["pve"], "sceneIds": ["day"]},
                          {"appliesTo": [{"modeId": "pvp"}, {"sceneId": "day"}, {"modeId": "pve", "sceneId": "night"}]}):
                with self.subTest(table=table, valid=valid):
                    data[table][0] = dict(original, **valid)
                    self.validator.validate(data)
            for invalid in ({"appliesTo": []}, {"appliesTo": [{}]}, {"appliesTo": [{"modeId": []}]},
                            {"appliesTo": [{"sceneId": "bad id"}]}, {"appliesTo": [{"modeIds": ["pvp"]}]},
                            {"appliesTo": [{"modeId": "pvp"}], "modeIds": []},
                            {"appliesTo": [{"sceneId": "day"}], "sceneIds": []},
                            {"modeIds": ["pvp", "pvp"]}, {"sceneIds": "day"}):
                with self.subTest(table=table, invalid=invalid):
                    data[table][0] = dict(original, **invalid)
                    self.assertFalse(self.validator.is_valid(data))


if __name__ == "__main__":
    unittest.main()
