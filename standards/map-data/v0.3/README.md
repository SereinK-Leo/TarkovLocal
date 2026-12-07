# TarkovLocal 地图数据包 0.3

0.3 在 [0.2 格式](../v0.2/README.md)上增加基础元素之间的引用。物品、人物和任务分别保存在 `items`、`actors` 和 `tasks` 中，每个目录按包内稳定编号定义对象。

## 物品与任务目标

[工厂任务示例包](examples/factory-tasks.zip)里的两个工具柜都可以关联到「搜索工具柜」目标。第一个柜子有电池和胶带两种候选物品，第二个柜子只记录了位置。上交同样的物品是另一个目标。

```json
{
  "items": {
    "battery": {"name": "电池", "icon": "assets/icons/battery.svg"},
    "tape": {"name": "胶带", "icon": "assets/icons/tape.svg"}
  },
  "tasks": {
    "maintenance-supplies": {
      "name": "检修补给",
      "objectives": {
        "find": {"name": "搜索工具柜", "kind": "find-item", "itemIds": ["battery", "tape"], "itemCount": 1},
        "handover": {"name": "上交检修物资", "kind": "handover-item", "itemIds": ["battery", "tape"], "itemCount": 1, "foundInRaid": true}
      }
    }
  },
  "points": [{
    "id": "tool-cabinet",
    "mapId": "factory",
    "position": {"x": 9, "z": 6},
    "candidateItemIds": ["battery", "tape"],
    "taskObjectives": [{"taskId": "maintenance-supplies", "objectiveId": "find"}]
  }]
}
```

- `items.<编号>.gameTemplateId` 可附已核实的游戏物品模板编号，便于核对不同来源。一个包内同一游戏模板应只定义一次。点位和任务继续引用包内物品编号。
- `tasks.<编号>.objectives` 的键在同一个任务内保持稳定。`kind` 可记录目标性质。`itemIds` 代表可满足**这一项要求**的备选物品，`itemCount` 是这一组共需的数量。需要分别交一种电池和一种胶带时，分别定义两个目标。`foundInRaid` 表示是否需要带有战局中寻获标记。
- `points[].taskObjectives` 用任务编号和目标编号明确关联，同一目标可落在多个点位。`candidateItemIds` 记录该点已知的刷新候选，可独立省略。
- 这些任务字段按 0.3 格式校验，包内写出的编号须能找到对应记录。程序中的任务书和任务层读取另行导入的[任务资料包](../../task-data/README.md)。

## 与任务书互相定位

请为校准到游戏世界坐标的地图声明 `coordinateSystem: "tarkov:<地图 ID>"`，如海关的 `tarkov:customs`。客户端按底图的 `transform` 投影单独导入的任务点位，并按地图、模式、场景和楼层显示。底图和普通点位随地图包提供。两个资料包导入后，任务书和地图可离线互相定位。

用 `python v0.1/validate_package.py v0.3/examples/factory-tasks.zip` 校验示例包，用 `--print-schema 0.3` 查看完整 JSON Schema。0.1 和 0.2 包继续按原格式导入。
