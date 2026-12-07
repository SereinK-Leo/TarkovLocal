"""Shared task identifiers, local format validation and atomic JSON writes."""

import json
import re
from pathlib import Path


TASK_MODES = ("pve", "pvp", "season")
MODE_NAMES = {"pve": "PVE", "pvp": "PVP", "season": "赛季服"}
LIBRARY_SCHEMA = 2
ID = re.compile(r"^[a-f0-9]{24}$")
REQUIREMENT_STATES = {"active", "complete", "failed"}


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def valid_id(value):
    return isinstance(value, str) and ID.fullmatch(value) is not None


def validate_catalog(catalog):
    modes = catalog.get("modes")
    if catalog.get("schema") != LIBRARY_SCHEMA or not isinstance(modes, dict) or set(modes) != set(TASK_MODES):
        raise ValueError("任务资料格式错误")
    for tasks in modes.values():
        if not isinstance(tasks, dict) or len(tasks) > 5000:
            raise ValueError("任务数量异常")
        for ident, task in tasks.items():
            if not valid_id(ident) or not isinstance(task, dict) or task.get("id") != ident:
                raise ValueError("任务 ID 错误")
            if not isinstance(task.get("name"), str) or len(task["name"]) > 500:
                raise ValueError("任务名称异常")
            lines = task.get("objectives")
            if not isinstance(lines, list) or len(lines) > 200 or any(not isinstance(line, str) for line in lines):
                raise ValueError("任务目标说明异常")
            goals = task.get("objective_ids", {})
            if not isinstance(goals, dict) or len(goals) > 200 or any(
                not valid_id(key) or not isinstance(row, dict) or not isinstance(row.get("name"), str)
                for key, row in goals.items()
            ):
                raise ValueError("任务目标 ID 异常")
            for relations in (task.get("requirements"), task.get("fail_links", [])):
                if not isinstance(relations, list) or len(relations) > 200:
                    raise ValueError("任务前置或失败条件异常")
                for relation in relations:
                    if not isinstance(relation, dict) or not valid_id(relation.get("task")) or relation["task"] == ident:
                        raise ValueError("关联任务 ID 异常")
                    states = relation.get("states")
                    if not isinstance(states, list) or not states or any(
                        not isinstance(state, str) or state not in REQUIREMENT_STATES for state in states
                    ):
                        raise ValueError("任务前置状态异常")
    json.dumps(catalog, allow_nan=False)
    return catalog
