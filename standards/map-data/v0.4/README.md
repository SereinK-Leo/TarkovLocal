# TarkovLocal 地图数据包 0.4

0.4 沿用 [0.3 的地图、底图、物品和角色规则](../v0.3/README.md)。将清单的 `schemaVersion` 设为 `"0.4"`。地图包提供包括任务点位在内的全部点位。任务名称、说明和目标由单独的[任务资料包](../../task-data/README.md)提供。

## 关联任务目标

在点位的 `taskObjectives` 写入对应的 `taskId` 和 `objectiveId`。两个编号都使用任务资料里的 24 位小写十六进制编号。一个点位可以关联多个目标，同一目标也可以关联多个点位。点位的模式、场景和楼层规则同时适用于这些关联。

```json
{
  "id": "factory-demo-workbench",
  "mapId": "factory",
  "type": "quest.objective",
  "name": "检修台",
  "position": { "x": 8, "z": 6 },
  "modeIds": ["pve"],
  "taskObjectives": [
    {
      "taskId": "111111111111111111111111",
      "objectiveId": "222222222222222222222222"
    }
  ]
}
```

实景图依旧放在地图包内。用 `images` 声明图片文件，用 `pointImages[].pointId` 写入点位自己的 `id`，并在关联记录中填写图片顺序和逐图说明。

地图包可以单独校验和导入。导入任务资料后，当前模式下能同时匹配任务和目标编号的点位会与任务书联动。地图包与任务资料的 `dataVersion` 分别由发布者维护。

## 转换已有 0.3 包

将 `schemaVersion` 改为 `"0.4"` 并移除顶层 `tasks`。如果旧包使用自定的任务或目标编号，先根据任务资料确认对应记录，再更新 `taskObjectives`。保持点位自己的 `id`，以保留与图片的关联。

在 `standards/map-data` 中运行 `python v0.1/validate_package.py 地图包.zip` 进行校验。运行 `python v0.1/validate_package.py --print-schema 0.4` 可导出完整结构。
