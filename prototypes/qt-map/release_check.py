"""Verify map and task imports in an isolated, hidden desktop."""
import json
from pathlib import Path
import tempfile
import time
import traceback
from zipfile import ZipFile

from PySide6 import QtCore, QtGui, QtQuick

from app_paths import VERSION
from official_tasks import LIBRARY_DOCUMENT, LIBRARY_FORMAT, LIBRARY_SCHEMA, local_task_library


PLAN = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><rect width="16" height="16"/></svg>'


def schedule(app, engine, bridge, window, report, warnings):
    checks = {}

    def wait_for(condition):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and not condition():
            app.processEvents()
            time.sleep(.015)
        return condition()

    def import_map(path):
        bridge.importMapPackage(QtCore.QUrl.fromLocalFile(str(path)).toString())
        return wait_for(lambda: not bridge.packageState["busy"])

    def run():
        error = None
        try:
            checks["all_windows_hidden"] = all(not obj.isVisible() for obj in app.allWindows())
            checks["versioned_title"] = VERSION in window.title()
            checks["empty_maps_startup"] = not (bridge.packageState["active"] or bridge.mapOptions or bridge.pointsData)
            checks["empty_startup_has_no_map_assets"] = not (bridge.data["svgUrl"] or bridge.data["rasterUrl"])
            checks["empty_startup_has_no_task_catalog"] = not any(bridge.task_library["modes"].values()) and "points" not in bridge.task_library
            checks["empty_startup_show_import_action"] = window.findChild(QtQuick.QQuickItem, "emptyImportPackage") is not None
            previous = bridge.config_path.parent / "poi_updates/active.json"
            previous_bytes = previous.read_bytes() if previous.is_file() else None

            with tempfile.TemporaryDirectory(dir=bridge.config_path.parent) as raw:
                folder = Path(raw)
                fixture = folder / "map.zip"
                library_zip = folder / "tasks.zip"
                invalid = folder / "invalid.zip"
                invalid.write_bytes(b"not a zip")

                def write_map(document, photo=None):
                    with ZipFile(fixture, "w") as archive:
                        archive.writestr("manifest.json", json.dumps(document))
                        archive.writestr("plan.svg", PLAN)
                        if photo is not None:
                            archive.write(photo, "photo.png")

                def write_tasks(document):
                    with ZipFile(library_zip, "w") as archive:
                        archive.writestr(LIBRARY_DOCUMENT, json.dumps(document))

                manifest = dict(schemaVersion="0.1", datasetId="check.smoke",
                                maps=[dict(id="check", name="校验", coordinateSystem="check.world")],
                                baseMaps=[dict(id="plan", mapId="check", path="plan.svg",
                                               viewport=[0, 0, 16, 16], transform=[1, 0, 0, 0, 1, 0])],
                                points=[dict(id="point", position=dict(x=5, z=6))])
                checks["invalid_import_keeps_empty_startup"] = import_map(invalid) and not bridge.packageState["active"]
                write_map(manifest)
                imported = import_map(fixture)
                markers = bridge.pointsData
                checks["map_package_validator_and_projection"] = (
                    imported and bridge.packageState["active"] and bridge.data["key"] == "check"
                    and len(markers) == 1 and markers[0]["my"] == 6 and wait_for(lambda: window.property("sceneReady")))
                hud = window.findChild(QtQuick.QQuickWindow, "prototypeHud")
                hud_map = hud.findChild(QtQuick.QQuickItem, "hudMap")
                checks["hud_uses_the_same_imported_map"] = wait_for(lambda: hud_map.property("mapReady"))
                checks["invalid_import_keeps_active_package"] = import_map(invalid) and bridge.data["key"] == "check"

                task_id, objective_id = "e" * 24, "f" * 24
                point_id = "customs-imported-story"
                story_point = dict(id=point_id, mapId="customs", type="quest.objective",
                                   name="检修点位", position={"x": 8, "z": 9}, modeIds=["pve"],
                                   taskObjectives=[{"taskId": task_id, "objectiveId": objective_id}])
                manifest.update(schemaVersion="0.4", datasetId="check.offline-task",
                                maps=[dict(id="customs", name="海关", coordinateSystem="tarkov:customs", modeIds=["pve"])],
                                points=[story_point], images=[dict(id="photo", path="photo.png")],
                                pointImages=[dict(pointId=point_id, imageId="photo", order=0, caption="检修台照片")])
                manifest["baseMaps"][0].update(mapId="customs")
                photo_path = folder / "photo.png"
                photo = QtGui.QImage(2, 2, QtGui.QImage.Format_RGB32)
                photo.fill(QtGui.QColor("#3f4d41"))
                if not photo.save(str(photo_path)):
                    raise RuntimeError("unable to create test photo")
                write_map(manifest, photo_path)
                map_ready = import_map(fixture) and bridge.data["key"] == "customs"
                bridge.selectPoint(point_id)
                checks["map_and_photo_available_without_task_library"] = (
                    map_ready and any(point["id"] == point_id for point in bridge.pointsData)
                    and not bridge.pointDetails.get("taskObjectiveRows")
                    and any(row.get("caption") == "检修台照片" for row in bridge.pointDetails.get("images", ())))

                story = dict(id=task_id, name="主线导入校验", kind="story", trader="主线剧情",
                             objectives=["找到测试位置"], objective_ids={objective_id: {"name": "找到测试位置"}},
                             requirements=[], requirements_known=False, source="校验资料")
                library = dict(schema=LIBRARY_SCHEMA, format=LIBRARY_FORMAT, dataVersion="release-check",
                               modes={mode: {task_id: story} for mode in ("pve", "pvp", "season")})
                write_tasks(library)
                task_only = type(bridge)(enable_inputs=False, data_dir=folder / "task-only")
                try:
                    task_only.importTaskLibrary(str(library_zip))
                    checks["task_book_available_without_map"] = (
                        wait_for(lambda: not task_only.taskLibraryState["busy"])
                        and task_id in task_only.taskBook.catalog["modes"]["pve"]
                        and not task_only.packageState["active"]
                        and not task_only.task_locations(task_id, objective_id, "pve"))
                    task_only.taskBook.setStatus([task_id], "active")
                    checks["task_progress_editable_without_map"] = task_only.taskBook.journal.state("pve", task_id)["status"] == "active"
                finally:
                    task_only.close()

                bridge.taskBook.journal.manual("pve", [task_id], status="active")
                progress = bridge.taskBook.journal.root / "progress.json"
                original_progress = progress.read_bytes()
                bridge.importTaskLibrary(str(library_zip))
                checks["task_library_import_has_new_story"] = (
                    wait_for(lambda: not bridge.taskLibraryState["busy"])
                    and bridge.taskLibraryState["version"] == library["dataVersion"]
                    and bridge.taskBook.catalog["modes"]["pve"][task_id]["kind"] == "story")
                bridge.selectPoint(point_id)
                checks["task_library_import_refreshes_both_directions"] = (
                    any(row["id"] == point_id for row in bridge.task_locations(task_id, objective_id, "pve"))
                    and any(row["canOpen"] and row["objectiveId"] == objective_id
                            for row in bridge.pointDetails.get("taskObjectiveRows", ())))

                legacy_point = dict(story_point, position={"x": 2, "z": 3})
                write_tasks(dict(library, schema=1, points={"customs": [legacy_point]}))
                bridge.importTaskLibrary(str(library_zip))
                checks["legacy_task_coordinates_cannot_replace_map_point"] = (
                    wait_for(lambda: not bridge.taskLibraryState["busy"])
                    and local_task_library(bridge.config_path.parent)[0] == library
                    and any(point["id"] == point_id and point["mx"] == 8 and point["my"] == 9
                            for point in bridge.pointsData))

                bridge.importTaskLibrary(str(invalid))
                checks["bad_task_library_keeps_valid_data_and_progress"] = (
                    wait_for(lambda: not bridge.taskLibraryState["busy"])
                    and bridge.taskLibraryState["message"].startswith("任务资料包导入失败")
                    and local_task_library(bridge.config_path.parent)[0] == library
                    and progress.read_bytes() == original_progress)

                write_tasks(dict(library, points={"customs": [story_point]}))
                bridge.importTaskLibrary(str(library_zip))
                checks["new_task_library_with_coordinates_is_rejected"] = (
                    wait_for(lambda: not bridge.taskLibraryState["busy"])
                    and bridge.taskLibraryState["message"].startswith("任务资料包导入失败")
                    and local_task_library(bridge.config_path.parent)[0] == library)
            checks["old_map_pointer_untouched"] = (previous.read_bytes() if previous.is_file() else None) == previous_bytes
            checks["interaction_windows_remain_hidden"] = all(not obj.isVisible() for obj in app.allWindows())
        except Exception:
            error = traceback.format_exc()
        result = dict(ok=not error and all(checks.values()) and not warnings, version=VERSION, checks=checks,
                      qml_warnings=warnings, hidden_verification=True, error=error)
        if report:
            path = Path(report)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        bridge.close()
        app.exit(0 if result["ok"] else 1)

    bridge.config_path.parent.mkdir(parents=True, exist_ok=True)
    QtCore.QTimer.singleShot(50, run)
