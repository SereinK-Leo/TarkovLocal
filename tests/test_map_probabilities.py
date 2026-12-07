"""Reference checks for actor, region, and per-point probability scope."""

import json
import re
import unittest
from zipfile import ZipFile

from test_map_modes import FACTORY, MINIMAL, STANDARD, manifest, matches, selections, validate_references


def validate_probability_references(data):
    actors = data.get("actors", {})
    rules = data.get("actorSpawnRules", {})
    maps = {row["id"] for row in data["maps"]}
    for rule_id, rule in rules.items():
        if rule["actorId"] not in actors or rule["mapId"] not in maps:
            raise ValueError(f"Unknown actor or map for {rule_id}")

    for point in data["points"]:
        map_id = point.get("mapId", data["maps"][0]["id"])
        if point.get("itemSpawnChances", {}).keys() - set(point.get("candidateItemIds", [])):
            raise ValueError(f"Noncandidate item at {point['id']}")
        for rule_id, link in point.get("actorSpawns", {}).items():
            if rule_id not in rules or rules[rule_id]["mapId"] != map_id:
                raise ValueError(f"Unknown or cross-map rule {rule_id}")
            if "regionId" in link and link["regionId"] not in rules[rule_id].get("regions", {}):
                raise ValueError(f"Unknown region for {rule_id}")


def active_rules(data, point, mode, scene):
    rules = data.get("actorSpawnRules", {})
    if not matches(point, mode, scene):
        return {}
    return {rule_id: (rules[rule_id], rules[rule_id].get("regions", {}).get(link.get("regionId"), {}))
            for rule_id, link in point.get("actorSpawns", {}).items()
            if matches(rules[rule_id], mode, scene)}


class ProbabilityTest(unittest.TestCase):
    def test_factory_shared_region_and_multiple_roles(self):
        data = manifest(FACTORY)
        validate_probability_references(data)
        points = {point["id"]: point for point in data["points"]}
        west, east = points["assembly-west"], points["assembly-east"]
        for point in (west, east):
            with self.subTest(point=point["id"]):
                ((rule, region),) = active_rules(data, point, "pvp", "day").values()
                self.assertEqual(rule["appearanceChance"], {"value": 0.6})
                self.assertEqual(region, {"name": "装配区", "chanceGivenSpawn": {"value": 0.4, "estimated": True}})
                rule, region = active_rules(data, point, "pve", "night")["foreman-pve"]
                self.assertEqual(rule["appearanceChance"], {"value": 0.75})
                self.assertEqual(region, {"name": "装配区"})
                self.assertFalse(active_rules(data, point, "factory:drill", "day"))
        both = active_rules(data, west, "pve", "night")
        self.assertEqual({rule["actorId"] for rule, _ in both.values()}, {"foreman", "patrol"})
        self.assertEqual(set(active_rules(data, west, "pve", "day")), {"patrol-pve"})
        self.assertNotIn("appearanceChance", both["patrol-pve"][0])
        self.assertFalse(both["patrol-pve"][1])
        matched = {p["id"] for p in data["points"] if active_rules(data, p, "pve", "night")}
        self.assertEqual(matched, {"assembly-west", "assembly-east"})

    def test_probability_examples_match_archive(self):
        data = manifest(FACTORY)
        with ZipFile(FACTORY) as archive:
            self.assertIsNone(archive.testzip())
        readme = (STANDARD / "README.md").read_text(encoding="utf-8")
        blocks = [json.loads(block) for block in re.findall(r"^\x60\x60\x60json\n(.*?)^\x60\x60\x60$", readme, re.M | re.S)]
        cabinet = next(p for p in data["points"] if p["id"] == "tool-cabinet")
        chances = cabinet["itemSpawnChances"]
        self.assertIn({"itemSpawnChances": chances}, blocks)
        self.assertEqual(chances["battery"]["chance"], {"value": 0.2})
        self.assertEqual(chances["tape"]["chance"], {"value": 0.35, "estimated": True})
        self.assertIn(data["actorSpawnRules"]["foreman-pvp"], blocks)

    def test_invalid_package_references(self):
        for case in ("noncandidate", "actor", "map", "rule", "cross-map", "region"):
            with self.subTest(case=case):
                data = manifest(FACTORY)
                cabinet = next(p for p in data["points"] if p["id"] == "tool-cabinet")
                west = next(p for p in data["points"] if p["id"] == "assembly-west")
                rule = data["actorSpawnRules"]["foreman-pvp"]
                if case == "noncandidate":
                    cabinet["candidateItemIds"].remove("tape")
                elif case == "actor":
                    rule["actorId"] = "missing"
                elif case == "map":
                    rule["mapId"] = "missing"
                elif case == "rule":
                    west["actorSpawns"]["missing"] = {}
                elif case == "cross-map":
                    data["maps"].append(dict(data["maps"][0], id="other"))
                    west["mapId"] = "other"
                else:
                    west["actorSpawns"]["foreman-pvp"]["regionId"] = "missing"
                with self.assertRaises(ValueError):
                    validate_probability_references(data)

    def test_rules_resolve_modes_and_scenes_in_own_map(self):
        builtins = json.loads((STANDARD / "builtin-modes.json").read_text(encoding="utf-8"))
        data = manifest(MINIMAL)
        map_row = data["maps"][0]
        data["actorSpawnRules"] = {"rule": {"mapId": map_row["id"], "actorId": "actor", "modeIds": ["pve"]}}
        validate_references(data, builtins)
        self.assertEqual(selections(data, map_row), {("pve", None)})
        rule = data["actorSpawnRules"]["rule"]
        for field, value in (("modeIds", ["unknown-mode"]), ("sceneIds", ["unknown-scene"])):
            with self.subTest(field=field), self.assertRaises(ValueError):
                data["actorSpawnRules"]["invalid"] = dict(rule, **{field: value})
                validate_references(data, builtins)
            del data["actorSpawnRules"]["invalid"]

    def test_probability_schema(self):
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
        for value in (0, 1):
            point["appearanceChance"] = {"value": value}
            point["candidateItemIds"] = ["sample"]
            point["itemSpawnChances"] = {"sample": {"chance": {"value": value}, "givenPointAppears": True}}
            data["items"] = {"sample": {}}
            validator.validate(data)
        for invalid in ({"value": -0.1}, {"value": 1.01}, {}, {"value": "0.7"}, {"value": 0.4, "estimated": "yes"}):
            with self.subTest(invalid=invalid):
                point["appearanceChance"] = invalid
                self.assertFalse(validator.is_valid(data))
