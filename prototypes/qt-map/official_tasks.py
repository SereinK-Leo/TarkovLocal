"""Read and install task book metadata from local data packages."""
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import BadZipFile, ZipFile

from task_catalog import LIBRARY_SCHEMA, TASK_MODES, validate_catalog


TASK_CATEGORIES = {
    "quest": {"name": "任务"},
    "quest.item": {"name": "物品", "parentId": "quest"},
    "quest.objective": {"name": "目标", "parentId": "quest"},
}
LIBRARY_FORMAT = "tarkovlocal-task-library"
LIBRARY_DOCUMENT = "task-library.json"
MAX_LIBRARY_BYTES = 24_000_000


def empty_task_library():
    return {"schema": LIBRARY_SCHEMA, "format": LIBRARY_FORMAT, "dataVersion": "",
            "modes": {mode: {} for mode in TASK_MODES}}


def validate_library(library):
    if not isinstance(library, dict) or library.get("format") != LIBRARY_FORMAT:
        raise ValueError("请选择 TarkovLocal 任务资料包")
    if not isinstance(library.get("dataVersion"), str) or not 1 <= len(library["dataVersion"]) <= 80:
        raise ValueError("任务资料版本无效")
    schema = library.get("schema")
    if type(schema) is not int or schema not in (1, LIBRARY_SCHEMA):
        raise ValueError("不支持此任务资料包格式版本")
    if schema == 1:
        # Legacy packages duplicated the locations included with the map package.
        library = dict(library, schema=LIBRARY_SCHEMA)
        library.pop("points", None)
    elif "points" in library:
        raise ValueError("任务点位应放在地图包中")
    validate_catalog(library)
    for tasks in library["modes"].values():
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
    return library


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
        document = json.loads(data)
        library = validate_library(document)
        if document is not library:
            data = json.dumps(library, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
        return library, data
    except (BadZipFile, KeyError, TypeError, AttributeError, RecursionError) as error:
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
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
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
