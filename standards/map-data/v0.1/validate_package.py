"""Check a map ZIP without extracting or changing it."""

import argparse
from collections import namedtuple
from functools import lru_cache
from io import BytesIO
import json
import math
from pathlib import Path, PurePosixPath
import posixpath
import re
import sys
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile
import zlib

from map_catalog import builtin_maps
from package_rules import check_manifest


Issue = namedtuple("Issue", "location message")
HERE = Path(__file__).resolve().parent
SCHEMA_VERSIONS = ("0.1", "0.2", "0.3", "0.4")
SVG = "{http://www.w3.org/2000/svg}"
RASTER_FORMATS = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP"}
CSS_URL = re.compile(r"""url\(\s*(?:"([^"]*)"|'([^']*)'|([^)]*?))\s*\)""", re.I)
CSS_IMPORT = re.compile(r"""@import\s+(?:"([^"]+)"|'([^']+)')""", re.I)


@lru_cache
def standard(version="0.1"):
    schema, categories, modes = (json.loads((HERE / file).read_text(encoding="utf-8"))
                                 for file in ("map-package.schema.json", "builtin-categories.json",
                                              "builtin-modes.json"))
    if version != "0.1":
        schema.pop("$id", None)
        schema["title"] = f"TarkovLocal Map Package v{version}"
        schema["properties"]["schemaVersion"]["const"] = version
        schema["properties"]["customModes"] = {"not": {}}
        maps = builtin_maps()
        map_schema = schema["$defs"]["map"]
        map_schema["properties"]["id"] = {"enum": list(maps)}
        map_schema["required"].remove("name")
        map_schema["properties"]["name"]["description"] = "可沿用旧清单中的名称字段，界面使用内置名称。"
        scene_schema = map_schema["properties"]["scenes"]
        scene_schema["description"] = "本包支持的官方场景。界面使用内置名称。"
        scene_schema["additionalProperties"].pop("required")
        scene_ids = {key: list(row.get("scenes", {})) for key, row in maps.items()}
        map_schema["allOf"] = [
            {"if": {"properties": {"id": {"const": key}}},
             "then": {"properties": {"scenes": {"propertyNames": {"enum": scenes}}
                                      if scenes else {"maxProperties": 0}}}}
            for key, scenes in scene_ids.items()
        ]
    if version in ("0.3", "0.4"):
        add_element_schema(schema, external_tasks=version == "0.4")
    return schema, categories, modes


def add_element_schema(schema, external_tasks):
    def record(properties, required=()):
        return {"type": "object", "additionalProperties": False,
                "properties": properties, "required": list(required)}

    def catalog(entry):
        return {"type": "object", "propertyNames": {"$ref": "#/$defs/id"},
                "additionalProperties": entry}

    identifier = {"$ref": "#/$defs/id"}
    properties = schema["properties"]
    properties["items"]["additionalProperties"]["properties"]["gameTemplateId"] = identifier
    if external_tasks:
        reference_id = {"type": "string", "minLength": 24, "maxLength": 24, "not": {"pattern": "[^0-9a-f]"}}
    else:
        reference_id = identifier
        name = {"$ref": "#/$defs/nonblankText"}
        objective = record({
            "name": name,
            "kind": identifier,
            "itemIds": {"$ref": "#/$defs/idList", "minItems": 1},
            "itemCount": {"type": "integer", "minimum": 1},
            "foundInRaid": {"type": "boolean"},
        }, ("name",))
        objective["dependentRequired"] = {"itemCount": ["itemIds"], "foundInRaid": ["itemIds"]}
        properties["tasks"] = catalog(record({
            "name": name,
            "objectives": catalog(objective),
            "source": {"$ref": "#/$defs/source"},
        }, ("name",)))
    schema["$defs"]["point"]["properties"]["taskObjectives"] = {
        "type": "array", "uniqueItems": True,
        "items": record({"taskId": reference_id, "objectiveId": reference_id}, ("taskId", "objectiveId")),
    }


