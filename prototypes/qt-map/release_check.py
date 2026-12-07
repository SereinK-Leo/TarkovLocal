"""Verify the package-only desktop in a hidden process."""
import json
import tempfile
import time
import traceback
from pathlib import Path
from zipfile import ZipFile

from PySide6 import QtCore, QtQuick
from app_paths import VERSION
from official_tasks import LIBRARY_DOCUMENT, LIBRARY_FORMAT, local_task_library


def schedule(app, engine, bridge, window, report, warnings):
    checks = {}
    details = {}

    def wait_for(condition):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and not condition():
            app.processEvents()
            time.sleep(.015)
        return condition()

    def run():
        error = None
        try:
            checks["all_windows_hidden"] = all(not obj.isVisible() for obj in app.allWindows())
            checks["versioned_title"] = VERSION in window.title()
            checks["empty_maps_startup"] = not (bridge.packageState["active"] or bridge.mapOptions or bridge.pointsData)
            checks["empty_startup_has_no_map_assets"] = not (bridge.data["svgUrl"] or bridge.data["rasterUrl"])
            checks["empty_startup_has_no_task_catalog"] = not any(bridge.task_library["modes"].values()) and not bridge.task_library["points"]
            checks["empty_startup_show_import_action"] = window.findChild(QtQuick.QQuickItem,"emptyImportPackage") is not None
            previous = bridge.config_path.parent / "poi_updates/active.json"
            previous_bytes = previous.read_bytes() if previous.is_file() else None

            with tempfile.TemporaryDirectory(dir=bridge.config_path.parent) as raw:
                fixture = Path(raw) / "smoke.zip"
                manifest = dict(schemaVersion="0.1", datasetId="check.smoke",
                                maps=[dict(id="check", name="校验", coordinateSystem="check.world")],
                                baseMaps=[dict(id="plan", mapId="check", path="plan.svg",
                                               viewport=[0,0,16,16], transform=[1,0,0,0,1,0])],
                                points=[dict(id="point", position=dict(x=5,z=6))])
                invalid = Path(raw) / "invalid.zip"
                invalid.write_bytes(b"not a zip")

                def import_file(path):
                    bridge.importMapPackage(QtCore.QUrl.fromLocalFile(str(path)).toString())
                    return wait_for(lambda: not bridge.packageState["busy"])

                checks["invalid_import_keeps_empty_startup"] = import_file(invalid) and not bridge.packageState["active"]
                with ZipFile(fixture,"w") as archive:
                    archive.writestr("manifest.json",json.dumps(manifest))
                    archive.writestr("plan.svg",'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><rect width="16" height="16"/></svg>')
                imported=import_file(fixture)
                markers=bridge.pointsData
                checks["map_package_validator_and_projection"] = (
                    imported and bridge.packageState["active"] and bridge.data["key"]=="check"
                    and len(markers)==1 and markers[0]["my"]==6 and wait_for(lambda: window.property("sceneReady")))
                if not checks["map_package_validator_and_projection"]:
                    details["map_package_status"] = bridge.packageState["message"]
                hud=window.findChild(QtQuick.QQuickWindow,"prototypeHud")
                hud_map=hud.findChild(QtQuick.QQuickItem,"hudMap")
                checks["hud_uses_the_same_imported_map"] = wait_for(lambda: hud_map.property("mapReady"))
                checks["invalid_import_keeps_active_package"] = import_file(invalid) and bridge.data["key"]=="check"
                pos = {"x": 8, "z": 8}
                manifest.update(datasetId="check.offline-task",
                                maps=[dict(id="customs", name="海关", coordinateSystem="tarkov:customs", modeIds=["pve"])],
                                points=[])
                manifest["baseMaps"][0].update(mapId="customs")
                manifest["points"] = [dict(id="fixture", type="landmark", position=pos)]
                with ZipFile(fixture,"w") as archive:
                    archive.writestr("manifest.json",json.dumps(manifest))
                    archive.writestr("plan.svg",'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><rect width="16" height="16"/></svg>')
                bridge.taskBook.setOnlyActive(False)
                task_ready = import_file(fixture) and bridge.data["key"]=="customs"
                checks["map_loads_independently_of_tasks"] = task_ready and len(bridge.pointsData) == 1

                task_id, objective_id = "e" * 24, "f" * 24
                bridge.taskBook.journal.manual("pve", [task_id], status="active")
                progress = bridge.taskBook.journal.root / "progress.json"
                original_progress = progress.read_bytes()
                story = dict(id=task_id, name="主线导入校验", kind="story", trader="主线剧情",
                             objectives=["找到测试位置"], objective_ids={objective_id: {"name": "找到测试位置"}},
                             requirements=[], requirements_known=False, source="校验资料")
                story_point = dict(id="customs-imported-story", mapId="customs", type="quest.objective",
                                   name=story["name"], position=pos, modeIds=["pve"],
                                   taskObjectives=[{"taskId": task_id, "objectiveId": objective_id}])
                library = dict(schema=1, format=LIBRARY_FORMAT, dataVersion="release-check", points={"customs": [story_point]},
                               modes={mode: {task_id: story} for mode in ("pve", "pvp", "season")})
                library_zip = Path(raw) / "tasks.zip"
                with ZipFile(library_zip, "w") as archive:
                    archive.writestr(LIBRARY_DOCUMENT, json.dumps(library))
                bridge.importTaskLibrary(str(library_zip))
                checks["task_library_import_has_new_story"] = (
                    wait_for(lambda: not bridge.taskLibraryState["busy"]) and
                    bridge.taskLibraryState["version"] == library["dataVersion"] and
                    bridge.taskBook.catalog["modes"]["pve"][task_id]["kind"] == "story" and
                    bridge.taskBook.journal.state("pve", task_id)["status"] == "active")
                bridge.selectPoint(story_point["id"])
                checks["task_library_import_refreshes_both_directions"] = (
                    any(row["id"] == story_point["id"] for row in bridge.task_locations(task_id, objective_id, "pve")) and
                    any(row["canOpen"] and row["objectiveId"] == objective_id
                        for row in bridge.pointDetails.get("taskObjectiveRows", ())))
                bridge.importTaskLibrary(str(invalid))
                checks["bad_task_library_keeps_valid_data_and_progress"] = (
                    wait_for(lambda: not bridge.taskLibraryState["busy"]) and
                    bridge.taskLibraryState["message"].startswith("任务资料包导入失败") and
                    local_task_library(bridge.config_path.parent)[0] == library and
                    progress.read_bytes() == original_progress)
                malformed = dict(library, points={"customs": [dict(story_point, note=None)]})
                with ZipFile(library_zip, "w") as archive:
                    archive.writestr(LIBRARY_DOCUMENT, json.dumps(malformed))
                bridge.importTaskLibrary(str(library_zip))
                checks["task_library_bad_point_note_never_activates"] = (
                    wait_for(lambda: not bridge.taskLibraryState["busy"]) and
                    bridge.taskLibraryState["message"].startswith("任务资料包导入失败") and
                    local_task_library(bridge.config_path.parent)[0] == library)
            checks["old_map_pointer_untouched"] = (previous.read_bytes() if previous.is_file() else None)==previous_bytes
            checks["interaction_windows_remain_hidden"] = all(not obj.isVisible() for obj in app.allWindows())
        except Exception:
            error=traceback.format_exc()
        result=dict(ok=not error and all(checks.values()) and not warnings, version=VERSION, checks=checks,
                    details=details, qml_warnings=warnings, hidden_verification=True, error=error)
        if report:
            path=Path(report)
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf8")
        bridge.close()
        app.exit(0 if result["ok"] else 1)

    bridge.config_path.parent.mkdir(parents=True,exist_ok=True)
    QtCore.QTimer.singleShot(50,run)
