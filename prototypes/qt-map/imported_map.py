"""Import and project map packages."""

from collections import Counter, defaultdict
from hashlib import file_digest
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from app_paths import DEV_ROOT, FROZEN
from icon_assets import default_icon
from official_tasks import TASK_CATEGORIES, empty_task_library

if not FROZEN:
    sys.path.insert(0, str(DEV_ROOT / "standards/map-data/v0.1"))
from map_catalog import builtin_maps, official_map_metadata
from package_rules import scene_specific, selection_matches, selections
from validate_package import read_manifest, standard, validate_package

OVERVIEW = "@overview"
STYLE_NAMES = {"abstract": "抽象图", "satellite": "卫星图"}


def install_package(source, store, task_library=None):
    """Copy, validate and publish the same archive snapshot into user data."""
    store.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".import-", dir=store) as scratch:
        folder = Path(scratch)
        snapshot = folder / "input.zip"
        shutil.copyfile(source, snapshot)
        issues = validate_package(snapshot)
        if issues:
            messages = [f"{issue.location} · {issue.message}" for issue in issues[:8]]
            if len(issues) > len(messages):
                messages.append(f"另有 {len(issues) - len(messages)} 项校验问题")
            raise ValueError("\n".join(messages))
        with snapshot.open("rb") as payload:
            published = store / file_digest(payload, "sha256").hexdigest()
        if published.is_dir():
            return ImportedMap(published, task_library)
        contents = folder / "contents"
        contents.mkdir()
        with ZipFile(snapshot) as archive:
            for entry in archive.infolist():
                if entry.is_dir():
                    continue
                # The exact staged archive has already passed the portable path checks.
                target = contents.joinpath(*entry.filename.split("/"))
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(entry) as reader, target.open("xb") as writer:
                    shutil.copyfileobj(reader, writer)
        package = ImportedMap(contents, task_library)
        contents.rename(published)
        package.folder = published
        return package


