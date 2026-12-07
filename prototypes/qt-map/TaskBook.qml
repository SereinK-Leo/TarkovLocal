pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: win
    objectName: "taskBookWindow"
    required property var backend
    property var book: backend.taskBook
    property var selectedIds: []
    property bool merchantMode: false
    property bool calibrating: false
    readonly property string actionScope: selectedIds.length ? "已选 "+selectedIds.length+" 项" : "当前详情任务"
    function openObjective() {
        tabs.currentIndex=0; visible=true; requestActivate()
        Qt.callLater(function() {
            const id=win.book.taskDetails.focusObjective
            const i=(win.book.taskDetails.objectiveRows || []).findIndex(row => row.id===id)
            const row=goalRows.itemAt(i)
            if (row && detailScroll.contentItem) detailScroll.contentItem.contentY=row.y
        })
    }
    function startCalibration() { selectedIds=[];calibrating=true;tabs.currentIndex=0;search.clear();trader.currentIndex=0;onlyMap.checked=false;statusFilter.currentIndex=1;filter() }
    function endCalibration() { selectedIds=[];calibrating=false;statusFilter.currentIndex=0;filter() }
    property var statusKeys: ["current","all","unknown","notaccepted","active","ready","complete","failed"]
    function chosen() { return selectedIds.length ? selectedIds : (book.taskDetails.id ? [book.taskDetails.id] : []) }
    function filter() { book.setFilter(search.text,statusKeys[statusFilter.currentIndex],trader.currentText,onlyMap.checked) }
    function applyStatus(status) { book.setStatus(chosen(),status); if (!book.message) selectedIds=[] }
    function mark(ident,value) { let ids=selectedIds.slice(); if (value && ids.indexOf(ident)<0) ids.push(ident); if (!value) ids=ids.filter(i => i!==ident); selectedIds=ids }
    width: 1180; height: 850; minimumWidth: 960; minimumHeight: 680
    visible: false; transientParent: null
    onVisibleChanged: if (visible && tabs.currentIndex===1) taskGraph.requestFit()
    title: "任务书 · "+book.modeName
    property string materialRole: "base"
    property bool materialApplied: false
    color: "#202927"
    palette.window: "#202927"; palette.windowText: "#dce4d9"; palette.text: "#dce4d9"; palette.button: "#34443b"; palette.buttonText: "#e2dac5"; palette.base: "#182321"; palette.highlight: "#61745b"; palette.placeholderText: "#84978a"
    Connections { target: win.book; function onLocationChoiceRequested() { locationPicker.open() } function onScopeChanged() { win.selectedIds=[];win.calibrating=false; search.clear(); statusFilter.currentIndex=0; trader.currentIndex=0; onlyMap.checked=false } }
    ColumnLayout {
        anchors.fill: parent; anchors.margins: 12; spacing: 8
        RowLayout {
            Layout.fillWidth: true
            Label { text: "角色档案" }
            UiComboBox {
                model: win.book.profiles; textRole: "name"; Layout.preferredWidth: 150
                currentIndex: { for (let i=0; i<model.length; ++i) if (model[i].id===win.book.profileId) return i; return 0 }
                onActivated: function(index) { win.book.switchProfile(model[index].id) }
            }
            UiButton { objectName: "manageProfiles"; text: "档案管理"; symbol: "person"; onClicked: profileManager.open() }
            UiComboBox { enabled: !win.backend.team.active; model: ["PVE","PVP","赛季服"]; currentIndex: model.indexOf(win.book.modeName); onActivated: function(index) { win.backend.setTaskMode(["pve","pvp","season"][index]) } }
            Item { Layout.fillWidth: true }
            UiButton { objectName: "startCalibration"; text: "首次校准"; symbol: "check"; onClicked: win.startCalibration() }
        }
        Label { text: win.book.summary; color: "#c6d9b9"; Layout.fillWidth: true; wrapMode: Text.Wrap }
        Flow {
            Layout.fillWidth: true; spacing: 10
            UiCheckBox { text: "地图仅显示已接未完成任务"; enabled: win.backend.hasTaskProgress; checked: win.book.onlyActive; onToggled: win.book.setOnlyActive(checked) }
            UiButton { objectName: "toggleReady"; text: "待交付点位 "+win.book.readyCounts.shown+"/"+win.book.readyCounts.total; enabled: win.book.readyCounts.total>0; checkable: true; checked: win.book.readyCounts.shown>0; onClicked: { if (win.book.readyCounts.shown>0) win.book.hideReady(); else win.book.showReady() } ToolTip.visible: hovered && !pressed && !tipSuppressed; ToolTip.timeout: 2500; ToolTip.text: "显示或隐藏当前地图视图中的待交付点位，任务状态保持原样" }
        }
        UiTabBar {
            id: tabs; objectName: "taskTabs"; Layout.fillWidth: true
            onCurrentIndexChanged: if (currentIndex===1) taskGraph.requestFit()
            UiTabButton { text: "任务列表"; symbol: "list" }
            UiTabButton { text: "任务线"; symbol: "branch" }
            UiTabButton { text: "日志与历史"; symbol: "clock" }
        }
        UiPageStack {
            currentIndex: tabs.currentIndex; Layout.fillWidth: true; Layout.fillHeight: true
            ColumnLayout {
                RowLayout {
                    Layout.fillWidth: true
                    UiComboBox {
                        objectName: "taskSection"
                        Accessible.name: "任务类别"
                        model: ["全部任务", "商人任务", "主线剧情"]
                        readonly property var sections: ["all", "merchant", "story"]
                        currentIndex: sections.indexOf(win.book.taskSection)
                        Layout.preferredWidth: 112
                        onActivated: function(index) {
                            win.selectedIds = []
                            win.book.setTaskSection(sections[index])
                        }
                    }
                    UiTextField { id: search; Layout.fillWidth: true; placeholderText: "搜索中文名称、商人或任务ID"; onTextEdited: searchTimer.restart(); Timer { id: searchTimer; interval: 180; onTriggered: win.filter() } }
                    UiComboBox { id: statusFilter; model: ["当前任务","全部","未知","未接取","进行中","待交付","已完成","失败/取消"]; onActivated: win.filter() }
                    UiComboBox { id: trader; model: win.book.traders; Layout.preferredWidth: 135; onActivated: win.filter() }
                    UiCheckBox { id: onlyMap; text: "仅当前地图"; onToggled: win.filter() }
                }
                Label { text: win.calibrating ? "校准模式：勾选当前已接任务，再确认。未勾选任务保持原状，已有待交付状态会保留。" : "选择任务查看详情；勾选多项后可批量修改状态。日志不全时使用右上角“首次校准”。"; wrapMode: Text.Wrap; Layout.fillWidth: true; color: win.calibrating ? "#e4cb8b" : "#a9bfb0" }
                ListView {
                    id: taskList; objectName: "taskList"
                    Layout.fillWidth: true; Layout.fillHeight: true; clip: true; spacing: 3
                    model: win.book.taskRows
                    ScrollBar.vertical: UiEdgeScrollBar { view: taskList }
                    delegate: Rectangle {
                        id: row
                        required property var modelData
                        width: taskList.width; height: 48; radius: 4
                        color: modelData.id===win.book.taskDetails.id ? "#354638" : "#1c2b28"
                        RowLayout {
                            anchors.fill: parent; anchors.margins: 4
                            UiCheckBox { Accessible.name: "选择任务："+row.modelData.name; ToolTip.visible: hovered && !pressed && !tipSuppressed; ToolTip.timeout: 2500; ToolTip.text: "勾选用于批量操作，不改变地图显示"; checked: win.selectedIds.indexOf(row.modelData.id)>=0; onToggled: win.mark(row.modelData.id,checked) }
                            Label { text: row.modelData.name; textFormat: Text.PlainText; Layout.fillWidth: true; elide: Text.ElideRight; color: "#e0ddcb" }
                            Label { text: row.modelData.trader; textFormat: Text.PlainText; Layout.preferredWidth: 120; elide: Text.ElideRight; color: "#abbcac" }
                            RowLayout { Layout.preferredWidth: 110; spacing: 5; UiGlyph { Layout.preferredWidth: 15; Layout.preferredHeight: 15; symbol: row.modelData.status==='complete' ? "check" : row.modelData.status==='active' ? "clock" : row.modelData.status==='ready' ? "export" : "info"; color: row.modelData.color } Label { text: row.modelData.statusName; color: row.modelData.color; Layout.fillWidth: true; elide: Text.ElideRight } }
                            Label { text: row.modelData.visible ? "点位已显示" : "点位隐藏"; color: "#9fb39d"; Layout.preferredWidth: 85 }
                            UiButton { text: "详情"; symbol: "info"; onClicked: win.book.selectTask(row.modelData.id) }
                            UiButton { text: "任务线"; symbol: "branch"; onClicked: { win.merchantMode=false;win.book.focusTask(row.modelData.id); tabs.currentIndex=1 } }
                        }
                    }
                    Label {
                        anchors.centerIn: parent; visible: taskList.count===0
                        text: win.backend.taskLibraryState.active ? "当前筛选没有任务。切换到“全部”查看。" : "请在“设置 → 本地资料”导入任务资料包。"
                        color: "#a3b79f"
                    }
                }
                Flow {
                    Layout.fillWidth: true; spacing: 6
                    Label { height: 40; verticalAlignment: Text.AlignVCenter; text: win.selectedIds.length ? "已勾选 "+win.selectedIds.length+" 项" : (win.book.taskDetails.id ? "操作当前详情任务" : "请先选择任务"); color: "#b1c7ac" }
                    UiButton { text: "取消勾选"; symbol: "close"; enabled: win.selectedIds.length>0; onClicked: win.selectedIds=[] }
                    UiButton { objectName: "setTaskStatus"; text: "修改"+win.actionScope+"状态"; visible: !win.calibrating; enabled: win.chosen().length>0; onClicked: statusMenu.open()
                        Menu { id: statusMenu; padding: 5; background: Rectangle { color: "#182623"; border.color: "#70745b"; radius: 4 }
                            UiMenuItem { text: "进行中"; onTriggered: win.applyStatus('active') }
                            UiMenuItem { text: "待交付"; onTriggered: win.applyStatus('ready') }
                            UiMenuItem { text: "已完成"; onTriggered: win.applyStatus('complete') }
                            UiMenuItem { text: "未接取"; onTriggered: win.applyStatus('notaccepted') }
                            UiMenuItem { text: "失败 / 取消"; onTriggered: win.applyStatus('failed') }
                        }
                    }
                    UiButton { objectName: "confirmCalibration"; text: "确认校准 "+win.selectedIds.length+" 项"; visible: win.calibrating; enabled: win.selectedIds.length>0; onClicked: { win.book.calibrate(win.selectedIds); if (!win.book.message) win.endCalibration() } }
                    UiButton { text: "退出校准"; visible: win.calibrating; onClicked: win.endCalibration() }
                }
            }
            ColumnLayout {
                RowLayout {
                    Layout.fillWidth: true
                    UiButton { objectName: "relatedGraphMode"; text: "前置 / 后续"; symbol: "branch"; checkable: true; checked: !win.merchantMode; onClicked: win.merchantMode=false }
                    UiButton { objectName: "merchantGraphMode"; text: "按商人"; symbol: "person"; checkable: true; checked: win.merchantMode; onClicked: win.merchantMode=true }
                    Rectangle {
                        visible: win.merchantMode; Layout.preferredWidth: 36; Layout.preferredHeight: 36; radius: 5; color: "#26382e"; border.color: "#596b54"; clip: true
                        Label { anchors.centerIn: parent; text: (win.book.merchantGraphData.trader || '?').slice(0,1); color: "#e0d4ad" }
                    }
                    UiComboBox {
                        id: merchantPicker; objectName: "merchantGraphTrader"; visible: win.merchantMode; model: win.book.merchantTraders; Layout.preferredWidth: 170
                        currentIndex: Math.max(0,model.indexOf(win.book.merchantGraphData.trader))
                        onActivated: function(index) { win.book.setMerchantGraph(model[index],win.book.merchantGraphData.filter || 'all') }
                        delegate: UiMenuItem {
                            id: merchantOption; required property int index; width: merchantPicker.width; implicitHeight: 40
                            text: merchantPicker.textAt(index); highlighted: merchantPicker.highlightedIndex===index
                            contentItem: RowLayout {
                                spacing: 8
                                Label { text: merchantOption.text; textFormat: Text.PlainText; color: merchantOption.highlighted ? "#fff0bc" : "#e4e9dd"; Layout.fillWidth: true; elide: Text.ElideRight }
                            }
                        }
                    }
                    UiComboBox { objectName: "merchantGraphStatus"; visible: win.merchantMode; model: ["全部任务","未完成／未确认","已完成"]; Layout.preferredWidth: 150; currentIndex: ['all','unfinished','complete'].indexOf(win.book.merchantGraphData.filter || 'all'); onActivated: function(index) { win.book.setMerchantGraph(win.book.merchantGraphData.trader,['all','unfinished','complete'][index]) } }
                    Item { Layout.fillWidth: true }
                    UiButton { text: "适应视图"; symbol: "fit"; onClicked: taskGraph.fit() }
                }
                Label { objectName: "merchantGraphSummary"; visible: win.merchantMode; Layout.fillWidth: true; wrapMode: Text.Wrap; text: win.book.merchantGraphData.trader+" · 已完成 "+win.book.merchantGraphData.complete+" / "+win.book.merchantGraphData.total+" · 未完成或未确认 "+win.book.merchantGraphData.unfinished+"（未确认 "+win.book.merchantGraphData.unknown+"）· 当前显示 "+win.book.merchantGraphData.shown; color: "#c6d9b9" }
                RowLayout {
                    visible: !win.merchantMode
                    UiButton { text: "聚焦详情任务"; symbol: "target"; enabled: !!win.book.taskDetails.id; onClicked: win.book.focusTask(win.book.taskDetails.id) }
                    Label { text: "前后层数" }
                    UiSpinBox { from: 1; to: 4; value: win.book.graphData.depth || 2; onValueModified: win.book.setDepth(value) }
                    UiButton { text: "适应视图"; symbol: "fit"; onClicked: taskGraph.fit() }
                    Label { Layout.fillWidth: true; wrapMode: Text.Wrap; text: win.book.graphData.truncated ? "关联任务过多，仅显示120项" : "单击详情 · 双击聚焦 · 拖动平移 · 滚轮缩放"; color: "#b4c7aa" }
                }
                TaskGraph { id: taskGraph; objectName: "taskGraph"; book: win.book; merchantMode: win.merchantMode; graph: win.merchantMode ? win.book.merchantGraphData : win.book.graphData; onRelatedRequested: function(ident) { win.merchantMode=false;win.book.focusTask(ident) }; Layout.fillWidth: true; Layout.fillHeight: true }
                Label { text: win.merchantMode ? "前置在上、后续在下。绿色：已完成 · 蓝色：进行中 · 金色：待交付 · 灰色：未接取、未完成／未确认。单击详情，双击查看前后置；跨商人前置见详情。" : "多个前置需同时满足；同一连线的多个状态允许任一状态。红色虚线表示失败条件。满足前置不等于已接取；等级、阵营等额外条件见详情。"; wrapMode: Text.Wrap; Layout.fillWidth: true; color: "#9eb29d" }
            }
            ColumnLayout {
                RowLayout {
                    UiButton { text: "选择游戏 Logs 目录"; symbol: "folder"; onClicked: win.directoryRequested() }
                    Label { text: win.backend.logFolder || "尚未选择"; Layout.fillWidth: true; elide: Text.ElideMiddle }
                    Label { text: "未写明模式时" }
                    UiComboBox { model: ["自动识别","PVE","PVP","赛季服"]; property var modes: ["auto","pve","pvp","season"]; currentIndex: modes.indexOf(win.book.modeHint); onActivated: function(index) { win.book.setModeHint(modes[index]) } }
                }
                Label { text: win.book.logStatus; wrapMode: Text.Wrap; Layout.fillWidth: true; color: "#b2c7ab" }
                Label { text: "实时监听最近300个日志文件；历史扫描不限300个。模式不明的事件不会猜测；手动指定模式表示你确认该目录归属。"; wrapMode: Text.Wrap; Layout.fillWidth: true; color: "#9bb09c" }
                RowLayout {
                    Label { text: "历史起始日期" }
                    UiTextField { id: since; text: Qt.formatDate(new Date(Date.now()-30*86400000),'yyyy-MM-dd'); placeholderText: "YYYY-MM-DD"; Layout.preferredWidth: 135 }
                    UiButton { text: "扫描预览"; symbol: "search"; enabled: !win.book.historyPreview.busy; onClicked: win.book.scanHistory(since.text) }
                    UiButton { text: "取消扫描"; symbol: "close"; enabled: win.book.historyPreview.busy; onClicked: win.book.cancelHistory() }
                }
                UiActivityLine { objectName: "historyScanActivity"; busy: win.book.historyPreview.busy; message: win.book.historyPreview.status; Layout.fillWidth: true }
                UiScrollView {
                    Layout.fillWidth: true; Layout.fillHeight: true
                    UiTextArea { text: (win.book.historyPreview.rows || []).join('\n'); readOnly: true; wrapMode: TextEdit.Wrap; selectByMouse: true; textFormat: TextEdit.PlainText }
                }
                RowLayout {
                    Label { text: "日志角色" }
                    UiComboBox { id: logProfile; model: win.book.historyPreview.profiles || []; textRole: "name"; Layout.fillWidth: true; currentIndex: model.length===1 ? 0 : -1; displayText: currentIndex<0 ? '请选择日志角色' : currentText }
                    UiButton { text: "导入当前模式/档案"; symbol: "import"; enabled: win.book.historyPreview.ready && logProfile.currentIndex>=0; onClicked: win.book.importHistory(logProfile.model[logProfile.currentIndex].id) }
                }
                Label { text: "扫描仅预览。请核对角色、模式与起始日期，避免跨角色或重置周期混用；切换档案/模式后需重新扫描。旧日志不能覆盖之后的手动校正。"; wrapMode: Text.Wrap; Layout.fillWidth: true; color: "#b5b294" }
            }
        }
        Rectangle { visible: tabs.currentIndex<2 && !!win.book.taskDetails.id; Layout.fillWidth: true; height: 1; color: "#3d5041" }
        Flow {
            visible: tabs.currentIndex<2 && !!win.book.taskDetails.id; Layout.fillWidth: true; spacing: 6
            Label { text: win.book.taskDetails.name || "请选择任务"; textFormat: Text.PlainText; font.bold: true; width: Math.min(260,win.width-40); height: 40; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight; color: "#decea4" }
            Label { text: win.book.taskDetails.statusName || ""; height: 40; verticalAlignment: Text.AlignVCenter; color: win.book.taskDetails.color || "#afc2a6" }
            UiButton { text: "显示点位 · "+win.actionScope; enabled: win.chosen().length>0; onClicked: win.book.setVisibility(win.chosen(),1) }
            UiButton { text: "恢复自动显示 · "+win.actionScope; enabled: win.chosen().length>0; onClicked: win.book.setVisibility(win.chosen(),-1) }
            UiButton { objectName: "locateTask"; text: "显示并定位"; symbol: "target"; enabled: !!win.book.taskDetails.canLocate; onClicked: win.book.locateTask(win.book.taskDetails.id) }
        }
        UiScrollView {
            id: detailScroll
            visible: tabs.currentIndex<2 && !!win.book.taskDetails.id; Layout.fillWidth: true; Layout.preferredHeight: win.height<760 ? 95 : 138
            contentWidth: availableWidth
            ColumnLayout {
                width: detailScroll.availableWidth
                Label {
                    objectName: "taskDescription"
                    text: win.book.taskDetails.description || ""
                    visible: text.length > 0
                    textFormat: Text.PlainText
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                    color: "#b7c6bc"
                }
                Repeater {
                    id: goalRows
                    model: win.book.taskDetails.objectiveRows || []
                    RowLayout {
                        required property var modelData
                        Layout.fillWidth: true
                        Label { text: parent.modelData.name; textFormat: Text.PlainText; wrapMode: Text.Wrap; Layout.fillWidth: true
                            color: parent.modelData.id && parent.modelData.id===win.book.taskDetails.focusObjective ? "#efcc83" : "#d8ded5" }
                        UiButton { objectName: "locateTaskObjective"; visible: parent.modelData.canLocate; text: "在地图上查看"; symbol: "target"
                            onClicked: win.book.locateObjective(win.book.taskDetails.id,parent.modelData.id) }
                    }
                }
                UiTextArea { Layout.fillWidth: true; readOnly: true; wrapMode: TextEdit.Wrap; textFormat: Text.PlainText; selectByMouse: true; text: '前置：'+(win.book.taskDetails.requirements || '')+'\n失败条件：'+(win.book.taskDetails.failures || '未提供')+'\n其他条件：'+(win.book.taskDetails.extra || '')+'\n状态来源：'+(win.book.taskDetails.recordSource || '')+' · '+(win.book.taskDetails.updated || '') }
            }
        }
        UiFeedback { message: win.book.message; Layout.fillWidth: true }
    }
    Dialog {
        background: Rectangle { radius: 12; color: "#202e2a"; border.color: "#52665a" }

        id: locationPicker; objectName: "taskLocationPicker"; anchors.centerIn: parent; modal: true; title: "选择任务地图 / 楼层 / 点位"; standardButtons: Dialog.Ok | Dialog.Cancel
        width: Math.min(700,win.width-40)
        contentItem: UiComboBox { id: locationChoice; model: win.book.locations; textRole: "label" }
        onAccepted: win.book.chooseLocation(locationChoice.currentIndex)
    }
    Dialog {
        background: Rectangle { radius: 12; color: "#202e2a"; border.color: "#52665a" }

        id: profileManager; objectName: "profileManager"; anchors.centerIn: parent; width: Math.min(480,win.width-40); modal: true; title: "档案管理"; standardButtons: Dialog.Close
        contentItem: ColumnLayout {
            spacing: 12
            Label { text: "当前模式："+win.book.modeName+"。不同角色或重置周期请使用不同档案。"; Layout.fillWidth: true; wrapMode: Text.Wrap }
            UiTextField { id: profileName; placeholderText: "新角色 / 重置周期名称"; Layout.fillWidth: true }
            UiButton { text: "新建档案"; symbol: "person"; enabled: profileName.text.trim().length>0; onClicked: { win.book.newProfile(profileName.text);profileName.clear();profileManager.close() } }
            Rectangle { Layout.fillWidth: true; height: 1; color: "#40534a" }
            Label { text: "恢复会替换当前档案的最近一次进度，执行前会再次确认。"; wrapMode: Text.Wrap; Layout.fillWidth: true; color: "#b8c8ad" }
            UiButton { text: "恢复上次进度…"; symbol: "undo"; onClicked: { profileManager.close();undoConfirm.open() } }
        }
    }
    signal directoryRequested()
    Dialog {
        background: Rectangle { radius: 12; color: "#202e2a"; border.color: "#52665a" }
 id: undoConfirm; anchors.centerIn: parent; modal: true; title: "恢复上次任务进度"; width: Math.min(460,win.width-40); standardButtons: Dialog.Ok | Dialog.Cancel; contentItem: Label { wrapMode: Text.Wrap; text: "恢复最近一次保存前的任务进度，当前进度会另存备份。" } onAccepted: win.book.undo() }
}
