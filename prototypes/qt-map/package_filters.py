"""Personal category presets and item lists keyed by data package identity."""

import json

from PySide6 import QtCore
from app_paths import SOURCE
from task_catalog import atomic_json

COMBO_NAMES = {"stack": "物资叠放", "bag": "搜刮包", "tiles": "组合格"}


class PackageFilters(QtCore.QObject):
    changed = QtCore.Signal()

    def __init__(self, bridge):
        super().__init__(bridge)
        self.bridge = bridge
        self.path = bridge.config_path.parent / "package-filters.json"
        self.message = ""
        self.data = {}
        try:
            document = json.loads(self.path.read_text(encoding="utf8"))
            if document.get("version") != 1 or not isinstance(document.get("datasets"), dict):
                raise ValueError("格式不受支持")
            self.data = document["datasets"]
        except FileNotFoundError:
            pass
        except (OSError, TypeError, ValueError, AttributeError) as error:
            self.message = "无法读取筛选设置：" + str(error)

    @property
    def package(self):
        return self.bridge._package

    @property
    def entry(self):
        if not self.package:
            return {}
        return self.data.get(self.package.manifest["datasetId"], {})

    def activate(self):
        package = self.package
        key = package.manifest["datasetId"]
        if key not in self.data:
            combat, loot = [], []
            for kind in sorted({p.get("type", "") for p in package.points.values()}):
                parents = {kind}
                parent = package.categories.get(kind, {}).get("parentId")
                while parent:
                    parents.add(parent)
                    parent = package.categories.get(parent, {}).get("parentId")
                label = package.categories.get(kind, {}).get("name", kind)
                if parents & {"spawn", "extract"} or any(word in label for word in ("Boss", "刷点", "危险")):
                    combat.append(kind)
                if parents & {"extract"} or any(word in label for word in ("物资", "文件", "钥匙")):
                    loot.append(kind)
            self.data[key] = dict(plans={"战斗": dict(kinds=combat, cross=[]), "搜刮文件": dict(kinds=loot, cross=[])},
                                  lists={}, plan="", selected="", enabled=False)
            self.save()
        active = self.entry.get("plan")
        if active in self.entry.get("plans", {}):
            self.apply_plan(active)
        self.changed.emit()

    def save(self):
        try:
            atomic_json(self.path, dict(version=1, datasets=self.data))
            self.message = ""
        except OSError as error:
            self.message = "无法保存筛选设置：" + str(error)

    def notify(self):
        self.save()
        self.changed.emit()
        self.bridge.rebuild_points()

    def apply_plan(self, name):
        plan = self.entry["plans"][name]
        kinds = {p.get("type", "") for p in self.package.points.values()}
        self.package.hidden = kinds - set(plan["kinds"])
        self.package.cross = set(plan["cross"])
        self.entry["plan"] = name

    def reset_plan(self, clear_loot=False):
        if self.entry:
            self.entry["plan"] = ""
            if clear_loot:
                self.entry["enabled"] = False
            self.save()
            self.changed.emit()

    @QtCore.Property("QVariantMap", notify=changed)
    def state(self):
        entry = self.entry
        selected = entry.get("selected", "")
        shopping = entry.get("lists", {}).get(selected, {})
        return dict(plans=list(entry.get("plans", {})), plan=entry.get("plan", ""),
                    lists=list(entry.get("lists", {})), selected=selected,
                    enabled=bool(shopping and entry.get("enabled")),
                    items=[dict(id=key, name=self.package.items.get(key, {}).get("name", key))
                           for key in shopping.get("items", [])],
                    icon=shopping.get("icon", "stack"), message=self.message,
                    icons=[dict(id=key, name=name, source=self.combo_icon(key)) for key, name in COMBO_NAMES.items()])

    @staticmethod
    def combo_icon(style):
        return (SOURCE / "icons" / f"combo-{style}.svg").as_uri()

    def loot_selection(self):
        selected = self.entry.get("lists", {}).get(self.entry.get("selected"), {})
        return (set(selected["items"]), self.combo_icon(selected["icon"])) if selected and self.entry.get("enabled") else (None, "")

    @QtCore.Slot(str, str, str, result=bool)
    def categoryPlan(self, action, name, new_name):
        if not self.package:
            return False
        entry = self.entry
        plans = entry["plans"]
        new_name = new_name.strip()[:80]
        if action == "apply" and name in plans:
            self.apply_plan(name)
        elif action == "create" and new_name and new_name not in plans or action == "update" and name in plans:
            key = new_name if action == "create" else name
            kinds = {p.get("type", "") for p in self.package.points.values()}
            plans[key] = dict(kinds=sorted(kinds - self.package.hidden), cross=sorted(self.package.cross))
            entry["plan"] = key
        elif action == "rename" and name in plans and new_name and new_name not in plans:
            plans[new_name] = plans.pop(name)
            if entry["plan"] == name:
                entry["plan"] = new_name
        elif action == "delete" and name in plans:
            del plans[name]
            if entry["plan"] == name:
                entry["plan"] = ""
        else:
            return False
        self.notify()
        return True

    @QtCore.Slot(str, str, str, result=bool)
    def lootList(self, action, name, new_name):
        if not self.package:
            return False
        entry = self.entry
        lists = entry["lists"]
        new_name = new_name.strip()[:80]
        if action == "select" and name in lists:
            entry["selected"] = name
        elif action == "create" and new_name and new_name not in lists:
            lists[new_name] = dict(items=[], icon="stack")
            entry.update(selected=new_name, enabled=False)
        elif action == "rename" and name in lists and new_name and new_name not in lists:
            lists[new_name] = lists.pop(name)
            if entry["selected"] == name:
                entry["selected"] = new_name
        elif action == "delete" and name in lists:
            del lists[name]
            if entry["selected"] == name:
                entry.update(selected=next(iter(lists), ""), enabled=False)
        else:
            return False
        self.notify()
        return True

    @QtCore.Slot(bool)
    def setEnabled(self, enabled):
        if self.entry.get("selected") in self.entry.get("lists", {}):
            self.entry["enabled"] = enabled
            self.notify()

    @QtCore.Slot(str)
    def setIcon(self, style):
        selected = self.entry.get("lists", {}).get(self.entry.get("selected"))
        if selected is not None and style in COMBO_NAMES:
            selected["icon"] = style
            self.notify()

    @QtCore.Slot(str)
    def toggleItem(self, key):
        selected = self.entry.get("lists", {}).get(self.entry.get("selected"))
        if selected is None:
            return
        if key in selected["items"]:
            selected["items"].remove(key)
        elif key in self.package.items:
            selected["items"].append(key)
        else:
            return
        self.notify()

    @QtCore.Slot(str, result="QVariantList")
    def searchItems(self, query):
        if not self.package or not query.strip():
            return []
        token = query.strip().casefold()
        found = []
        for key, row in self.package.items.items():
            name = row.get("name", key)
            if token in name.casefold() or token in key.casefold():
                found.append(dict(id=key, name=name))
        return sorted(found, key=lambda row: row["name"])[:80]