def read_manifest(payload):
    def unique_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"JSON 字段重复 {key}")
            result[key] = value
        return result

    def finite_float(raw):
        value = float(raw)
        if not math.isfinite(value):
            raise ValueError(f"数值超出有限范围 {raw}")
        return value

    return json.loads(payload.decode("utf-8"), object_pairs_hook=unique_pairs,
                      parse_float=finite_float, parse_constant=finite_float)


def archive_members(archive, path_validator, report):
    entries, prefixes = {}, {}
    for entry in archive.infolist():
        path = entry.orig_filename.removesuffix("/")
        if not path_validator.is_valid(path):
            report("ZIP", f"文件路径无效 {path!r}")
            continue
        if path in entries:
            report("ZIP", f"文件路径重复 {path}")
        entries[path] = entry
        parts = path.split("/")
        for count in range(1, len(parts) + 1):
            prefix = "/".join(parts[:count])
            folded = prefix.casefold()
            is_file = count == len(parts) and not entry.is_dir()
            if folded in prefixes and prefixes[folded] != (prefix, is_file):
                report("ZIP", f"Windows 路径冲突 {prefix} 与 {prefixes[folded][0]}")
            prefixes[folded] = (prefix, is_file)
    return {path: entry for path, entry in entries.items() if not entry.is_dir()}


def css_references(css):
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    return [next(value for value in match.groups() if value is not None).strip()
            for pattern in (CSS_URL, CSS_IMPORT) for match in pattern.finditer(css)]


def svg_references(root, raw):
    for element in root.iter():
        if element.tag != f"{SVG}a":
            for key in ("href", "{http://www.w3.org/1999/xlink}href"):
                if key in element.attrib:
                    yield element.attrib[key].strip()
        for value in element.attrib.values():
            yield from css_references(value)
        if element.tag == f"{SVG}style":
            yield from css_references("".join(element.itertext()))
    for instruction in re.findall(rb"<\?xml-stylesheet\b(.*?)\?>", raw, re.S):
        node = ElementTree.fromstring(b"<style " + instruction + b"/>")
        if "href" in node.attrib:
            yield node.attrib["href"].strip()


def local_reference(asset, reference):
    parts = urlsplit(reference)
    if parts.scheme.lower() == "data" or reference.startswith("#"):
        return None
    decoded = unquote(parts.path)
    if parts.scheme or parts.netloc or decoded.startswith("/") or "\\" in decoded or not decoded:
        raise ValueError(f"绘制资源需在包内提供 {reference}")
    path = posixpath.normpath(posixpath.join(posixpath.dirname(asset), decoded))
    if path == ".." or path.startswith("../"):
        raise ValueError(f"绘制资源越出包目录 {reference}")
    return path


def check_assets(data, archive, entries, report, image_module):
    viewports = {}
    visited = set()

    def inspect(asset, location, image=False):
        if asset not in entries:
            report(location, f"缺少包内文件 {asset}")
            return
        if asset in visited:
            return
        visited.add(asset)
        suffix = PurePosixPath(asset).suffix.lower()
        if not image and suffix not in {*RASTER_FORMATS, ".svg", ".css"}:
            return
        try:
            raw = archive.read(entries[asset])
            if suffix == ".svg":
                root = ElementTree.fromstring(raw)
                if root.tag != f"{SVG}svg":
                    raise ValueError("文件内容不是 SVG 图像")
                if "viewBox" in root.attrib:
                    view = tuple(float(value) for value in re.split(r"[\s,]+", root.attrib["viewBox"].strip()))
                    if len(view) != 4 or not all(map(math.isfinite, view)) or min(view[2:]) <= 0:
                        raise ValueError("SVG viewBox 无效")
                    viewports[asset] = view
                references = list(svg_references(root, raw))
            elif suffix == ".css":
                references = css_references(raw.decode("utf-8"))
            else:
                with image_module.open(BytesIO(raw)) as raster:
                    if raster.format != RASTER_FORMATS[suffix]:
                        raise ValueError(f"图像格式为 {raster.format}，与扩展名 {suffix} 不一致")
                    raster.verify()
                with image_module.open(BytesIO(raw)) as raster:
                    raster.load()
                    viewports[asset] = (0, 0, *raster.size)
                references = []
        except (BadZipFile, SyntaxError, image_module.DecompressionBombError,
                OSError, RuntimeError, ValueError, zlib.error) as error:
            report(location, f"{asset} 无法读取（{error}）")
            return
        for reference in references:
            try:
                resource = local_reference(asset, reference)
            except ValueError as error:
                report(asset, str(error))
                continue
            if resource is not None:
                inspect(resource, asset)

    for key in ("baseMaps", "images"):
        for row in data.get(key, []):
            path = row["path"]
            location = f"{key}[{row['id']}]"
            inspect(path, f"{location}.path", image=True)
            if key == "baseMaps" and path in entries and tuple(row["viewport"]) != viewports.get(path):
                report(f"{location}.viewport", f"{path} 的图像尺寸或 SVG viewBox 与声明的视口不一致")
    for table in ("points", "items", "actors"):
        rows = data.get(table, [] if table == "points" else {})
        rows = ((row["id"], row) for row in rows) if table == "points" else rows.items()
        for key, row in rows:
            if "icon" in row:
                inspect(row["icon"], f"{table}[{key}].icon", image=True)
    for key, path in data.get("categoryIcons", {}).items():
        inspect(path, f"categoryIcons[{key}]", image=True)


