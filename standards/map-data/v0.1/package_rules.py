"""Reference and geometry checks for a structurally valid map manifest."""

from collections import Counter, defaultdict
from fractions import Fraction
from map_catalog import official_map_metadata


def selection_matches(row, mode, scene):
    if "appliesTo" in row:
        return any(all(pair.get(key, current) == current
                       for key, current in (("modeId", mode), ("sceneId", scene)))
                   for pair in row["appliesTo"])
    return ((not row.get("modeIds") or mode in row["modeIds"])
            and (not row.get("sceneIds") or scene in row["sceneIds"]))


def scene_specific(row, mode, scene):
    if "appliesTo" in row:
        relevant = {pair.get("sceneId") for pair in row["appliesTo"] if pair.get("modeId", mode) == mode}
        return scene is not None and relevant == {scene}
    return row.get("sceneIds") == [scene]


def selections(map_row, records):
    scenes = map_row.get("scenes", {})
    modes = set(map_row.get("modeIds", []))
    if not modes:
        for row in [*records, *scenes.values()]:
            modes.update(row.get("modeIds", []))
            modes.update(pair["modeId"] for pair in row.get("appliesTo", []) if "modeId" in pair)
    legacy = {scene for row in records for scene in row.get("sceneIds", [])}
    for mode in sorted(modes) or [None]:
        available = ([key for key, row in scenes.items() if selection_matches(row, mode, None)]
                     if "scenes" in map_row else sorted(legacy))
        for scene in available or [None]:
            yield mode, scene


