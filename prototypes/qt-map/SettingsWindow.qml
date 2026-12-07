pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: win
    required property var backend
    objectName: "settingsWindow"
    width: 850; height: 780; minimumWidth: 700; minimumHeight: 600; visible: false; transientParent: null
    title: "设置"
    property string materialRole: "base"
    property bool materialApplied: false
    color: "#202927"; palette.window: "#202927"; palette.windowText: "#dce4d9"; palette.text: "#dce4d9"; palette.button: "#34443b"; palette.buttonText: "#e2dac5"; palette.base: "#182321"; palette.highlight: "#61745b"

    property var service: backend.services.state
    signal screenshotDirectoryRequested()
    signal logDirectoryRequested()
    signal gameDirectoryRequested()
    signal mapPackageRequested()
    signal taskLibraryRequested()
    signal pointMediaRequested()
    function openPage(index) { tabs.currentIndex=index; visible=true; requestActivate() }
    function openLocalData() { openPage(4) }
    ColumnLayout {
        anchors.fill: parent; anchors.margins: 14; spacing: 10
        UiTabBar { id: tabs; objectName: "settingsTabs"; Layout.fillWidth: true; UiTabButton { text: "目录定位"; symbol: "folder"; iconThreshold: 125 } UiTabButton { text: "地图外观"; symbol: "palette"; iconThreshold: 125 } UiTabButton { text: "提示音与截图"; symbol: "volume"; iconThreshold: 125 } UiTabButton { text: "快捷键"; symbol: "keyboard"; iconThreshold: 125 } UiTabButton { text: "本地资料"; symbol: "folder"; iconThreshold: 125 } UiTabButton { text: "运行状态"; symbol: "info"; iconThreshold: 125 } }

        UiPageStack {
            currentIndex: tabs.currentIndex; Layout.fillWidth: true; Layout.fillHeight: true
            UiScrollView {
                id: directoryScroll;  contentWidth: availableWidth
                ColumnLayout {
                    width: directoryScroll.availableWidth; spacing: 12
                    Label { text: "游戏数据目录"; font.pixelSize: 18; color: "#d6c59c" }
                    UiHint { text: "游戏日志用于自动切图、任务同步和对局阶段识别。启动时自动检测；换电脑或移动游戏后可重新检测，找不到时再手动选择。";  Layout.fillWidth: true }
                    RowLayout {
                        UiButton { objectName: "detectGamePaths"; text: win.backend.firstUse.state.busy ? "正在检测…" : "重新自动检测"; enabled: !win.backend.firstUse.state.busy; onClicked: win.backend.firstUse.detect() }
                        UiButton { text: "选择游戏安装目录"; symbol: "folder"; onClicked: win.gameDirectoryRequested() }
                    }
                    UiActivityLine { objectName: "directoryActivity"; Layout.fillWidth: true; message: win.backend.firstUse.state.message; busy: win.backend.firstUse.state.busy }
                    Label { text: win.backend.firstUse.state.shotsReady ? "✓ 截图目录已就绪" : "截图目录未找到 · 可先进入游戏截图一次，再重新检测"; wrapMode: Text.Wrap; Layout.fillWidth: true; color: "#c9ba8d" }
                    UiComboBox { model: win.backend.firstUse.state.shots; visible: count>1; Layout.fillWidth: true; onActivated: win.backend.setScreenshotFolder(currentText) }
                    UiButton { objectName: "chooseScreenshots"; text: "选择游戏截图目录"; symbol: "folder"; onClicked: win.screenshotDirectoryRequested() }
                    Label { text: win.backend.screenshotFolder || "尚未选择截图目录"; Layout.fillWidth: true; wrapMode: Text.WrapAnywhere }
                    Label { text: win.backend.firstUse.state.logsReady ? "✓ 日志目录已就绪" : "日志目录未找到 · 请选择游戏安装目录或 Logs"; color: "#c9ba8d" }
                    UiComboBox { model: win.backend.firstUse.state.logs; visible: count>1; Layout.fillWidth: true; onActivated: win.backend.setLogFolder(currentText) }
                    UiButton { objectName: "chooseLogs"; text: "选择游戏日志目录"; symbol: "folder"; onClicked: win.logDirectoryRequested() }
                    Label { text: win.backend.logFolder || "尚未选择日志目录"; Layout.fillWidth: true; wrapMode: Text.WrapAnywhere }
                    UiCheckBox { text: "根据游戏日志自动切换地图和场景"; checked: win.backend.autoMap; onToggled: win.backend.setAutoMap(checked) }
                    Rectangle { Layout.fillWidth: true; height: 1; color: "#40534a" }
                    Label { text: "自动定位"; font.pixelSize: 18; color: "#d6c59c" }
                    Label { text: "日志只读；定位截图是否删除由“提示音与截图”页中的开关控制。任务历史导入在任务书中完成。"; wrapMode: Text.Wrap; Layout.fillWidth: true; color: "#a8c0a5" }
                }
            }
            UiScrollView {
                id: appearanceScroll;  contentWidth: availableWidth
                ColumnLayout {
                    width: appearanceScroll.availableWidth; spacing: 12
                    Label { text: "点位与玩家"; font.pixelSize: 18; color: "#d6c59c" }
                    Label { text: "点位大小 · "+Math.round(win.backend.features.viewPreferences.iconSize)+" 像素" }
                    RowLayout {
                        Layout.fillWidth: true
                        UiSlider { objectName: "iconSizeSlider"; from: 12; to: 48; stepSize: 1; snapMode: Slider.SnapAlways; value: win.backend.features.viewPreferences.iconSize; onMoved: win.backend.features.setDisplay('iconSize',value); Layout.fillWidth: true }
                        UiSpinBox { objectName: "iconSizeNumber"; from: 12; to: 48; editable: true; value: Math.round(win.backend.features.viewPreferences.iconSize); onValueModified: win.backend.features.setDisplay('iconSize',value); Layout.preferredWidth: 120 }
                    }
                    RowLayout {
                        UiButton { text: "小 · 16"; symbol: "target"; onClicked: win.backend.features.setDisplay('iconSize',16) }
                        UiButton { text: "中 · 24"; symbol: "target"; onClicked: win.backend.features.setDisplay('iconSize',24) }
                        UiButton { text: "大 · 32"; symbol: "target"; onClicked: win.backend.features.setDisplay('iconSize',32) }
                        UiButton { text: "默认 · 30 像素"; onClicked: win.backend.features.setDisplay('iconSize',30) }
                    }
                    UiHint { text: "主图和小地图实时同步，按图标可见主体调整。楼层箭头随之缩小，保留清晰下限。";  Layout.fillWidth: true }
                    UiMarkerPreview { Layout.fillWidth: true; markerSize: win.backend.features.viewPreferences.playerSize; markerOpacity: win.backend.features.viewPreferences.playerOpacity }
                    Label { text: "自身标记大小 · "+Math.round(win.backend.features.viewPreferences.playerSize)+" 像素" }
                    UiSlider { from: 10; to: 24; value: win.backend.features.viewPreferences.playerSize; onMoved: win.backend.features.setDisplay('playerSize',value); Layout.fillWidth: true }
                    Label { text: "自身标记不透明度 · "+Math.round(win.backend.features.viewPreferences.playerOpacity*100)+"%" }
                    UiSlider { from: .25; to: 1; value: win.backend.features.viewPreferences.playerOpacity; onMoved: win.backend.features.setDisplay('playerOpacity',value); Layout.fillWidth: true }
                    Rectangle { Layout.fillWidth: true; height: 1; color: "#40534a" }
                    Label { text: "圆盘小地图"; font.pixelSize: 18; color: "#d6c59c" }
                    Label { text: "小地图直径 · "+win.backend.features.hudState.size+" 像素"; color: "#d6c59c" }
                    UiSlider { from: 220; to: 640; value: win.backend.features.hudState.size; Layout.fillWidth: true; onMoved: win.backend.features.setHud(Math.round(value),win.backend.features.hudState.opacity) }
                    Label { text: "小地图不透明度 · "+Math.round(win.backend.features.hudState.opacity*100)+"%" }
                    Label { text: "调整窗口大小只改变可见地图范围；地图缩放比例和边框粗细保持不变。"; wrapMode: Text.Wrap; Layout.fillWidth: true; color: "#a8c0a5" }
                    UiSlider { from: .3; to: 1; value: win.backend.features.hudState.opacity; Layout.fillWidth: true; onMoved: win.backend.features.setHud(win.backend.features.hudState.size,value) }
                    UiHint { text: "浏览模式：左键拖动地图内部移动小窗口，右键拖动平移地图，左键拖动圆形边框调整大小，无需Shift。位置、大小、透明度会自动保存。右键浏览后缩放围绕查看中心，下次截图回到自身位置。路线/画笔模式的左键用于绘制，Esc返回浏览。";  Layout.fillWidth: true }
                    UiButton { objectName: "togglePassthrough"; checkable: true; checked: win.backend.clickThrough; symbol: "hud"; hint: checked ? "鼠标穿透已开启 · 点击恢复交互" : "鼠标穿透已关闭 · 点击开启"; text: (win.backend.clickThrough ? "恢复小地图交互 · " : "开启小地图鼠标穿透 · ")+win.backend.features.viewPreferences.keys[1]; onClicked: win.backend.toggleClickThrough() }
                }
            }
            UiScrollView {
                id: soundScroll;  contentWidth: availableWidth
                ColumnLayout {
                    width: soundScroll.availableWidth; spacing: 12
                    Label { text: "定位截图自动清理"; font.pixelSize: 18; color: "#d6c59c" }
                    UiCheckBox { text: "成功定位后自动删除对应游戏截图"; checked: win.service.autoDelete; onToggled: win.backend.services.setOption('auto_delete_screenshots',checked) }
                    UiHint { text: "仅删除当前截图目录内，文件名、修改时间、大小和文件标识仍匹配的定位截图；不删除普通图片或子目录。";  Layout.fillWidth: true }
                    UiActivityLine { Layout.fillWidth: true; busy: win.service.busy; message: win.service.message }
                    UiButton { text: "清理当前目录的历史定位截图"; symbol: "trash"; enabled: !win.service.busy; onClicked: historyConfirm.open() }
                    Label { text: win.service.message; wrapMode: Text.Wrap; Layout.fillWidth: true; color: "#c4d3ae" }
                    Rectangle { Layout.fillWidth: true; height: 1; color: "#40534a" }
                    Label { text: "对局提示音"; font.pixelSize: 18; color: "#d6c59c" }
                    UiCheckBox { hint: checked ? "战术提示音已开启" : "战术提示音已关闭"; text: "连接服务器 / 正式进图时播放战术提示音"; checked: win.service.sounds; onToggled: win.backend.services.setOption('raid_sounds',checked) }
                    Label { text: "提示音音量 "+win.service.volume+"%" }
                    UiSlider { from: 0; to: 100; value: win.service.volume; Layout.fillWidth: true; onMoved: win.backend.services.setVolume(Math.round(value)) }
                    RowLayout { UiButton { text: "连接试听"; symbol: "volume"; onClicked: win.backend.services.previewTone('connected') } UiButton { text: "进图试听"; symbol: "volume"; onClicked: win.backend.services.previewTone('started') } }
                }
            }
            UiScrollView {
                id: shortcutScroll; objectName: "shortcutScroll";  contentWidth: availableWidth
                ColumnLayout { width: shortcutScroll.availableWidth; spacing: 10
                Label { text: "选择不同的F1至F12；点击应用后立即生效。F10默认在最近定位位置直接添加个人标记。"; wrapMode: Text.Wrap; Layout.fillWidth: true; color: "#b9cfb0" }
                RowLayout { Label { text: "小地图显隐"; Layout.preferredWidth: 160 } UiComboBox { id: keyHud; model: ["F1","F2","F3","F4","F5","F6","F7","F8","F9","F10","F11","F12"]; currentIndex: model.indexOf(win.backend.features.viewPreferences.keys[0]) } }
                RowLayout { Label { text: "鼠标穿透"; Layout.preferredWidth: 160 } UiComboBox { id: keyPass; model: keyHud.model; currentIndex: model.indexOf(win.backend.features.viewPreferences.keys[1]) } }
                RowLayout { Label { text: "当前位置标点"; Layout.preferredWidth: 160 } UiComboBox { id: keyMark; model: keyHud.model; currentIndex: model.indexOf(win.backend.features.viewPreferences.keys[2]) } }
                UiButton { text: "应用快捷键"; symbol: "check"; onClicked: win.backend.features.setShortcuts(keyHud.currentText,keyPass.currentText,keyMark.currentText) }
                UiFeedback { message: win.backend.features.state.message; revision: win.backend.features.state.messageSerial; Layout.fillWidth: true }

            }
            }
            UiScrollView {
                id: updateScroll; objectName: "settingsUpdateScroll";  contentWidth: availableWidth
                ColumnLayout { width: updateScroll.availableWidth; spacing: 10
                Label { text: "本地地图包"; font.pixelSize: 18; color: "#d6c59c" }
                Label {
                    Layout.fillWidth: true
                    text: win.backend.packageState.active ? "当前使用已导入的地图包" : "尚未导入地图包。请选择地图数据 ZIP。"
                    wrapMode: Text.Wrap; color: "#b8ceb0"
                }
                RowLayout {
                    UiButton { objectName: "importMapPackage"; text: "导入地图包"; symbol: "import"; enabled: !win.backend.packageState.busy && !win.backend.taskLibraryState.busy; onClicked: win.mapPackageRequested() }
                    UiButton { text: "实景图与备注分享"; symbol: "export"; visible: win.backend.packageState.active; onClicked: win.pointMediaRequested() }
                }
                UiActivityLine { Layout.fillWidth: true; visible: busy; busy: win.backend.packageState.busy; message: win.backend.packageState.message }
                Label { objectName: "mapPackageStatus"; Layout.fillWidth: true; visible: text.length>0 && !win.backend.packageState.busy; wrapMode: Text.Wrap; textFormat: Text.PlainText; text: win.backend.packageState.message }
                Rectangle { Layout.fillWidth: true; height: 1; color: "#40534a" }
                Label { text: "任务资料"; font.pixelSize: 18; color: "#d6c59c" }
                Label { text: win.backend.taskLibraryState.version; color: "#b8ceb0" }
                UiButton { objectName: "importTaskLibrary"; text: "导入任务资料包"; symbol: "import"; enabled: !win.backend.taskLibraryState.busy && !win.backend.packageState.busy; onClicked: win.taskLibraryRequested() }
                UiActivityLine { Layout.fillWidth: true; visible: message.length > 0; busy: win.backend.taskLibraryState.busy; message: win.backend.taskLibraryState.message }

            }
            }
            UiScrollView {
                Layout.fillWidth: true; Layout.fillHeight: true
                ColumnLayout { width: parent.availableWidth; spacing: 12
                    Repeater { model: win.backend.backgroundWork.rows
                        delegate: UiActivityLine { required property var modelData; Layout.fillWidth: true; busy: modelData.busy; message: modelData.name+" · "+modelData.message }
                    }
                UiTextArea { Layout.fillWidth: true; readOnly: true; wrapMode: TextEdit.Wrap; textFormat: TextEdit.PlainText; text: '定位：'+win.backend.positionStatus+'\n\n地图日志：'+win.backend.logStatus+'\n\n对局/清理：'+win.service.message+'\n\n地图包：'+win.backend.packageState.message+'\n\n任务日志：'+win.backend.taskBook.logStatus+'\n\n任务资料：'+win.backend.taskBook.dataStatus+'\n\nFRP联机：'+win.backend.team.status+'\n\n规划：'+win.backend.team.message+'\n\n个人地图：'+win.backend.features.state.message+'\n\n升级迁移：'+(win.backend.upgradeInfo.message || '无待迁移资料')+'\n'+win.backend.upgradeInfo.backup }
                }
            }
        }
        Label { text: win.backend.appVersion+' · '+(win.backend.headless ? '离屏检查' : ''); color: "#b4c5b4" }
        RowLayout {
            Layout.fillWidth: true
            UiButton { text: "使用说明"; symbol: "task"; onClicked: win.backend.openDocument('使用说明') }
            UiButton { text: "更新日志"; symbol: "clock"; onClicked: win.backend.openDocument('更新日志') }
            UiButton { text: "关于"; symbol: "info"; onClicked: about.open() }
        }
    }
    Dialog {
        background: Rectangle { radius: 12; color: "#202e2a"; border.color: "#52665a" }
 id: about; anchors.centerIn: parent; width: Math.min(440,win.width-40); modal: true; title: "关于塔科夫本地地图"; standardButtons: Dialog.Close; contentItem: Label { text: "版本 "+win.backend.appVersion+"\nQt矢量地图 · 便携数据 · FRP联机\n地图和点位由已导入的数据包提供。资源归属、许可和对应源代码见程序目录licenses。"; wrapMode: Text.Wrap } }
    Dialog {
        background: Rectangle { radius: 12; color: "#202e2a"; border.color: "#52665a" }
 id: historyConfirm; anchors.centerIn: parent; modal: true; title: "清理历史定位截图"; width: Math.min(440,win.width-40); standardButtons: Dialog.Ok | Dialog.Cancel; contentItem: Label { text: "删除当前截图目录内可识别的定位截图；普通图片和子目录保留。删除后不能撤销。"; wrapMode: Text.Wrap } onAccepted: win.backend.services.cleanHistory() }
}