class ImportedMap:
    def __init__(self, folder, task_library=None):
        self.folder = folder
        self.manifest = read_manifest((folder / "manifest.json").read_bytes())
        self.official_only = self.manifest["schemaVersion"] != "0.1"
        _, built_categories, built_modes = standard(self.manifest["schemaVersion"])
        self.categories = built_categories | self.manifest.get("customCategories", {}) | TASK_CATEGORIES
        self.mode_names = built_modes | self.manifest.get("customModes", {})
        self.maps = {row["id"]: official_map_metadata(row) if self.official_only else row
                     for row in self.manifest["maps"]}
        self._author_points = {row["id"]: row for row in self.manifest["points"]}
        self.items = self.manifest.get("items", {})
        self.images = {row["id"]: row for row in self.manifest.get("images", [])}
        self.set_task_library(task_library if task_library is not None else empty_task_library())
        self.actors = self.manifest.get("actors", {})
        self.rules = self.manifest.get("actorSpawnRules", {})
        self.map = next(iter(self.maps))
        self.mode = self.scene = None
        self.floor = OVERVIEW
        self.preferred_style = "abstract"
        self.legacy_base = None
        self.hidden = set()
        self.cross = set()
        self.select_map(self.map)

    def set_task_library(self, library):
        self.points = {key: {field: value for field, value in row.items() if field != "taskObjectives"}
                       for key, row in self._author_points.items()
                       if not self.is_task_category(row.get("type", ""))}
        self.task_catalog = library
        self.add_official_task_points()
        self.task_points = defaultdict(list)
        for point in self.points.values():
            for task_id in dict.fromkeys(ref["taskId"] for ref in point.get("taskObjectives", ())):
                self.task_points[task_id].append(point)
        self.photos = defaultdict(list)
        for row in sorted(self.manifest.get("pointImages", []), key=lambda link: link["order"]):
            ident = row["pointId"]
            point = self.points.get(ident)
            if point and (self.map_id(point) == self.map_id(self._author_points[ident]) and
                          point["position"] == self._author_points[ident]["position"]):
                self.photos[ident].append(row)

    def add_official_task_points(self):
        source = {"name": "项目任务资料"}
        for map_id, meta in self.maps.items():
            if meta["coordinateSystem"] != f"tarkov:{map_id}" or map_id not in self.task_catalog["points"]:
                continue
            labels = builtin_maps()[map_id].get("scenes", {})
            if labels and "scenes" not in meta:
                self.maps[map_id] = dict(meta, scenes={key: {"name": value} for key, value in labels.items()})
            floors = {row["id"] for row in meta.get("floors", [])}
            for row in self.task_catalog["points"][map_id]:
                overlay = {key: value for key, value in row.items() if key != "icon"}
                overlay.update(source=row.get("source", source),
                               floorIds=[key for key in row.get("floorIds", []) if key in floors])
                author = self._author_points.get(row["id"], {})
                if (author.get("icon") and self.map_id(author) == map_id and
                        author["position"] == row["position"]):
                    overlay["icon"] = author["icon"]
                self.points[row["id"]] = overlay

    @property
    def title(self):
        return self.manifest.get("title", self.manifest["datasetId"])

    def count_summary(self):
        return f"{self.title} · {len(self.points)} 个点位 · {len(self.photos)} 个点位有实景图"

    def map_id(self, row):
        return row.get("mapId", next(iter(self.maps)))

    def map_points(self):
        return [row for row in self.points.values() if self.map_id(row) == self.map]

    def map_bases(self):
        return [row for row in self.manifest["baseMaps"] if row["mapId"] == self.map]

    def map_selections(self, key):
        records = [row for rows in (self.points.values(), self.manifest["baseMaps"], self.rules.values())
                   for row in rows if self.map_id(row) == key]
        return list(selections(self.maps[key], records))

    def select_map(self, key):
        self.map = key
        self.meta = self.maps[key]
        self.floors = {row["id"]: row for row in sorted(self.meta.get("floors", []),
                                                       key=lambda floor: floor["order"])}
        self.floor = OVERVIEW
        self.legacy_base = None
        self.selections = self.map_selections(key)
        modes = self.meta.get("modeIds") or [m for m, _ in self.selections]
        self.select_mode(self.mode if self.mode in modes else modes[0])

    def select_mode(self, mode):
        scenes = [s for m, s in self.selections if m == mode]
        self.mode = mode
        if self.scene not in scenes:
            self.scene = scenes[0]

    def select_log_map(self, key, scene, log_mode=None):
        if key not in self.maps:
            return False
        mode = log_mode or self.mode
        supported = self.selections if key == self.map else self.map_selections(key)
        if all(known is None for known, _ in supported):
            mode = None
        if key == self.map and scene is None:
            scene = self.scene
        if (key, mode, scene) == (self.map, self.mode, self.scene):
            return False
        if (mode, scene) not in supported:
            return False
        floor = self.floor if key == self.map else OVERVIEW
        bases = [row for row in self.manifest["baseMaps"]
                 if row["mapId"] == key and selection_matches(row, mode, scene)]
        if not bases:
            return False
        if floor != OVERVIEW and not any(not row.get("floorIds") or floor in row["floorIds"] for row in bases):
            floor = OVERVIEW
        if key != self.map:
            self.select_map(key)
        self.mode = mode
        self.scene = scene
        self.floor = floor
        return True

    def view(self):
        bases = [row for row in self.map_bases()
                 if selection_matches(row, self.mode, self.scene)
                 and (self.floor == OVERVIEW or not row.get("floorIds") or self.floor in row["floorIds"])]
        styles = {style: [row for row in bases if row.get("style") == style] for style in STYLE_NAMES}
        available = {style: rows for style, rows in styles.items() if rows}
        if available:
            style = self.preferred_style if self.preferred_style in available else next(iter(available))
            choices = available[style]
            if self.official_only:
                choices = [row for row in choices if scene_specific(row, self.mode, self.scene)] or choices
            base = next((r for r in choices if not r.get("floorIds")), choices[0])
            style_options = [dict(id=key, name=STYLE_NAMES[key]) for key in available]
        else:
            if self.official_only:
                bases = [row for row in bases if scene_specific(row, self.mode, self.scene)] or bases
            base = next((r for r in bases if r["id"] == self.legacy_base), None)
            if base is None:
                base = next((r for r in bases if not r.get("floorIds")), bases[0])
            style_options = [dict(id=r["id"], name=r.get("name", r["id"])) for r in bases]
            style = base["id"]
        _, _, width, height = base["viewport"]
        self.base = base
        source = self.url(base["path"])
        vector = base["path"].lower().endswith(".svg")
        modes = self.meta.get("modeIds") or dict.fromkeys(m for m, _ in self.selections)
        scenes = dict.fromkeys(s for m, s in self.selections if m == self.mode)
        return dict(key=self.map, title=self.meta["name"], imported=True, floorId=self.floor,
                    floorName=self.floors.get(self.floor, {}).get("name", "总览"),
                    floors=[dict(id=OVERVIEW, name="总览"), *[dict(id=f["id"], name=f["name"])
                                                             for f in self.floors.values()]],
                    width=width, height=height, bounds=[[0, 0], [width, height]],
                    svgUrl=source if vector else "", rasterUrl="" if vector else source,
                    focusX=width/2, focusY=height/2, points=[], modeId=self.mode or "",
                    sceneId=self.scene or "", styleId=style, styleOptions=style_options,
                    modes=[dict(id=m, name=self.mode_names.get(m, {}).get("name", m)) for m in modes if m],
                    scenes=[dict(id=s, name=self.meta.get("scenes", {}).get(s, {}).get("name", s))
                            for s in scenes if s])

    def floor_ids(self, point, floors=None):
        if point.get("floorIds"):
            return point["floorIds"]
        height = point["position"].get("y")
        if height is None:
            return []
        matches = [f["id"] for f in (self.floors if floors is None else floors).values() if "heightRange" in f
                   and f["heightRange"][0] <= height < f["heightRange"][1]]
        return matches if len(matches) == 1 else []

    def project(self, position):
        a, b, c, d, e, f = self.base["transform"]
        u, v, _, _ = self.base["viewport"]
        x, z = position["x"], position["z"]
        return dict(x=a*x+b*z+c-u, y=d*x+e*z+f-v)

    def task_progress_index(self, objectives):
        result = {}
        for task_id, points in self.task_points.items():
            goals = objectives(task_id)
            for point in points:
                if self.is_task_category(point.get("type", "")) and any(
                    ref["taskId"] == task_id and ref["objectiveId"] in goals for ref in point["taskObjectives"]
                ):
                    result.setdefault(point["id"], set()).add(task_id)
        return result

    def task_locations(self, task_id, objective_ids, mode):
        result = []
        contexts = {}
        for point in self.task_points.get(task_id, ()):
            goals = [ref["objectiveId"] for ref in point["taskObjectives"]
                     if ref["taskId"] == task_id and ref["objectiveId"] in objective_ids]
            if not goals:
                continue
            map_id = self.map_id(point)
            if map_id not in contexts:
                contexts[map_id] = self.selections if map_id == self.map else self.map_selections(map_id)
            pairs = [(m, s) for m, s in contexts[map_id] if m in (mode, None) and selection_matches(point, m, s)]
            if not pairs:
                continue
            preferred = (self.mode, self.scene)
            selected_mode, scene = preferred if map_id == self.map and preferred in pairs else pairs[0]
            meta = self.maps[map_id]
            floors = {row["id"]: row for row in meta.get("floors", ())}
            floor = next(iter(self.floor_ids(point, floors)), OVERVIEW)
            scene_name = meta.get("scenes", {}).get(scene, {}).get("name")
            label = " · ".join(filter(None, (meta["name"], scene_name, floors.get(floor, {}).get("name", "总览"),
                                             self.name(point))))
            result.append(dict(id=point["id"], map=map_id, mode=selected_mode, scene=scene, floor=floor,
                               objectiveIds=goals, label=label))
        return sorted(result, key=lambda row: (row["map"] != self.map, row["label"], row["id"]))

    def url(self, name):
        return (self.folder / name).as_uri()

    def name(self, point):
        kind = point.get("type")
        return point.get("name") or self.categories.get(kind, {}).get("name") or kind or "未命名点位"

    def icon(self, kind, override=None):
        custom = override or self.manifest.get("categoryIcons", {}).get(kind)
        return self.url(custom) if custom else default_icon(kind)

    def active_actors(self, point):
        return dict.fromkeys(self.rules[rid]["actorId"] for rid in point.get("actorSpawns", {})
                             if selection_matches(self.rules[rid],self.mode,self.scene))

    def category_rows(self, filters):
        rows = {row["kind"]: row for row in filters}
        children = defaultdict(list)
        added = set()
        for kind in rows:
            while kind not in added:
                added.add(kind)
                parent = self.categories.get(kind, {}).get("parentId")
                children[parent].append(kind)
                if parent is None:
                    break
                kind = parent

        def collect(kind, ancestors):
            branch = [collect(child, [*ancestors, kind]) for child in children[kind]]
            own = rows.get(kind)
            group = ([own] if own else []) + [row for head, _ in branch for row in head["members"]]
            head = dict(kind=kind, label=self.categories.get(kind, {}).get("name", kind or "未分类"),
                        icon=self.icon(kind), ancestors=ancestors, hasChildren=bool(branch),
                        members=group, count=sum(row["count"] for row in group),
                        visibleCount=sum(row["visibleCount"] for row in group),
                        enabled=all(row["enabled"] for row in group),
                        partiallyEnabled=any(row["enabled"] for row in group) and not all(row["enabled"] for row in group),
                        cross=all(row["cross"] for row in group))
            return head, [head, *(row for _, descendants in branch for row in descendants)]

        return [row for kind in children[None] for row in collect(kind, [])[1]]

    def is_task_category(self, kind):
        while kind:
            if kind in ("quest", "task") or kind.startswith(("quest.", "task.")):
                return True
            kind = self.categories.get(kind, {}).get("parentId")
        return False

    def marker_context(self, point):
        if not selection_matches(point, self.mode, self.scene):
            return None
        kind = point.get("type", "")
        floors = self.floor_ids(point)
        same = self.floor == OVERVIEW or self.floor in floors
        if not same and (not floors or kind not in self.cross):
            return None
        xy = self.project(point["position"])
        _, _, width, height = self.base["viewport"]
        if 0 <= xy["x"] <= width and 0 <= xy["y"] <= height:
            return xy, kind, floors, same
        return None

    def markers(self, query, loot=None, combo="", task_visible=None):
        counts, visible = Counter(), Counter()
        markers = []
        query = query.strip().casefold()
        for point in self.map_points():
            matched = loot.intersection(point.get("candidateItemIds", ())) if loot is not None else set()
            if loot is not None and not matched:
                continue
            context = self.marker_context(point)
            if not context:
                continue
            xy, kind, floors, same = context
            counts.setdefault(kind, 0)
            if task_visible and not task_visible(point["id"]):
                continue
            label = self.name(point)
            counts[kind] += 1
            if kind in self.hidden or query not in (label + " " + point.get("note", "")).casefold():
                continue
            relative = 0
            if not same:
                current = self.floors[self.floor]["order"]
                first = self.floors[floors[0]]["order"]
                relative = 1 if first > current else -1
            icon = self.icon(kind, point.get("icon"))
            actors = [self.actors[ident] for ident in self.active_actors(point)]
            portraits = []
            if not matched and not point.get("icon") and kind not in self.manifest.get("categoryIcons", {}):
                portraits = list(dict.fromkeys(self.url(actor["icon"]) for actor in actors if actor.get("icon")))[:2]
            ai_pmc = kind=="spawn.ai_pmc" or any(actor.get("type") in ("ai_pmc","ai-pmc","spawn.ai_pmc") for actor in actors)
            if len(matched) > 1:
                icon = combo
            elif matched:
                item_icon = self.items[next(iter(matched))].get("icon")
                if item_icon:
                    icon = self.url(item_icon)
            markers.append(dict(id=point["id"], kind=kind, name=label, mx=xy["x"], my=xy["y"],
                                icon=icon, relation=relative, portraits=portraits, aiPmc=ai_pmc,
                                labelColor="#c8e0cf",
                                danger=kind=="hazard" or kind.startswith("hazard.") or self.categories.get(kind,{}).get("name")=="危险区",
                                outline=[self.project(v) for v in point.get("outline", [])],
                                floorName="、".join(self.floors[f]["name"] for f in floors) or (
                                    "楼层未知" if self.floors else "总览")))
            visible[kind] += 1
        categories = [dict(kind=key, label=self.categories.get(key, {}).get("name", key or "未分类"),
                           icon=self.icon(key), count=value, visibleCount=visible[key],
                           enabled=key not in self.hidden, cross=key in self.cross)
                      for key, value in counts.items()]
        return markers, categories

    def detail(self, ident, marker):
        point = self.points[ident]
        lines = []

        def chance(label, value):
            if value is not None:
                rate = f"{value['value'] * 100:.6f}".rstrip("0").rstrip(".")
                lines.append(label + " " + ("约 " if value.get("estimated") else "") + rate + "%")

        chance("本点出现率", point.get("appearanceChance"))
        for item in point.get("candidateItemIds", []):
            row = point.get("itemSpawnChances", {}).get(item)
            if row:
                chance(self.items[item].get("name", item) + (" · 若此处出现" if row.get("givenPointAppears") else " · 刷新率"),
                       row["chance"])
        active = [(rid, link) for rid, link in point.get("actorSpawns", {}).items()
                  if selection_matches(self.rules[rid], self.mode, self.scene)]
        for rid, link in active:
            rule = self.rules[rid]
            actor = rule["actorId"]
            name = self.actors[actor].get("name", actor)
            condition = rule.get("condition")
            label = f"{name}（{condition}）" if condition else name
            if "appearanceChance" in rule:
                chance(label + " · 出场率", rule["appearanceChance"])
            elif label not in lines:
                lines.append(label)
            region = rule.get("regions", {}).get(link.get("regionId"))
            if region:
                if "chanceGivenSpawn" in region:
                    chance("若出场，在" + region["name"] + "刷新的概率", region["chanceGivenSpawn"])
                else:
                    lines.append(region["name"])
        source = point.get("source") or self.manifest.get("source") or {}
        photos = [dict(source=self.url(self.images[rel["imageId"]]["path"]), caption=rel.get("caption", ""))
                  for rel in self.photos.get(ident, [])]
        objectives = []
        objective_rows = []
        for ref in point.get("taskObjectives", ()):
            task = self.task_catalog["modes"].get(self.mode, {}).get(ref["taskId"], {})
            goal = task.get("objective_ids", {}).get(ref["objectiveId"])
            if not goal:
                continue
            title = " · ".join((task["name"], goal["name"]))
            objectives.append(title)
            objective_rows.append(dict(taskId=ref["taskId"], objectiveId=ref["objectiveId"], label=title))
        return dict(id=ident, name=marker["name"], kind=self.categories.get(marker["kind"], {}).get(
                    "name", marker["kind"] or "未分类"), note=point.get("note", ""), floor=marker["floorName"],
                    height=f"高度 {point['position']['y']:.1f}" if "y" in point["position"] else "",
                    relation="本层" if self.floor != OVERVIEW and not marker["relation"] else (
                        "总览" if self.floor == OVERVIEW else "跨层"),
                    source=source.get("name", self.title), images=photos, probabilities=lines,
                    taskObjectives=objectives, taskObjectiveRows=objective_rows,
                    items=[dict(id=item, name=self.items[item].get("name", item),
                                icon=self.url(self.items[item]["icon"]) if "icon" in self.items[item] else "")
                           for item in point.get("candidateItemIds", [])],
                    links=[dict(id=link["targetPointId"], label=link.get("label") or
                                "定位" + self.name(self.points[link["targetPointId"]]),
                                available=selection_matches(self.points[link["targetPointId"]], self.mode, self.scene))
                           for link in point.get("links", []) if link["targetPointId"] in self.points])
