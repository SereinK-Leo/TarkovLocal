# TarkovLocal 任务资料包

任务资料包是 ZIP 文件，根目录只有一个 UTF-8 编码的 `task-library.json`。它提供任务书所需的名称、说明、前置条件和目标。底图、普通点位、任务点位和实景图随[地图数据包](../map-data/v0.4/README.md)交付。

根对象使用 `"schema": 2` 和 `"format": "tarkovlocal-task-library"`。`dataVersion` 标识作者发布的资料版本。`modes` 包含 `pve`、`pvp` 和 `season`，每个模式的任务以任务编号为键，没有任务时提供空对象。同一任务在不同模式中可以具有不同说明和目标。任务和目标分别使用稳定的 24 位小写十六进制编号。任务进度用模式和任务编号查找。

以下为只有一条虚构 PVE 任务的示例。

```json
{
  "schema": 2,
  "format": "tarkovlocal-task-library",
  "dataVersion": "example-1",
  "modes": {
    "pve": {
      "111111111111111111111111": {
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
    },
    "pvp": {},
    "season": {}
  }
}
```

打开「设置 → 本地资料 → 导入任务资料包」即可更新任务书，个人进度独立保存。任务资料包和地图包可分别导入、独立更新。地图点位使用 `taskObjectives` 中的任务编号和目标编号与任务书联动，同一目标可以关联多个地图点位。

旧版 `schema: 1` 仍可导入。客户端保留其中的任务、目标和来源等元数据，地图位置以导入的地图包为准。重新保存旧版任务资料时，客户端转换为 `schema: 2` 并移除顶层 `points`。原 ZIP 保留原样。
