# TarkovLocal 地图数据包 0.2

0.2 继承 [0.1 格式](../v0.1/README.md)。`schemaVersion` 使用 `"0.2"`。`maps[].id` 使用[内置地图目录](builtin-maps.json)中的键。游戏模式按需使用 `pvp`、`pve` 和 `season`。地图可以选择提供哪些官方场景。界面统一显示软件内置的地图名、模式名和场景名。清单中的地图和场景 `name` 字段可省略，旧包填写过的名称仍允许导入。

底图、点位和其他记录通过 `mapId` 引用包内地图。底图、楼层和坐标校准由作者提供。界面依次显示模式、地图、场景、楼层和底图样式，仅提供当前包可用的选项。

## 游戏日志与场景

自动切图使用内置目录中的 `logIds`。地图包作者可以使用下表的场景编号，让带有相应场景信息的游戏日志选中这些场景。

日志的 `Session mode` 中，`Regular`／`PVP` 对应 `pvp`，`PVE` 对应 `pve`，`PvpSeason`／`Seasonal`／`SZN` 对应 `season`。当前对局缺少可识别模式时沿用玩家所选模式。

| 地图编号 | 场景编号 | 游戏场景 |
| --- | --- | --- |
| `factory` | `day` | 工厂白天 |
| `factory` | `night` | 工厂夜间 |
| `ground-zero` | `standard` | 中心区普通场景 |
| `ground-zero` | `21-plus` | 中心区 21+ 场景 |

只提供白天底图的工厂包可以只声明 `day`。昼夜可以使用同一张底图，方法是同时声明 `day` 和 `night`，并给底图设置 `"appliesTo": [{"sceneId": "day"}, {"sceneId": "night"}]`，或省略底图的场景限制以覆盖所有已声明场景。

同一底图样式内优先选单场景底图，其次选跨场景共用底图。同一场景、楼层、模式和样式内的同级底图仍须唯一。日志只提供地图编号时，可以自动进入当前模式下未分场景的地图。若目标地图、模式、场景或底图不可用，则继续显示当前视图。专题点位可通过分类和筛选方案组织。

现有 0.1 包按原规则导入。使用内置地图编号的 0.1 包也可以参与自动切图。

在 `standards/map-data` 中运行 `python v0.1/validate_package.py 地图包.zip` 可校验 0.1 和 0.2 包。运行 `python v0.1/validate_package.py --print-schema 0.2` 可输出 0.2 JSON Schema。
