# TarkovLocal

TarkovLocal 是一个 Windows 桌面地图工具，支持主地图、小地图、点位筛选、规划和任务定位。它是《逃离塔科夫》的非官方项目。

## 开始使用

运行 `TarkovLocal.exe`，选择「导入地图包」并打开本地 ZIP。可以用[原创港区示例](standards/map-data/v0.1/examples/linked.zip)试用点位、图文和楼层。实际游戏的底图、点位、实景图和任务资料由单独的数据包提供。

地图包提供任务点位和图文，任务资料包提供任务和目标。在「设置 → 本地资料」分别导入后，主地图、小地图和任务书可通过匹配的任务和目标离线互相定位。玩家的任务进度、备注和标记保存在本机。

- [使用说明](release/docs/使用说明.md)
- [地图数据格式 0.1](standards/map-data/v0.1/README.md)、[0.2](standards/map-data/v0.2/README.md)、[0.3](standards/map-data/v0.3/README.md)、[0.4](standards/map-data/v0.4/README.md)
- [任务资料包格式](standards/task-data/README.md)

## 从源码运行

在 Windows x64 上安装 Python 3.14，从仓库根目录运行以下命令。

```powershell
py -3.14 -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install -r release/requirements-build.txt
& $python prototypes/qt-map/launch.py
```

运行标准测试和离屏自检时使用独立的资料目录。

```powershell
& $python -m unittest discover -s tests
& $python prototypes/qt-map/launch.py --self-test --headless --data-dir work/check-user --report work/source-check.json
```

构建 Windows 便携包见[源码构建](release/源码构建.md)。客户端使用 [GNU GPL v3](LICENSE)。数据包中的素材及其许可由各包的发布者说明。
