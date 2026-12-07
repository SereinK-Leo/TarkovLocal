"""Read and install local task libraries and their map locations."""
import json
from math import isfinite
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import BadZipFile, ZipFile

from task_catalog import TASK_MODES, validate_catalog


TASK_CATEGORIES = {
    "quest": {"name": "任务"},
    "quest.item": {"name": "物品", "parentId": "quest"},
    "quest.objective": {"name": "目标", "parentId": "quest"},
}
LIBRARY_FORMAT = "tarkovlocal-task-library"
LIBRARY_DOCUMENT = "task-library.json"
MAX_LIBRARY_BYTES = 24_000_000
TASK_POINT_FIELDS = frozenset({"id", "mapId", "type", "position", "floorIds", "modeIds", "sceneIds",
                               "appliesTo", "outline", "taskObjectives", "name", "note", "source"})


def empty_task_library():
    return {"schema": 1, "format": LIBRARY_FORMAT, "dataVersion": "",
            "modes": {mode: {} for mode in TASK_MODES}, "points": {}}


def valid_position(value):
    return isinstance(value, dict) and {"x", "z"} <= value.keys() <= {"x", "y", "z"} and all(
        type(number) in (int, float) and isfinite(number) and abs(number) <= 100_000
        for number in value.values())


def validate_library(library):
    from map_catalog import builtin_maps

    if not isinstance(library, dict) or library.get("format") != LIBRARY_FORMAT:
        raise ValueError("请选择 TarkovLocal 任务资料包")
    if not isinstance(library.get("dataVersion"), str) or not 1 <= len(library["dataVersion"]) <= 80:
        raise ValueError("任务资料版本无效")
    validate_catalog(library)
    modes = library["modes"]
    maps = builtin_maps()
    if set(modes) != set(TASK_MODES):
        raise ValueError("任务资料包须提供三个游戏模式")
    for tasks in modes.values():
        for task in tasks.values():
            if not isinstance(task.get("trader"), str) or not task["trader"]:
                raise ValueError("任务说明格式错误")
            if not all(isinstance(task.get(key, ""), str) for key in ("kind", "description", "faction", "source")):
                raise ValueError("任务说明格式错误")
            if type(task.get("requirements_known")) is not bool or not all(
                isinstance(task.get(key, []), list) for key in ("extra_requirements", "trader_requirements", "maps")
            ):
                raise ValueError("任务前置或地图格式错误")
            if type(task.get("min_level", 0)) is not int:
                raise ValueError("任务等级格式错误")
    point_ids = set()
    points = library.get("points")
    if not isinstance(points, dict) or not points.keys() <= maps.keys():
        raise ValueError("任务点位地图编号无效")
    for map_id, group in points.items():
        if not isinstance(group, list) or len(group) > 10_000:
            raise ValueError("任务点位数量异常")
        for point in group:
            ident = point.get("id")
            if not isinstance(ident, str) or not ident.startswith(map_id + "-") or ident in point_ids:
                raise ValueError("任务点位编号异常")
            point_ids.add(ident)
            if point.get("mapId") != map_id or point.get("type") not in TASK_CATEGORIES:
                raise ValueError("任务点位地图或类型异常")
            if not valid_position(point.get("position")):
                raise ValueError(f"{ident} 的坐标无效")
            if not isinstance(point.get("name"), str) or not isinstance(point.get("note", ""), str):
                raise ValueError(f"{ident} 的名称或备注无效")
            source = point.get("source", {})
            if not isinstance(source, dict) or not isinstance(source.get("name", ""), str):
                raise ValueError(f"{ident} 的来源无效")
            for key in ("floorIds", "modeIds", "sceneIds"):
                values = point.get(key, [])
                if not isinstance(values, list) or any(not isinstance(value, str) for value in values):
                    raise ValueError(f"{ident} 的楼层、模式或场景无效")
            scenes = maps[map_id].get("scenes", {})
            if not set(point.get("sceneIds", ())) <= scenes.keys():
                raise ValueError(f"{ident} 的场景无效")
            applicable = point.get("appliesTo", [])
            if not isinstance(applicable, list):
                raise ValueError(f"{ident} 的场景无效")
            selected_modes = set(point.get("modeIds", ()))
            for selection in applicable:
                mode, scene = selection.get("modeId"), selection.get("sceneId")
                if mode not in modes or scene not in scenes:
                    raise ValueError(f"{ident} 的场景无效")
                selected_modes.add(mode)
            if not selected_modes:
                selected_modes = modes.keys()
            if not selected_modes <= modes.keys():
                raise ValueError(f"{ident} 的模式无效")
            outline = point.get("outline", [])
            if not isinstance(outline, list) or len(outline) > 500 or not all(map(valid_position, outline)):
                raise ValueError(f"{ident} 的区域范围无效")
            refs = point.get("taskObjectives", [])
            if not isinstance(refs, list) or not refs:
                raise ValueError(f"{ident} 缺少任务目标")
            for ref in refs:
                if not any(ref.get("objectiveId") in modes[mode].get(ref.get("taskId"), {}).get("objective_ids", {})
                           for mode in selected_modes):
                    raise ValueError(f"{ident} 引用了不存在的任务目标")
    # Preserve the imported document verbatim on disk. Use only validated task fields in the map renderer.
    runtime_points = {map_id: [{key: value for key, value in point.items() if key in TASK_POINT_FIELDS}
                               for point in group] for map_id, group in points.items()}
    return dict(library, points=runtime_points)


def task_library_path(folder):
    return Path(folder) / LIBRARY_DOCUMENT


def read_task_library(path):
    try:
        with ZipFile(path) as archive:
            entries = archive.infolist()
            if len(entries) != 1 or entries[0].filename != LIBRARY_DOCUMENT:
                raise ValueError("任务资料包的清单不完整")
            if entries[0].file_size > MAX_LIBRARY_BYTES:
                raise ValueError("任务资料包过大")
            data = archive.read(entries[0])
        return validate_library(json.loads(data)), data
    except (BadZipFile, KeyError, TypeError, AttributeError) as error:
        raise ValueError("任务资料包格式无效") from error


def local_task_library(folder):
    path = task_library_path(folder)
    try:
        with path.open("rb") as handle:
            data = handle.read(MAX_LIBRARY_BYTES + 1)
        if len(data) > MAX_LIBRARY_BYTES:
            raise ValueError("任务资料包过大")
        return validate_library(json.loads(data)), ""
    except FileNotFoundError:
        return empty_task_library(), ""
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return empty_task_library(), "本地任务资料校验失败，请重新导入任务资料包"


def save_task_library(folder, data):
    target = task_library_path(folder)
    target.parent.mkdir(parents=True, exist_ok=True)
    staged = None
    try:
        with NamedTemporaryFile(dir=target.parent, suffix=".tmp", delete=False) as handle:
            staged = Path(handle.name)
            handle.write(data)
        staged.replace(target)
    finally:
        if staged is not None:
            staged.unlink(missing_ok=True)