def validate_package(path):
    """Return diagnostics for one ZIP, with an empty list indicating success."""
    from jsonschema import Draft202012Validator
    from PIL import Image

    issues = []

    def report(location, message):
        issues.append(Issue(location, message))

    schema, categories, modes = standard()
    try:
        with ZipFile(path) as archive:
            entries = archive_members(archive, Draft202012Validator(schema["$defs"]["assetPath"]), report)
            if "manifest.json" not in entries:
                report("ZIP", "根目录缺少 manifest.json")
            if issues:
                return issues
            bad_member = archive.testzip()
            if bad_member is not None:
                return [Issue("ZIP", f"文件 CRC 校验失败 {bad_member}")]
            try:
                data = read_manifest(archive.read(entries["manifest.json"]))
            except (ValueError, RecursionError) as error:
                return [Issue("manifest.json", f"清单不是有效的 UTF-8 JSON（{error}）")]
            version = data.get("schemaVersion", "0.1") if isinstance(data, dict) else "0.1"
            if version not in SCHEMA_VERSIONS:
                return [Issue("manifest.json.schemaVersion",
                              f"不支持的地图包格式 {version!r}，支持 {', '.join(SCHEMA_VERSIONS)}")]
            if version != "0.1":
                schema, categories, modes = standard(version)
            for error in Draft202012Validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER).iter_errors(data):
                report(f"manifest.json {error.json_path}", error.message)
            if not issues:
                check_manifest(data, categories, modes, report)
                check_assets(data, archive, entries, report, Image)
    except (OSError, BadZipFile, RuntimeError, zlib.error) as error:
        report("ZIP", f"无法读取资料包（{error}）")
    return issues


def main(argv=None):
    parser = argparse.ArgumentParser(description="校验 TarkovLocal 地图数据包")
    parser.add_argument("packages", nargs="*", type=Path, help="一个或多个地图 ZIP 路径")
    parser.add_argument("--print-schema", choices=SCHEMA_VERSIONS, help="输出指定版本 JSON Schema")
    args = parser.parse_args(argv)
    if args.print_schema:
        print(json.dumps(standard(args.print_schema)[0], ensure_ascii=True, indent=2))
        return 0
    if not args.packages:
        parser.error("请提供地图 ZIP 路径或 --print-schema")
    failed = False
    for path in args.packages:
        try:
            issues = validate_package(path)
        except ModuleNotFoundError as error:
            if error.name not in {"jsonschema", "PIL"}:
                raise
            parser.exit(2, "缺少校验依赖。请运行 python -m pip install jsonschema Pillow\n")
        if issues:
            failed = True
            for issue in issues:
                print(f"{path} | {issue.location} | {issue.message}", file=sys.stderr)
        else:
            print(f"{path} | 校验通过")
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
