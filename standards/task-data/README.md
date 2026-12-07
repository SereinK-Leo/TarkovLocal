# TarkovLocal 任务资料包

任务资料包是 ZIP 文件，根目录只有一个 UTF-8 编码的 `task-library.json`。它提供任务书条目及其地图位置。底图、普通点位和实景图使用[地图数据包](../map-data/v0.3/README.md)。

`schema` 标识读取规则，`dataVersion` 标识作者发布的资料版本。`modes` 包含 `pve`、`pvp` 和 `season`。同一任务在不同模式中可以具有不同说明和目标。任务和目标分别使用稳定的 24 位小写十六进制编号。任务进度用模式和任务编号查找。

以下为虚构的课题和位置。单个任务条目的示例需放入 `modes` 中对应模式的编号字典。

```json
{
  "id": "111111111111111111111111",
  "name": "检修准备",
  "kind": "task",
  "trader": "维修员",
  "objectives": ["抵达检修台"],
  "objective_ids": {
    "222222222222222222222222": {"name": "抵达检修台"}
  },
  "requirements": [],
  "requirements_known": false,
  "fail_links": [],
  "source": "示例任务作者"
}
```

根对象使用 `"schema": 1`、`"format": "tarkovlocal-task-library"`，并在 `points` 中按地图编号组织点位数组。例如 `points.factory` 可含以下条目。

```json
{
  "id": "factory-demo-workbench",
  "mapId": "factory",
  "type": "quest.objective",
  "name": "检修台",
  "position": {"x": 8, "z": 6},
  "modeIds": ["pve"],
  "taskObjectives": [
    {"taskId": "111111111111111111111111", "objectiveId": "222222222222222222222222"}
  ]
}
```

地图包为该地图声明 `tarkov:<地图 ID>` 坐标系后，客户端用底图校准绘制这些任务点。点位可包含楼层、场景、轮廓和来源。实景图在地图包中用 `pointImages[].pointId` 关联到对应点位编号。

将资料包交给玩家后，可通过「设置 → 本地资料 → 导入任务资料包」导入。任务资料校验通过后才会启用，个人进度与资料包独立保存。
