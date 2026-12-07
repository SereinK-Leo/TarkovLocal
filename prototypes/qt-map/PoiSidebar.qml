pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: sidebar
    required property var backend
    readonly property real iconSize: backend.features.viewPreferences.iconSize
    readonly property real playerSize: backend.features.viewPreferences.playerSize
    readonly property real playerAlpha: backend.features.viewPreferences.playerOpacity
    readonly property bool showNames: backend.features.viewPreferences.showNames
    readonly property string brushColor: backend.features.brushPreferences.color
    readonly property int brushWidth: backend.features.brushPreferences.width
    signal teamRequested()
    signal filesRequested()
    signal customColorRequested()
    signal updateRequested()
    readonly property bool imported: !!backend.sceneData.imported
    property var collapsedCategories: ({})
    onImportedChanged: if (imported) tabs.currentIndex=0
    objectName: "sidebarCard"
    color: "#293732"; radius: 12; antialiasing: true
    border.width: 1; border.color: "#33433c"
    ColumnLayout {
        anchors.fill: parent; anchors.margins: 14; spacing: 8
        UiTabBar {
            id: tabs; objectName: "sidebarTabs"; Layout.fillWidth: true
            onCurrentIndexChanged: if (currentIndex===0) sidebar.backend.team.setTool('pan')
            UiTabButton { text: "点位" }
            UiTabButton { text: "规划"; enabled: !sidebar.imported }
        }
        UiPageStack {
            currentIndex: tabs.currentIndex; Layout.fillWidth: true; Layout.fillHeight: true
            ColumnLayout {
                spacing: 6
                RowLayout {
                    Layout.fillWidth: true; spacing: 4
                    UiTextField {
                    id: search; objectName: "poiSearch"; Layout.fillWidth: true
                    placeholderText: "搜索地点、任务、备注"; text: sidebar.backend.searchText
                    onTextEdited: searchDelay.restart()
                    Timer { id: searchDelay; interval: 180; onTriggered: sidebar.backend.setSearchText(search.text) }
                }
                    UiIconButton { objectName: "clearPoiSearch"; symbol: "close"; hint: "清除搜索"; enabled: search.text.length>0; onClicked: { searchDelay.stop(); sidebar.backend.setSearchText("") } }
                }
                Label { objectName: "filterSummary"; text: "当前筛选："+(sidebar.backend.searchText ? "搜索 · " : "")+sidebar.backend.filterOptions.filter(v => v.enabled).length+"类 · "+(sidebar.backend.hasTaskProgress && sidebar.backend.taskBook.onlyActive ? "仅进行中任务 · " : "")+sidebar.backend.sceneData.floorName; wrapMode: Text.Wrap; Layout.fillWidth: true; color: "#b4c6ad"; font.pixelSize: 12 }
                UiButton { objectName: "resetPoiFilters"; text: "清除筛选 · 显示全部类别"; Layout.fillWidth: true; onClicked: { searchDelay.stop(); sidebar.backend.resetFilters() } }
                Label { text: "没有可见点位：请检查搜索、类别、任务状态及楼层，或清除筛选。"; visible: sidebar.backend.pointsData.length===0; wrapMode: Text.Wrap; Layout.fillWidth: true; color: "#dec796" }
                ColumnLayout {
                    spacing: 0
                    UiCheckBox { objectName: "activeTaskPoints"; text: "仅已接未完成任务点"; visible: sidebar.backend.hasTaskProgress; checked: sidebar.backend.taskBook.onlyActive; onToggled: sidebar.backend.taskBook.setOnlyActive(checked) }
                    UiCheckBox { checked: sidebar.showNames; onToggled: sidebar.backend.features.setShowNames(checked); text: "图标下方显示名称" }
                }
                RowLayout {
                    Layout.fillWidth: true
                    UiButton { text: "默认类别"; visible: !sidebar.imported; Layout.fillWidth: true; onClicked: sidebar.backend.setPreset('default') }
                    UiButton { text: "全选"; Layout.fillWidth: true; onClicked: sidebar.backend.setPreset('all') }
                    UiButton { objectName: "presetNone"; text: "全不选"; Layout.fillWidth: true; onClicked: sidebar.backend.setPreset('none') }
                }
                UiPackageFilters { visible: sidebar.imported; Layout.fillWidth: true; backend: sidebar.backend.packageFilters }
                RowLayout {
                    Layout.fillWidth: true
                    visible: !sidebar.imported
                    UiButton { text: "战斗"; Layout.fillWidth: true; onClicked: sidebar.backend.setPreset('combat') }
                    UiButton { text: "搜刮文件"; Layout.fillWidth: true; onClicked: sidebar.backend.setPreset('loot') }
                }
                RowLayout {
                    Layout.fillWidth: true
                    Label { text: "显示 "+sidebar.backend.pointsData.length+" 个点位"; color: "#adc4b4"; Layout.fillWidth: true }
                    Label { text: "跨层"; color: "#b6caaa" }
                }
                UiScrollView {
                    id: layerScroll; objectName: "layerScroll"; Layout.fillWidth: true; Layout.fillHeight: true;  contentWidth: availableWidth
                    ColumnLayout {
                        width: layerScroll.availableWidth; spacing: 2
                        Repeater {
                            model: sidebar.backend.categoryRows
                            delegate: RowLayout {
                                id: option; required property var modelData; Layout.fillWidth: true; spacing: 2
                                visible: !modelData.ancestors.some(kind => sidebar.collapsedCategories[kind])
                                Layout.leftMargin: modelData.ancestors.length*9
                                readonly property var kinds: modelData.members.map(row => row.kind)
                                UiButton {
                                    visible: option.modelData.hasChildren
                                    text: sidebar.collapsedCategories[option.modelData.kind] ? "▸" : "▾"
                                    implicitWidth: 22; padding: 2
                                    Accessible.name: (sidebar.collapsedCategories[option.modelData.kind] ? "展开" : "收起")+option.modelData.label
                                    onClicked: {
                                        const state=Object.assign({},sidebar.collapsedCategories)
                                        state[option.modelData.kind]=!state[option.modelData.kind]
                                        sidebar.collapsedCategories=state
                                    }
                                }
                                UiCheckBox {
                                    id: layerCheck
                                    objectName: "filter-"+option.modelData.kind; Layout.fillWidth: true
                                    text: option.modelData.label
                                    contentItem: Item {
                                        implicitWidth: 190; implicitHeight: Math.max(28,layerCheck.indicator.height)
                                        RowLayout {
                                            anchors.fill: parent; anchors.leftMargin: layerCheck.indicator.width+layerCheck.spacing; spacing: 6
                                            Image { source: option.modelData.icon; Layout.preferredWidth: 21; Layout.preferredHeight: 21; fillMode: Image.PreserveAspectFit; smooth: true }
                                            Label {
                                                text: option.modelData.label+"  "+(option.modelData.ancestors.length && !option.modelData.hasChildren
                                                      ? option.modelData.count : option.modelData.visibleCount+"/"+option.modelData.count)
                                                Layout.fillWidth: true; elide: Text.ElideRight; color: "#dce4d9"
                                            }
                                        }
                                    }
                                    Accessible.name: option.modelData.label+"图层"
                                    checkState: option.modelData.enabled ? Qt.Checked : option.modelData.partiallyEnabled ? Qt.PartiallyChecked : Qt.Unchecked
                                    nextCheckState: () => checkState===Qt.Checked ? Qt.Unchecked : Qt.Checked
                                    onClicked: sidebar.backend.setCategoryRows(option.kinds,checked,false)
                                }
                                UiCheckBox {
                                    checked: option.modelData.cross; onClicked: sidebar.backend.setCategoryRows(option.kinds,checked,true)
                                    ToolTip.visible: hovered && !pressed && !tipSuppressed; ToolTip.timeout: 2500; ToolTip.text: "跨楼层显示；绿色↑较高，橙色↓较低"
                                    Accessible.name: option.modelData.label+"跨楼层显示"
                                }
                            }
                        }
                        Label { text: "数量按当前楼层和任务筛选统计。跨层时显示高低箭头。"; wrapMode: Text.Wrap; Layout.fillWidth: true; color: "#a1b5a9" }
                    }
                }
                UiButton { objectName: "sidebarUpdate"; text: sidebar.imported ? "地图包与分享" : "地图与点位更新"; Layout.fillWidth: true; onClicked: sidebar.updateRequested() }
                Label { text: "悬停预览 · 单击固定详情 · 双击大图"; color: "#b9cbb9"; font.pixelSize: 11 }
            }
            UiScrollView {
                id: planningScroll;  contentWidth: availableWidth
                ColumnLayout {
                    width: planningScroll.availableWidth; spacing: 10
                    Label { text: "本地图 · 本层规划"; color: "#d6c59c"; font.bold: true }
                    RowLayout {
                        Layout.fillWidth: true; spacing: 3
                        Repeater {
                            model: [{key:"pan",name:"浏览"},{key:"route",name:"路线"},{key:"paint",name:"画笔"}]
                            delegate: UiIconButton {
                                id: toolButton
                                required property var modelData; objectName: "tool-"+modelData.key
                                symbol: modelData.key==='paint' ? "pen" : modelData.key==='route' ? "route" : "pan"
                                hint: (checked ? "当前工具：" : "切换为")+modelData.name
                                checkable: true; checked: sidebar.backend.team.tool===modelData.key
                                onClicked: sidebar.backend.team.setTool(modelData.key)
                            }
                        }
                    }
                    Label { text: sidebar.backend.team.tool==='paint' ? "左键按住绘制；Esc 返回浏览。" : sidebar.backend.team.tool==='route' ? "左键依次添加编号；Esc 返回浏览。" : "拖动浏览；主图右键打开操作菜单。"; wrapMode: Text.Wrap; Layout.fillWidth: true; color: "#b6cbb7" }
                    UiBrushTools { Layout.fillWidth: true; visible: sidebar.backend.team.tool==='paint'; features: sidebar.backend.features; onCustomColorRequested: sidebar.customColorRequested() }
                    UiButton { text: "撤销"; symbol: "undo"; hint: "撤销上一步绘制"; enabled: sidebar.backend.team.canUndo; Layout.fillWidth: true; onClicked: sidebar.backend.team.undoPlan() }
                    UiButton { text: "清空本层路线"; symbol: "route"; visible: sidebar.backend.team.tool!=='paint'; Layout.fillWidth: true; onClicked: sidebar.backend.team.clearLocal('route') }
                    UiButton { objectName: "clearMyPaint"; text: "清除本层手绘"; symbol: "pen"; hint: "清除我的本层手绘，可撤销"; visible: sidebar.backend.team.tool!=='route'; Layout.fillWidth: true; onClicked: sidebar.backend.team.clearLocal('paint') }
                    UiCheckBox { text: "共享我的路线与手绘"; hint: checked ? "已开启共享 · 点击关闭" : "共享已关闭 · 点击开启"; checked: sidebar.backend.team.sharePlans; onToggled: sidebar.backend.team.setSharePlans(checked) }
                    Label { visible: !sidebar.backend.team.active; text: sidebar.backend.team.sharePlans ? "入房后自动共享，无需重新绘制。" : "共享已关闭，入房后仍仅自己可见。"; color: "#a1b5a9"; wrapMode: Text.Wrap; Layout.fillWidth: true }
                    UiButton { text: "房主清除全队本层手绘"; visible: sidebar.backend.team.hosting; Layout.fillWidth: true; onClicked: roomClear.open() }
                    Rectangle { Layout.fillWidth: true; height: 1; color: "#40534a" }
                    Label { text: "定位轨迹"; color: "#d6c59c"; font.bold: true }
                    RowLayout {
                        Layout.fillWidth: true
                        UiCheckBox { text: "显示轨迹"; hint: checked ? "正在显示定位轨迹 · 点击隐藏" : "定位轨迹已隐藏 · 点击显示"; checked: sidebar.backend.features.state.showTrail; onToggled: sidebar.backend.features.setShowTrail(checked); Layout.fillWidth: true }
                        UiButton { text: "清除轨迹"; symbol: "trash"; onClicked: sidebar.backend.features.clearTrail() }
                    }
                    Rectangle { Layout.fillWidth: true; height: 1; color: "#40534a" }
                    UiButton { text: "标记与规划文件"; symbol: "folder"; hint: "导入或导出标记与规划"; Layout.fillWidth: true; onClicked: sidebar.filesRequested() }
                    UiFeedback { message: sidebar.backend.team.message; Layout.fillWidth: true }
                    UiHint { text: "规划按模式、地图保存。清屏可撤销；全队清屏不可撤销。小地图右键浏览，下次截图回中。"; Layout.fillWidth: true }
                }
            }
        }
        UiConnectionStatus { objectName: "sidebarTeamStatus"; team: sidebar.backend.team; visible: !sidebar.imported; Layout.fillWidth: true; onClicked: sidebar.teamRequested() }
    }
    Dialog {
        background: Rectangle { radius: 12; color: "#202e2a"; border.color: "#52665a" }
 id: roomClear; anchors.centerIn: parent; width: 380; title: "清除全队本层手绘"; modal: true; standardButtons: Dialog.Ok | Dialog.Cancel; contentItem: Label { text: "清除全队当前地图、本楼层的手绘，保留数字路线。此操作不可撤销。"; wrapMode: Text.Wrap } onAccepted: sidebar.backend.team.clearRoomPaint() }
}