def simple_polygon(vertices):
    points = [(Fraction(p["x"]), Fraction(p["z"])) for p in vertices]
    if points[0] == points[-1]:
        points.pop()
    if len(points) < 3 or len(set(points)) != len(points):
        return False
    edges = list(zip(points, points[1:] + points[:1]))
    if sum(a[0] * b[1] - a[1] * b[0] for a, b in edges) == 0:
        return False

    def orientation(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    def on_segment(a, b, p):
        return (min(a[0], b[0]) <= p[0] <= max(a[0], b[0])
                and min(a[1], b[1]) <= p[1] <= max(a[1], b[1]))

    for i, (a, b) in enumerate(edges):
        for j in range(i + 1, len(edges)):
            c, d = edges[j]
            ab_c, ab_d = orientation(a, b, c), orientation(a, b, d)
            if j == i + 1 or (i == 0 and j == len(edges) - 1):
                # Adjacent segments may meet at their endpoint, but cannot backtrack.
                outer, shared, other = (a, b, d) if j == i + 1 else (b, a, c)
                if orientation(outer, shared, other) == 0 and (
                    on_segment(outer, shared, other) or on_segment(shared, other, outer)
                ):
                    return False
                continue
            cd_a, cd_b = orientation(c, d, a), orientation(c, d, b)
            if (ab_c * ab_d < 0 and cd_a * cd_b < 0
                    or ab_c == 0 and on_segment(a, b, c)
                    or ab_d == 0 and on_segment(a, b, d)
                    or cd_a == 0 and on_segment(c, d, a)
                    or cd_b == 0 and on_segment(c, d, b)):
                return False
    return True


def check_manifest(data, builtin_categories, builtin_modes, report):
    def index(rows, path):
        result = {}
        for i, row in enumerate(rows):
            key = row["id"]
            if key in result:
                report(f"{path}[{i}].id", f"编号 {key} 重复")
            result[key] = row
        return result

    def unknown(path, values, allowed):
        for value in values:
            if value not in allowed:
                report(path, f"找不到或不适用的编号 {value}")

    version = data.get("schemaVersion")
    official_only = version in ("0.2", "0.3", "0.4")
    map_rows = [official_map_metadata(row) for row in data["maps"]] if official_only else data["maps"]
    maps = index(map_rows, "maps")
    index(data["baseMaps"], "baseMaps")
    points = index(data["points"], "points")
    images = index(data.get("images", []), "images")
    floors = {}
    modes = builtin_modes.keys() | data.get("customModes", {}).keys()
    mode_names = builtin_modes | data.get("customModes", {})
    actors = data.get("actors", {})
    rules = data.get("actorSpawnRules", {})
    items = data.get("items", {})
    tasks = data.get("tasks", {})
    categories = data.get("customCategories", {})
    first_map = data["maps"][0]["id"]
    records = defaultdict(list)
    bases = defaultdict(list)

    templates = {}
    for key, item in items.items():
        template = item.get("gameTemplateId")
        if template is not None:
            previous = templates.setdefault(template, key)
            if previous != key:
                report(f"items[{key}].gameTemplateId", f"游戏模板 {template} 已由物品 {previous} 引用")
    for task_id, task in tasks.items():
        for objective_id, objective in task.get("objectives", {}).items():
            unknown(f"tasks[{task_id}].objectives[{objective_id}].itemIds", objective.get("itemIds", []), items)

    for key, row in maps.items():
        path = f"maps[{key}]"
        floors[key] = index(row.get("floors", []), f"{path}.floors")
        for floor_id, floor in floors[key].items():
            if "heightRange" in floor and floor["heightRange"][0] >= floor["heightRange"][1]:
                report(f"{path}.floors[{floor_id}].heightRange", "高度下界必须小于上界")
        unknown(f"{path}.modeIds", row.get("modeIds", []), modes)
        for scene_id, scene in row.get("scenes", {}).items():
            unknown(f"{path}.scenes[{scene_id}].modeIds", scene.get("modeIds", []),
                    row.get("modeIds") or modes)

    def map_id(row):
        return row.get("mapId", first_map)

    def check_selection(row, path, actor_rule=False):
        key = map_id(row)
        if key not in maps:
            report(f"{path}.mapId", f"找不到地图 {key}")
            return
        records[key].append(row)
        map_row = maps[key]
        allowed_modes = map_row.get("modeIds") or modes
        scenes = map_row.get("scenes", {})
        unknown(f"{path}.floorIds", row.get("floorIds", []), floors[key])
        if actor_rule or official_only or map_row.get("modeIds"):
            unknown(f"{path}.modeIds", row.get("modeIds", []), allowed_modes)
        if actor_rule or official_only or "scenes" in map_row:
            unknown(f"{path}.sceneIds", row.get("sceneIds", []), scenes)
        for i, pair in enumerate(row.get("appliesTo", [])):
            for field, allowed in (("modeId", allowed_modes), ("sceneId", scenes)):
                if field in pair:
                    unknown(f"{path}.appliesTo[{i}].{field}", [pair[field]], allowed)

    for key, rule in rules.items():
        check_selection(rule, f"actorSpawnRules[{key}]", actor_rule=True)
        unknown(f"actorSpawnRules[{key}].actorId", [rule["actorId"]], actors)

    for base in data["baseMaps"]:
        key = base["id"]
        check_selection(base, f"baseMaps[{key}]")
        bases[base["mapId"]].append(base)
        a, b, _, d, e, _ = map(Fraction, base["transform"])
        if a * e == b * d:
            report(f"baseMaps[{key}].transform", "底图校准矩阵不可逆")

    for point in data["points"]:
        key = point["id"]
        path = f"points[{key}]"
        check_selection(point, path)
        if "outline" in point and not simple_polygon(point["outline"]):
            report(f"{path}.outline", "轮廓须为有面积、无自交的简单多边形")
        candidates = point.get("candidateItemIds", [])
        unknown(f"{path}.candidateItemIds", candidates, items)
        unknown(f"{path}.itemSpawnChances", point.get("itemSpawnChances", {}), candidates)
        if version == "0.3":
            for i, link in enumerate(point.get("taskObjectives", [])):
                link_path = f"{path}.taskObjectives[{i}]"
                task = tasks.get(link["taskId"])
                if task is None:
                    report(link_path, f"找不到任务 {link['taskId']}")
                elif link["objectiveId"] not in task.get("objectives", {}):
                    report(link_path, f"任务 {link['taskId']} 中找不到目标 {link['objectiveId']}")
        link_keys = set()
        for i, link in enumerate(point.get("links", [])):
            target = link["targetPointId"]
            relation = (link["kind"], target)
            link_path = f"{path}.links[{i}]"
            if target not in points:
                report(link_path, f"找不到目标点位 {target}")
            elif target == key:
                report(link_path, f"不能指向自身 {target}")
            elif map_id(points[target]) != map_id(point):
                report(link_path, f"目标点位 {target} 属于另一张地图")
            if relation in link_keys:
                report(link_path, f"重复的 {link['kind']} 关联，目标 {target}")
            link_keys.add(relation)
        for rule_id, link in point.get("actorSpawns", {}).items():
            rule_path = f"{path}.actorSpawns[{rule_id}]"
            rule = rules.get(rule_id)
            if rule is None or rule["mapId"] != map_id(point):
                report(rule_path, f"本地图找不到角色规则 {rule_id}")
            elif "regionId" in link:
                unknown(f"{rule_path}.regionId", [link["regionId"]], rule.get("regions", {}))

    checked = set(builtin_categories)
    for key in categories:
        chain = set()
        current = key
        while current is not None and current not in checked:
            if current in chain or current not in categories:
                message = "类别父级形成循环" if current in chain else f"找不到父级 {current}"
                report(f"customCategories[{key}].parentId", message)
                break
            chain.add(current)
            current = categories[current].get("parentId")
        else:
            checked.update(chain)
    # Previously published draft packs may use uncatalogued point type IDs.
    used_categories = {row["type"] for row in [*points.values(), *actors.values()] if "type" in row}
    unknown("categoryIcons", data.get("categoryIcons", {}), checked | categories.keys() | used_categories)

    image_keys, order_keys = set(), set()
    for i, link in enumerate(data.get("pointImages", [])):
        point, image, order = link["pointId"], link["imageId"], link["order"]
        path = f"pointImages[{i}]"
        unknown(f"{path}.pointId", [point], points)
        unknown(f"{path}.imageId", [image], images)
        if (point, image) in image_keys:
            report(path, f"点位 {point} 重复关联图片 {image}")
        if (point, order) in order_keys:
            report(path, f"点位 {point} 的图片顺序 {order} 重复")
        image_keys.add((point, image))
        order_keys.add((point, order))

    for key, map_row in maps.items():
        for mode, scene in selections(map_row, records[key]):
            candidates = [base for base in bases[key] if selection_matches(base, mode, scene)]
            for floor in floors[key] or [None]:
                styles = Counter((base.get("style"), official_only and scene_specific(base, mode, scene))
                                 for base in candidates if not base.get("floorIds") or floor in base["floorIds"])
                context = "／".join((
                    map_row["name"], mode_names.get(mode, {}).get("name", mode or "通用模式"),
                    map_row.get("scenes", {}).get(scene, {}).get("name", scene or "通用场景"),
                    floors[key].get(floor, {}).get("name", "整图"),
                ))
                path = f"maps[{key}]"
                if not styles:
                    report(path, f"{context}缺少底图")
                for style, label in (("abstract", "抽象图"), ("satellite", "卫星图")):
                    if any(styles[style, exact] > 1 for exact in (False, True)):
                        report(path, f"{context}有多幅{label}")
