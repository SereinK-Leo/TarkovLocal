"""Shared map identifiers for package validation and application logs."""

from functools import lru_cache
import json
from pathlib import Path
import sys


@lru_cache
def builtin_maps():
    root = Path(__file__).resolve().parent
    if not getattr(sys, "frozen", False):
        root = root.parent / "v0.2"
    return json.loads((root / "builtin-maps.json").read_text(encoding="utf-8"))


@lru_cache
def log_targets():
    return {log_id: (map_id, scene_id)
            for map_id, row in builtin_maps().items()
            for log_id, scene_id in row["logIds"].items()}


def log_target(log_id):
    return log_targets().get(log_id)


def official_map_metadata(map_row):
    """Apply the catalog labels without modifying the imported manifest."""
    entry = builtin_maps()[map_row["id"]]
    result = dict(map_row, name=entry["name"])
    if "scenes" in map_row:
        declared = map_row["scenes"]
        result["scenes"] = {key: dict(declared[key], name=label)
                            for key, label in entry.get("scenes", {}).items() if key in declared}
    return result
