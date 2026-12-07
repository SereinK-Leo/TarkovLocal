"""Regression tests for the ZIP validation entry point."""

from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from test_map_modes import FACTORY, MINIMAL, STANDARD

FACTORY_TASKS = STANDARD.parent / "v0.3/examples/factory-tasks.zip"

with patch.object(sys, "path", [str(STANDARD), *sys.path]):
    from validate_package import validate_package


def modified_package(source, target, edit=None, files_edit=None):
    with ZipFile(source) as archive:
        files = {entry: archive.read(entry) for entry in archive.namelist()}
    if edit:
        data = json.loads(files["manifest.json"])
        edit(data)
        files["manifest.json"] = json.dumps(data, ensure_ascii=False).encode("utf-8")
    if files_edit:
        files_edit(files)
    with ZipFile(target, "w") as archive:
        for path, file in files.items():
            archive.writestr(path, file)


def set_external_task_links(data):
    data["schemaVersion"] = "0.4"
    del data["tasks"]
    for point in data["points"]:
        if point.get("taskObjectives"):
            point["taskObjectives"] = [{"taskId": "1" * 24, "objectiveId": "2" * 24}]


class PackageValidatorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import jsonschema  # noqa: F401
            from PIL import Image  # noqa: F401
        except ModuleNotFoundError as error:
            if error.name not in {"jsonschema", "PIL"}:
                raise
            raise unittest.SkipTest("Install jsonschema and Pillow for whole-package tests") from error

    def check_edited(self, edit=None, files_edit=None, source=FACTORY):
        packet = BytesIO()
        modified_package(source, packet, edit=edit, files_edit=files_edit)
        return "\n".join(f"{issue.location} {issue.message}" for issue in validate_package(packet))

    def test_valid_examples_and_sparse_package(self):
        for package in (FACTORY, STANDARD / "examples/linked.zip", MINIMAL, FACTORY_TASKS):
            with self.subTest(package=package.name):
                self.assertEqual(validate_package(package), [])

    def test_v02_rejects_fictional_maps_but_keeps_v01_compatible(self):
        harbor = STANDARD / "examples/linked.zip"
        self.assertIn("harbor", self.check_edited(lambda data: data.update(schemaVersion="0.2"), source=harbor))
        self.assertEqual(validate_package(harbor), [])

    def test_v02_rejects_custom_modes_and_scenes(self):
        errors = self.check_edited(lambda data: data.update(schemaVersion="0.2"))
        self.assertIn("customModes", errors)
        self.assertIn("inspection", errors)

    def test_v03_checks_item_task_and_objective_references(self):
        def edit(data):
            task = data["tasks"]["maintenance-supplies"]
            task["objectives"]["handover"]["itemIds"] = ["missing-item"]
            data["points"][0]["taskObjectives"][0]["objectiveId"] = "unknown-goal"
            data["points"][1]["taskObjectives"][0]["taskId"] = "unknown-task"
        errors = self.check_edited(edit, source=FACTORY_TASKS)
        self.assertIn("tasks[maintenance-supplies].objectives[handover].itemIds", errors)
        self.assertIn("points[tool-cabinet].taskObjectives[0] 任务 maintenance-supplies 中找不到目标 unknown-goal", errors)
        self.assertIn("points[unsorted-supplies].taskObjectives[0] 找不到任务 unknown-task", errors)

    def test_v03_game_template_ids_can_be_omitted_or_unique(self):
        def edit(data):
            data["items"]["battery"]["gameTemplateId"] = "test-template"
            data["items"]["tape"]["gameTemplateId"] = "test-template"
        self.assertIn("items[tape].gameTemplateId", self.check_edited(edit, source=FACTORY_TASKS))

    def test_map_package_checks_its_own_task_target_ids(self):
        def edit(data):
            task = data["tasks"]["maintenance-supplies"]
            task["objectives"]["f" * 24] = {"name": "复核设备"}
            data["points"][0]["taskObjectives"][0]["objectiveId"] = "f" * 24
        self.assertEqual(self.check_edited(edit, source=FACTORY_TASKS), "")

    def test_v04_task_references_validate_without_a_task_catalog(self):
        self.assertEqual(self.check_edited(set_external_task_links, source=FACTORY_TASKS), "")

    def test_v04_requires_stable_task_and_objective_ids(self):
        for field, value in (("taskId", "1" * 23), ("objectiveId", "A" * 24),
                             ("objectiveId", "2" * 24 + "\n")):
            with self.subTest(field=field, value=value):
                def edit(data):
                    set_external_task_links(data)
                    data["points"][0]["taskObjectives"][0][field] = value
                errors = self.check_edited(edit, source=FACTORY_TASKS)
                self.assertIn(f"taskObjectives[0].{field}", errors)

    def test_v04_rejects_embedded_task_definitions(self):
        def edit(data):
            tasks = data["tasks"]
            set_external_task_links(data)
            data["tasks"] = tasks
        self.assertIn("'tasks' was unexpected", self.check_edited(edit, source=FACTORY_TASKS))

    def test_v04_keeps_map_scopes_and_item_rules(self):
        def edit(data):
            set_external_task_links(data)
            data["maps"][0]["scenes"]["non-existent"] = {}
        self.assertIn("non-existent", self.check_edited(edit, source=FACTORY_TASKS))

        def duplicate_template(data):
            set_external_task_links(data)
            for item in data["items"].values():
                item["gameTemplateId"] = "test-template"
        self.assertIn("items[tape].gameTemplateId", self.check_edited(duplicate_template, source=FACTORY_TASKS))

    def test_legacy_flat_selectors_still_validate(self):
        def edit(data):
            data["baseMaps"][0].update(modeIds=["old-mode"], sceneIds=["old-scene"])
            data["points"][0].update(modeIds=["old-mode"], sceneIds=["old-scene"], type="old-kind")
        self.assertEqual(self.check_edited(edit, source=MINIMAL), "")

    def test_locates_missing_floor_coverage_and_bad_switch(self):
        def edit(data):
            data["baseMaps"] = [row for row in data["baseMaps"] if row["id"] != "basement-plan"]
            gate = next(row for row in data["points"] if row["id"] == "freight-gate")
            gate["links"][0]["targetPointId"] = "wrong-switch"
        errors = self.check_edited(edit)
        self.assertIn("PVE／夜间／地下设备间缺少底图", errors)
        self.assertIn("points[freight-gate].links[0] 找不到目标点位 wrong-switch", errors)

    def test_reports_duplicate_style_and_bad_geometry(self):
        def edit(data):
            base = data["baseMaps"][0]
            data["baseMaps"].append(dict(base, id="extra"))
            base["transform"] = [1, 1, 0, 2, 2, 0]
            data["points"][0]["outline"] = [
                {"x": 0, "z": 0}, {"x": 4, "z": 4}, {"x": 4, "z": 0}, {"x": 0, "z": 3},
            ]
            data["maps"][0]["floors"][0]["heightRange"] = [2, 1]
        errors = self.check_edited(edit)
        for marker in ("地面有多幅抽象图", "baseMaps[shop-floor].transform", "points[power-switch].outline",
                       "maps[factory].floors[ground].heightRange"):
            self.assertIn(marker, errors)

    def test_checks_other_package_references_in_one_run(self):
        def edit(data):
            data["images"] = [{"id": "sample", "path": data["items"]["battery"]["icon"].replace(".svg", ".png")}]
            data["pointImages"] = [{"pointId": "wrong-point", "imageId": "wrong-image", "order": 0}]
            data["actorSpawnRules"]["foreman-pve"]["actorId"] = "wrong-actor"
            cabinet = next(row for row in data["points"] if row["id"] == "tool-cabinet")
            cabinet["candidateItemIds"].append("wrong-item")
            data["customCategories"]["cycle"] = {"name": "循环", "parentId": "cycle"}
        errors = self.check_edited(edit)
        for marker in ("wrong-point", "wrong-image", "wrong-actor", "wrong-item", "类别父级形成循环",
                       "缺少包内文件 assets/icons/battery.png"):
            self.assertIn(marker, errors)

    def test_checks_missing_corrupt_and_miscalibrated_assets(self):
        def edit(data):
            data["baseMaps"][0]["viewport"][2] = 799

        def files_edit(files):
            del files["assets/icons/battery.svg"]
            files["assets/ground-aerial.png"] = b"broken image"
        errors = self.check_edited(edit, files_edit)
        for marker in ("baseMaps[shop-floor].viewport", "ground-aerial.png 无法读取",
                       "items[battery].icon 缺少包内文件 assets/icons/battery.svg"):
            self.assertIn(marker, errors)

    def test_svg_resources_resolve_offline(self):
        def files_edit(files):
            source = files["assets/shop-floor.svg"]
            files["assets/shop-floor.svg"] = source.replace(b"</svg>", b'<use href="fixtures.svg#door"/></svg>')
            files["assets/fixtures.svg"] = b'<svg xmlns="http://www.w3.org/2000/svg"><path id="door"/></svg>'
        self.assertEqual(self.check_edited(files_edit=files_edit), "")

        def missing(files):
            files_edit(files)
            del files["assets/fixtures.svg"]
        self.assertIn("缺少包内文件 assets/fixtures.svg", self.check_edited(files_edit=missing))

        def remote(files):
            files_edit(files)
            files["assets/shop-floor.svg"] = files["assets/shop-floor.svg"].replace(
                b"fixtures.svg#door", b"https://example.invalid/door.svg#door")
        self.assertIn("绘制资源需在包内提供", self.check_edited(files_edit=remote))

    def test_rejects_invalid_archive_and_manifest(self):
        cases = [
            ("根目录缺少 manifest.json", lambda files: files.pop("manifest.json")),
            ("JSON 字段重复", lambda files: files.update({"manifest.json": b'{"id":1,"id":2}'})),
            ("数值超出有限范围", lambda files: files.update({"manifest.json": b'{"value":1e999}'})),
            ("文件路径无效", lambda files: files.update({"../map.svg": b"bad"})),
            ("Windows 路径冲突", lambda files: files.update({"ASSETS/extra.svg": b"bad"})),
        ]
        for expected, files_edit in cases:
            with self.subTest(expected=expected):
                self.assertIn(expected, self.check_edited(files_edit=files_edit))
        self.assertIn("不支持的地图包格式 '9.0'",
                      self.check_edited(edit=lambda data: data.update(schemaVersion="9.0")))
        self.assertIn("无法读取资料包", validate_package(BytesIO(b"not ZIP"))[0].message)

    def test_cli_keeps_input_unchanged_and_sets_exit_code(self):
        cli = [sys.executable, "-X", "utf8", str(STANDARD / "validate_package.py")]
        with TemporaryDirectory() as directory:
            broken = Path(directory) / "错误示例.zip"
            modified_package(FACTORY, broken, edit=lambda data: data.update(schemaVersion="9.0"))
            before = broken.read_bytes()
            result = subprocess.run([*cli, str(MINIMAL), str(broken)], capture_output=True, encoding="utf-8")
            self.assertEqual(result.returncode, 1)
            self.assertIn("校验通过", result.stdout)
            self.assertIn("schemaVersion", result.stderr)
            self.assertEqual(broken.read_bytes(), before)
