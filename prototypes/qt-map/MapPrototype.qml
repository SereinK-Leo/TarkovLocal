pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Effects
import QtQuick.Shapes
import QtQuick.Dialogs

ApplicationWindow {
    id: window
    objectName: "prototypeWindow"
    width: 1280; height: 850
    minimumWidth: 950; minimumHeight: 650
    visible: !backend.headless
    title: "塔科夫 · 本地地图 "+backend.appVersion
    property string materialRole: "base"
    property bool materialApplied: false
    color: materialApplied ? "transparent" : "#202927"
    background: Rectangle { color: window.materialApplied ? "transparent" : "#202927" }
    palette.window: "#202927"
    palette.windowText: "#dce4d9"
    palette.button: "#2b3937"
    palette.buttonText: "#dce4d9"
    palette.text: "#dce4d9"
    palette.base: "#1b282a"
    palette.highlight: "#61745b"
    palette.placeholderText: "#91a79b"
    required property var backend
    property var desktopTray: null
    property var data: backend.sceneData
    readonly property bool hasMap: backend.packageState.active
    property bool sceneReady: hasMap && mainMap.mapReady && (!hud.visible || hudMap.mapReady)
    property bool benchmarking: false
    property real benchmarkPhase: 0
    component MapMenuAction: UiMenuItem {
        id: action
        implicitWidth: 230; implicitHeight: visible ? 34 : 0
        leftPadding: 10; rightPadding: 10
        contentItem: Text {
            text: action.text; font: action.font; color: !action.enabled ? "#91a098" : action.highlighted ? "#fff0bc" : "#e4e9dd"
            verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight
        }
        background: Rectangle { radius: 3; color: action.highlighted && action.enabled ? "#405247" : "transparent" }
    }
    property string detailDirection: ""
    property real detailAnchorX: 0
    property real detailAnchorY: 0
    property string selectionText: "点击点位查看名称"
    property bool taskLocationInHud: false
    onBenchmarkPhaseChanged: if (benchmarking) { mainMap.benchmarkStep(benchmarkPhase); hudMap.benchmarkStep(benchmarkPhase) }
    NumberAnimation on benchmarkPhase { from: 0; to: 1; duration: 4000; running: window.benchmarking }
    header: Rectangle {
        height: 66; color: window.materialApplied ? "transparent" : "#202927"
        RowLayout {
            anchors.fill: parent; anchors.margins: 12; spacing: 8
            UiIconButton { objectName: "toggleSidebar"; visible: window.hasMap; symbol: "menu"; hint: "展开 / 收起点位与规划侧栏"; onClicked: window.backend.features.collapseSidebar(!window.backend.features.viewPreferences.sidebarCollapsed) }
            Label { text: "塔科夫 · 地图"; visible: window.width>=1200; color: "#d6c59c"; font.pixelSize: 18; font.bold: true }
            UiComboBox {
                objectName: "packageMode"; Layout.preferredWidth: 94; visible: count>0
                model: window.data.modes || []; textRole: "name"
                currentIndex: model.findIndex(row => row.id===window.data.modeId)
                onActivated: function(index) { window.backend.setGameMode(model[index].id) }
            }
            UiComboBox {
                visible: window.hasMap; Layout.preferredWidth: 130; model: window.backend.mapOptions; textRole: "name"
                currentIndex: { for (let i=0; i<model.length; ++i) if (model[i].key === window.data.key) return i; return 0 }
                onActivated: function(index) { window.backend.selectMap(model[index].key) }
            }
            UiComboBox {
                objectName: "packageScene"; Layout.preferredWidth: 94; visible: count>0
                model: window.data.scenes || []; textRole: "name"
                currentIndex: model.findIndex(row => row.id===window.data.sceneId)
                onActivated: function(index) { window.backend.selectPackageScene(model[index].id) }
            }
            UiComboBox {
                visible: window.hasMap; model: window.data.floors; textRole: "name"; Layout.preferredWidth: 110
                currentIndex: { for (let i = 0; i < window.data.floors.length; ++i) if (window.data.floors[i].id === window.data.floorId) return i; return 0 }
                onActivated: function(index) { window.backend.selectFloor(window.data.floors[index].id) }
            }
            UiComboBox {
                objectName: "packageStyle"; Layout.preferredWidth: 116; visible: count>0
                model: window.data.styleOptions || []; textRole: "name"
                currentIndex: model.findIndex(row => row.id===window.data.styleId)
                onActivated: function(index) { window.backend.selectPackageStyle(model[index].id) }
            }
            Item { Layout.fillWidth: true }
            UiIconButton { objectName: "openTaskBook"; symbol: "task"; hint: "任务书"; onClicked: { window.taskLocationInHud=false; taskWindow.visible=true; taskWindow.requestActivate() } }
            Rectangle { width: 1; Layout.preferredHeight: 24; color: "#46584e" }
            UiIconButton { symbol: "hud"; visible: window.hasMap; hint: (hud.visible ? "小地图已显示 · 点击隐藏 · " : "小地图已隐藏 · 点击显示 · ")+window.backend.features.viewPreferences.keys[0]; checkable: true; checked: hud.visible; onClicked: hud.visible=!hud.visible }
            UiIconButton { objectName: "openSettings"; symbol: "settings"; hint: "设置"; onClicked: settingsWindow.openPage(0) }
        }
    }
    ColumnLayout {
        anchors.fill: parent; anchors.margins: 12; spacing: 0
        RowLayout {
        Layout.fillWidth: true; Layout.fillHeight: true; spacing: 12
        Item {
            id: sidebarHost
            readonly property bool expanded: !window.backend.features.viewPreferences.sidebarCollapsed
            Layout.preferredWidth: expanded ? 270 : 0; Layout.fillHeight: true
            visible: window.hasMap && (expanded || width>1); clip: true
            Behavior on Layout.preferredWidth { NumberAnimation { duration: window.backend.headless || !window.backend.motion.enabled ? 0 : 160; easing.type: Easing.OutCubic } }
        PoiSidebar {
            id: sidebar
            width: 270; height: parent.height
            visible: sidebarHost.expanded
            backend: window.backend
            onTeamRequested: { if (!window.data.imported) { teamWindow.visible=true;teamWindow.requestActivate() } }
            onUpdateRequested: settingsWindow.openLocalData()
            onFilesRequested: planFiles.open()
            onCustomColorRequested: brushColorPopup.open()
        }
        }
        Item {
            Layout.fillWidth: true; Layout.fillHeight: true
            visible: !window.hasMap
            ColumnLayout {
                anchors.centerIn: parent
                width: Math.min(420,parent.width-48)
                spacing: 14
                Label { text: "尚未导入地图包"; Layout.alignment: Qt.AlignHCenter; font.pixelSize: 22; color: "#e0d5b3" }
                UiButton { objectName: "emptyImportPackage"; text: "导入地图包"; symbol: "import"; Layout.alignment: Qt.AlignHCenter; enabled: !window.backend.packageState.busy; onClicked: mapPackageDialog.open() }
                UiActivityLine {
                    Layout.fillWidth: true
                    busy: window.backend.packageState.busy
                    message: window.backend.packageState.message
                    visible: busy || message.length > 0
                }
            }
        }
        MapViewport {
            visible: window.hasMap
            id: mainMap; objectName: "mainMap"
            Layout.fillWidth: true; Layout.fillHeight: true
            layer.enabled: GraphicsInfo.api!==GraphicsInfo.Software; layer.smooth: true
            layer.effect: MultiEffect { maskEnabled: true; maskSource: mainMapClipMask; maskThresholdMin: 0.5; maskSpreadAtMin: 1.0 }
            scene: window.data; team: window.data.imported ? null : window.backend.team; features: window.data.imported ? null : window.backend.features; brushColor: sidebar.brushColor; brushWidth: sidebar.brushWidth; points: window.backend.pointsData; selectedId: window.backend.selectedPointId; showNames: sidebar.showNames; livePosition: window.backend.positionData; markerSize: sidebar.iconSize; playerSize: sidebar.playerSize; playerOpacity: sidebar.playerAlpha
            onContextRequested: function(mx,my,px,py,ident) {
                if (window.data.imported) return
                window.dismissDetail();mapContext.mx=mx;mapContext.my=my;mapContext.ident=ident
                mapContext.popup(mainMap,px,py)
            }
            Menu {
                id: mapContext; objectName: "mapContextMenu"
                padding: 5; width: 240
                background: Rectangle { color: "#182623"; border.color: "#70745b"; radius: 5 }
                property real mx: 0; property real my: 0; property string ident: ""
                MapMenuAction { objectName: "contextAddMarker"; text: "在此添加标记"; onTriggered: Qt.callLater(function() { window.backend.features.requestMarker(mapContext.mx,mapContext.my) }) }
                MenuSeparator { implicitHeight: visible ? 8 : 0; contentItem: Rectangle { implicitHeight: 1; color: "#45584b" } visible: !!mapContext.ident }
                MapMenuAction {
                    text: "查看点位详情"; visible: !!mapContext.ident
                    onTriggered: {
                        const marker=mainMap.points.find(row => row.id===mapContext.ident)
                        if (!marker) return
                        const p=mainMap.mapToGlobal(mainMap.offsetX+marker.mx*mainMap.viewScale,mainMap.offsetY+marker.my*mainMap.viewScale)
                        window.showDetail(mapContext.ident,p.x,p.y,false,true)
                    }
                }
                MapMenuAction { text: window.backend.features.navigation.id===mapContext.ident ? "取消该点导航" : "导航到此点"; visible: !!mapContext.ident; onTriggered: { if (window.backend.features.navigation.id===mapContext.ident) window.backend.features.clearTarget();else window.backend.features.setTarget(mapContext.ident) } }
                MapMenuAction { text: "编辑个人标记"; visible: mapContext.ident.indexOf('personal-')===0; onTriggered: Qt.callLater(function() { window.backend.features.editMarker(mapContext.ident) }) }
                MenuSeparator { implicitHeight: visible ? 8 : 0; contentItem: Rectangle { implicitHeight: 1; color: "#45584b" } visible: !!window.backend.features.navigation.id }
                MapMenuAction { text: "取消当前导航"; visible: !!window.backend.features.navigation.id && window.backend.features.navigation.id!==mapContext.ident; onTriggered: window.backend.features.clearTarget() }
            }
            onInteractionStarted: window.dismissDetail()
            onPointSelected: function(name) { window.selectionText = name }
            onPointHovered: function(ident,gx,gy) { window.showDetail(ident,gx,gy,false,false) }
            onPointLeft: window.scheduleHide()
            onPointPressed: function(ident,gx,gy) { window.showDetail(ident,gx,gy,false,true) }
            onPointGallery: function(ident) { window.showGallery(ident,false) }
            UiRoundedCorners { anchors.fill: parent; color: "#202927"; radius: 12; visible: GraphicsInfo.api===GraphicsInfo.Software; z: 40 }
            BusyIndicator { anchors.centerIn: parent; running: !window.sceneReady; visible: running }
            UiFeedback { objectName: "mainActionFeedback"; anchors.horizontalCenter: parent.horizontalCenter; anchors.bottom: parent.bottom; anchors.bottomMargin: 12; width: Math.min(500,parent.width-28); message: window.backend.features.state.message; revision: window.backend.features.state.messageSerial; z: 30 }

            Rectangle {
                id: navigationCard; objectName: "navigationCard"
                anchors.top: mapTools.bottom; anchors.right: parent.right; anchors.topMargin: 6; anchors.rightMargin: 10
                width: Math.min(350,mainMap.width-20); height: 42; radius: 5; z: 5
                visible: !!window.backend.features.navigation.id
                color: "#ed20312c"; border.color: "#665f47"
                MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; onWheel: function(wheel) { wheel.accepted=true } }
                RowLayout {
                    anchors.fill: parent; anchors.leftMargin: 10; anchors.rightMargin: 4; spacing: 4
                    Label { text: "◆"; color: "#d7bd7b"; font.pixelSize: 12 }
                    Label {
                        id: targetText; objectName: "navigationSummary"
                        readonly property string summary: (window.backend.features.navigation.name || "")+" · "+(window.backend.features.navigation.floor || "")+" · "+(window.backend.features.navigation.distance || "")
                        text: summary; color: "#ded3b0"; Layout.fillWidth: true; elide: Text.ElideRight
                        HoverHandler { id: targetHover }
                        ToolTip.visible: targetHover.hovered; ToolTip.text: summary
                    }
                    UiIconButton { objectName: "focusNavigationTarget"; symbol: "target"; hint: "定位导航目标"; font.pixelSize: 22; implicitWidth: 34; focusPolicy: Qt.NoFocus; Accessible.name: "定位目标"; onClicked: window.backend.features.focusTarget() }
                    UiIconButton { objectName: "cancelNavigationTarget"; symbol: "close"; hint: "取消导航"; font.pixelSize: 20; implicitWidth: 30; focusPolicy: Qt.NoFocus; Accessible.name: "取消导航"; onClicked: window.backend.features.clearTarget() }
                }
            }

            Rectangle {
                id: mapTools
                anchors.top: parent.top; anchors.right: parent.right; anchors.margins: 10
                width: viewTools.implicitWidth+12; height: viewTools.implicitHeight+12; radius: 9; color: "#ed20312c"
                RowLayout {
                    id: viewTools; anchors.centerIn: parent; spacing: 4
                    UiButton { visible: window.backend.team.tool!=='pan'; text: window.backend.team.tool==='route' ? "路线中 · 退出" : "绘图中 · 退出"; onClicked: window.backend.team.setTool('pan') }
                    UiIconButton { objectName: "followPlayer"; symbol: "follow"; hint: mainMap.followEnabled ? "已开启跟随自身 · 点击暂停" : "开启跟随自身"; checkable: true; checked: mainMap.followEnabled; onClicked: { mainMap.followEnabled=!mainMap.followEnabled; if (mainMap.followEnabled) mainMap.centerPlayer() } }
                    UiIconButton { objectName: "centerPlayer"; symbol: "person"; hint: "回到自身位置"; enabled: !!window.backend.positionData.valid; onClicked: mainMap.centerPlayer() }
                    UiIconButton { objectName: "fitMap"; symbol: "fit"; hint: "显示全图"; onClicked: { mainMap.followEnabled=false;mainMap.allMap() } }
                }
            }
        }
    }
    }
    Shape {
        id: mainMapClipMask; objectName: "mainMapClipMask"
        width: mainMap.width; height: mainMap.height; visible: false; layer.enabled: true
        preferredRendererType: Shape.CurveRenderer
        ShapePath { fillColor: "white"; strokeColor: "transparent"; strokeWidth: 0
            PathRectangle { width: mainMapClipMask.width; height: mainMapClipMask.height; radius: 12 }
        }
    }
    footer: Rectangle {
        height: 44; color: window.materialApplied ? "transparent" : "#202927"
        RowLayout {
            anchors.fill: parent; anchors.leftMargin: 12; anchors.rightMargin: 8; spacing: 14
            Label { text: window.backend.positionStatus; Layout.fillWidth: true; elide: Text.ElideRight; color: "#c3d0c6" }
            Label { text: window.backend.logFolder ? "日志已配置" : "未配置日志"; color: window.backend.logFolder ? "#bad0b1" : "#d6bc8c" }
            UiActivityLine { objectName: "backgroundWorkStatus"; compact: true; Layout.preferredWidth: window.backend.backgroundWork.busy ? 240 : 100; busy: window.backend.backgroundWork.busy; message: busy ? "后台工作 "+window.backend.backgroundWork.count+" 项" : "无后台任务" }
            UiConnectionStatus { objectName: "collapsedTeamStatus"; team: window.backend.team; compact: true; visible: !window.data.imported && window.backend.features.viewPreferences.sidebarCollapsed; Layout.preferredWidth: 220; onClicked: { teamWindow.visible=true;teamWindow.requestActivate() } }
            UiIconButton { objectName: "openStatus"; symbol: "info"; hint: window.backend.backgroundWork.busy ? window.backend.backgroundWork.message+" · 点击查看详情" : "运行状态详情"; flat: true; onClicked: settingsWindow.openPage(5) }
        }
    }
    function showDetail(ident,gx,gy,passive,pin) {
        if ((detailPanel.pinned || gallery.visible) && !pin) return
        hideDetail.stop(); backend.selectPoint(ident)
        if (!backend.pointDetails.id) return
        if (detailAnchorX!==gx || detailAnchorY!==gy || !detailPanel.visible || detailPanel.passive!==passive) detailDirection=""
        detailAnchorX=gx;detailAnchorY=gy
        detailPanel.passive=passive; detailPanel.pinned=pin
        placeDetail()
        detailPanel.visible=true; detailPanel.raise(); Qt.callLater(window.repositionDetail)
    }
    function repositionDetail() {
        if (detailPanel.visible) placeDetail()
    }
    function placeDetail() {
        const p=backend.panelPosition(detailAnchorX,detailAnchorY,340,detailPanel.height,detailDirection)
        detailDirection=p.direction
        detailPanel.tipSide=p.edge; detailPanel.tipOffset=p.tip
        detailPanel.width=p.width; detailPanel.x=p.x; detailPanel.y=p.y
    }
    function dismissDetail() { hideDetail.stop(); detailPanel.visible=false; detailPanel.pinned=false; backend.clearDetails() }
    function scheduleHide() { if (!detailPanel.pinned) hideDetail.restart() }
    function showGallery(ident,passive,editing) {
        hideDetail.stop(); gallery.passive=passive; gallery.editing=!!editing; backend.openGallery(ident)
        if (backend.galleryData.id) { detailPanel.visible=false; detailPanel.pinned=false; gallery.visible=true }
    }
    onActiveChanged: if (!active && !detailPanel.passive) { detailPanel.visible=false; detailPanel.pinned=false; backend.clearDetails() }
    Timer { id: hideDetail; interval: 400; onTriggered: if (!detailPanel.pinned) { detailPanel.visible=false; window.backend.clearDetails() } }
    PointDetail {
        id: detailPanel; backend: window.backend
        transientParent: passive ? hud : window
        onHeightChanged: Qt.callLater(window.repositionDetail)
        onPointerInside: function(inside) { if (inside) hideDetail.stop(); else window.scheduleHide() }
        onGalleryRequested: function(ident) { window.showGallery(ident,passive) }
        onEditGalleryRequested: function(ident) { window.showGallery(ident,true,true) }
        onFileRequested: function(ident) { window.pickPointPhoto(ident,"") }
        onShareRequested: function(ident) { photoShare.openFor(ident) }
    }
    function pickPointPhoto(ident,photo) {
        backend.packagePhotos.prepareFile(ident,photo)
        pointPhotoFile.open()
    }
    ImageGallery {
        id: gallery; backend: window.backend
        onFileRequested: (ident,photo) => window.pickPointPhoto(ident,photo)
    }
    PhotoEditor {
        id: pointPhotoEditor
        features: window.backend.features
        photoTools: window.backend.packagePhotos
        saving: photoTools.state.busy
        errorMessage: photoTools.state.message.startsWith("操作失败") ? photoTools.state.message : ""
        gameScreenshot: photoTools.state.screenshot
        onEditsChanged: operations => photoTools.remember(operations)
        onSaveRequested: operations => photoTools.commit(operations)
        onSaveAndContinueRequested: operations => photoTools.saveAndContinue(operations)
        onRetakeRequested: photoTools.retake()
        onDiscardRequested: photoTools.discard()
    }
    UiPhotoTextInput {
        id: pointMediaText
        objectName: "pointMediaText"
        transientParent: null
        onAccepted: value => window.backend.packagePhotos.saveText(value)
    }
    Connections {
        target: window.backend.packagePhotos
        function onEditorRequested(source,label,marks) { pointPhotoEditor.begin(source,label,marks) }
        function onEditorFinished() { pointPhotoEditor.finish() }
        function onEditorParked() { pointPhotoEditor.park() }
        function onTextRequested(title,value) { pointMediaText.begin(title,value,4000,true) }
    }
    FileDialog {
        id: pointPhotoFile; title: "选择实景图"; fileMode: FileDialog.OpenFile
        nameFilters: ["图片 (*.png *.jpg *.jpeg *.webp)"]
        onAccepted: window.backend.packagePhotos.selectFile(selectedFile.toString())
    }
    Dialog {
        id: photoShare; objectName: "pointMediaShare"; title: "实景图与备注分享"; anchors.centerIn: parent
        property string pointId: ""
        function openFor(ident) { pointId=ident; open() }
        modal: true; width: Math.min(500,window.width-40); standardButtons: Dialog.Close
        background: Rectangle { radius: 12; color: "#202e2a"; border.color: "#52665a" }
        contentItem: ColumnLayout {
            Label { text: "本功能仅供参考。为避免您的对局信息泄露，请在截图时勾选裁掉底部信息，并自行审核。"; Layout.fillWidth: true; wrapMode: Text.Wrap }
            RowLayout {
                UiButton { text: photoShare.pointId ? "导出此点位" : "导出全部点位"; symbol: "export"; enabled: !window.backend.packagePhotos.state.busy; onClicked: pointMediaExport.open() }
                UiButton { text: "导入分享包"; symbol: "import"; visible: !photoShare.pointId; enabled: !window.backend.packagePhotos.state.busy; onClicked: pointMediaImport.open() }
            }
            UiActivityLine { Layout.fillWidth: true; visible: message.length>0; message: window.backend.packagePhotos.state.message; busy: window.backend.packagePhotos.state.busy }
        }
    }
    FileDialog {
        id: pointMediaExport; title: "导出实景图与备注"; fileMode: FileDialog.SaveFile
        nameFilters: ["分享包 (*.zip)"]; defaultSuffix: "zip"
        onAccepted: window.backend.packagePhotos.share(selectedFile.toString(),photoShare.pointId,false)
    }
    FileDialog {
        id: pointMediaImport; title: "导入实景图与备注"; fileMode: FileDialog.OpenFile
        nameFilters: ["分享包 (*.zip)"]
        onAccepted: window.backend.packagePhotos.share(selectedFile.toString(),"",true)
    }
    Dialog {
        background: Rectangle { radius: 12; color: "#202e2a"; border.color: "#52665a" }
 id: planFiles; objectName: "planFiles"; anchors.centerIn: parent; modal: true; title: "个人标记与规划文件"; width: Math.min(540,window.width-40); standardButtons: Dialog.Close
        contentItem: ColumnLayout {
            RowLayout { UiButton { text: "导出"; symbol: "export"; hint: "导出全部个人标记与规划"; onClicked: planExport.open() } UiButton { text: "导入"; symbol: "import"; hint: "选择标记与规划文件并预览"; enabled: !window.backend.features.state.importBusy; onClicked: planImport.open() } }
            Label { text: window.backend.features.state.importSummary; wrapMode: Text.Wrap; Layout.fillWidth: true }
            UiButton { text: "确认合并导入"; enabled: window.backend.features.state.importReady; onClicked: window.backend.features.applyImport() }
            UiActivityLine { message: window.backend.features.state.message; busy: window.backend.features.state.importBusy; visible: message.length>0; Layout.fillWidth: true }
        }
    }
    FileDialog { id: planExport; title: "导出标记和规划"; fileMode: FileDialog.SaveFile; nameFilters: ["JSON 文件 (*.json)"]; defaultSuffix: "json"; onAccepted: window.backend.features.exportPlans(selectedFile.toString()) }
    FileDialog { id: planImport; title: "选择标记和规划"; fileMode: FileDialog.OpenFile; nameFilters: ["JSON 文件 (*.json)"]; onAccepted: window.backend.features.previewImportAsync(selectedFile.toString()) }
    Popup {
        id: brushColorPopup; objectName: "brushColorPopup"; anchors.centerIn: parent; width: 310; padding: 16; modal: true
        onOpened: brushHex.text=window.backend.features.brushPreferences.color.toUpperCase()
        background: Rectangle { color: "#202e2a"; radius: 12; border.color: "#52665a" }
        contentItem: ColumnLayout {
            spacing: 10
            Label { text: "自定义画笔颜色"; color: "#e1d1a6"; font.bold: true }
            RowLayout {
                Rectangle { width: 30; height: 30; radius: 15; color: /^#[0-9a-fA-F]{6}$/.test(brushHex.text) ? brushHex.text : "#293732"; border.color: "#a3b7a8" }
                UiTextField { id: brushHex; objectName: "brushHexInput"; Layout.fillWidth: true; maximumLength: 7; placeholderText: "#RRGGBB" }
            }
            Label { text: "输入六位颜色值，如 #FFCF66，或打开调色板选择。"; wrapMode: Text.Wrap; Layout.fillWidth: true; color: "#aec1b1" }
            RowLayout {
                UiButton { text: "调色板"; symbol: "palette"; onClicked: { brushColorPopup.close();brushNativeColor.selectedColor=window.backend.features.brushPreferences.color;brushNativeColor.open() } }
                UiButton { text: "应用颜色"; symbol: "check"; enabled: /^#[0-9a-fA-F]{6}$/.test(brushHex.text); onClicked: { window.backend.features.setBrushColor(brushHex.text);brushColorPopup.close() } }
            }
        }
        enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: window.backend.motion.enabled ? 120 : 0 } }
        exit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: window.backend.motion.enabled ? 80 : 0 } }
    }
    ColorDialog { id: brushNativeColor; title: "选择画笔颜色"; onAccepted: window.backend.features.setBrushColor(selectedColor.toString()) }
    SettingsWindow { id: settingsWindow; backend: window.backend; onScreenshotDirectoryRequested: shotsDialog.open(); onLogDirectoryRequested: logsDialog.open(); onGameDirectoryRequested: gameDialog.open(); onMapPackageRequested: mapPackageDialog.open(); onTaskLibraryRequested: taskLibraryDialog.open(); onPointMediaRequested: { settingsWindow.hide(); photoShare.openFor("") } }
    FileDialog { id: mapPackageDialog; objectName: "mapPackageDialog"; title: "选择地图包"; fileMode: FileDialog.OpenFile; nameFilters: ["地图 ZIP (*.zip)"]; onAccepted: window.backend.importMapPackage(selectedFile.toString()) }
    FileDialog { id: taskLibraryDialog; title: "选择任务资料包"; fileMode: FileDialog.OpenFile; nameFilters: ["任务资料 ZIP (*.zip)"]; onAccepted: window.backend.importTaskLibrary(selectedFile.toString()) }
    Shortcut { sequence: "Escape"; onActivated: window.backend.team.setTool('pan') }
    TeamRoom { id: teamWindow; backend: window.backend }
    TaskBook { id: taskWindow; backend: window.backend; onDirectoryRequested: logsDialog.open() }
    Connections {
        target: window.backend
        function onPointFocusRequested(mx,my) {
            Qt.callLater(function() { mainMap.followEnabled=false; mainMap.zoom=Math.max(4,mainMap.zoom); mainMap.panX=(window.data.width/2-mx)*mainMap.viewScale; mainMap.panY=(window.data.height/2-my)*mainMap.viewScale })
        }
        function onPackagePointLocated(ident,mx,my) {
            focusPackagePoint(ident,mx,my,detailPanel.passive)
        }
        function onTaskObjectiveOpened() {
            window.taskLocationInHud = detailPanel.passive && hud.visible
            taskWindow.openObjective()
        }
        function onTaskPointLocated(ident,mx,my) {
            if (window.taskLocationInHud && hud.visible) {
                focusPackagePoint(ident,mx,my,true)
                return
            }
            if (window.desktopTray && !window.visible) window.desktopTray.restore()
            else { window.show(); window.raise(); window.requestActivate() }
            focusPackagePoint(ident,mx,my,false)
        }
        function focusPackagePoint(ident,mx,my,passive) {
            Qt.callLater(function() {
                const view=passive ? hudMap : mainMap
                view.followEnabled=false
                view.zoom=Math.max(2,view.zoom)
                view.panX=(window.data.width/2-mx)*view.viewScale
                view.panY=(window.data.height/2-my)*view.viewScale
                const anchor=view.mapToGlobal(view.width/2,view.height/2)
                window.showDetail(ident,anchor.x,anchor.y,passive,true)
            })
        }
        function onPackageChanged() { if (!window.hasMap) hud.hide() }
    }
    property var markerDraft: ({})
    Connections {
        target: window.backend.features
        function onEditRequested(value) { window.markerDraft=value;markerName.text=value.name;markerNote.text=value.note;markerEditor.open();window.requestActivate() }
        function onHudRequested(size,alpha) { const p=window.backend.features.constrainHud(hud.x+(hud.width-size)/2,hud.y+(hud.height-size)/2,size);hud.setGeometry(p.x,p.y,size,size);hud.opacity=alpha }
    }
    Dialog {
        background: Rectangle { radius: 12; color: "#202e2a"; border.color: "#52665a" }

        id: markerEditor; objectName: "markerEditor"; anchors.centerIn: parent; modal: true; title: "个人标记"; standardButtons: Dialog.Save | Dialog.Cancel
        width: Math.min(420,window.width-40); padding: 16
        contentItem: ColumnLayout {
            spacing: 8
            Label { text: "名称"; color: "#dce4d9" }
            UiTextField { id: markerName; objectName: "markerName"; placeholderText: "输入标记名称"; maximumLength: 120; Layout.fillWidth: true; color: "#e5e9dd"; placeholderTextColor: "#8fa49a"; background: Rectangle { color: "#14201f"; border.color: markerName.activeFocus ? "#b3a477" : "#52665a"; radius: 3 } }
            Label { text: "备注（可选）"; color: "#dce4d9" }
            UiScrollView {
                Layout.fillWidth: true; Layout.preferredHeight: 100
                UiTextArea { id: markerNote; objectName: "markerNote"; placeholderText: "输入备注"; wrapMode: TextEdit.Wrap; color: "#e5e9dd"; placeholderTextColor: "#8fa49a"; background: Rectangle { color: "#14201f"; border.color: markerNote.activeFocus ? "#b3a477" : "#52665a"; radius: 3 } }
            }
            UiButton { text: "删除这个标记"; visible: !!window.markerDraft.id; onClicked: { window.backend.features.deleteMarker(window.markerDraft.id);markerEditor.close() } }
            Label { text: window.backend.features.state.message; wrapMode: Text.Wrap; Layout.fillWidth: true }
        }
        onOpened: markerName.forceActiveFocus()
        onAccepted: window.backend.features.saveMarker(window.markerDraft,markerName.text,markerNote.text)
    }
    onClosing: function(event) {
        if (desktopTray && desktopTray.park()) event.accepted=false
        else Qt.quit()
    }
    FolderDialog { id: gameDialog; title: "选择游戏安装目录"; onAccepted: window.backend.firstUse.chooseGame(selectedFolder.toString()) }
    FolderDialog { id: shotsDialog; title: "选择游戏截图目录"; onAccepted: window.backend.setScreenshotFolder(selectedFolder.toString()) }
    FolderDialog { id: logsDialog; title: "选择游戏 Logs 或安装目录（只读）"; onAccepted: window.backend.setLogFolder(selectedFolder.toString()) }
    Window {
        id: hud; objectName: "prototypeHud"
        property bool geometryReady: false
        onVisibleChanged: if (visible && window.backend.firstUse.state.hudHint && !window.backend.headless) { hud.modeNotice="左拖移动窗口 · 右拖平移地图\n拖边框调整大小 · 滚轮缩放\n截图后恢复自身居中";modeNoticeTimer.interval=9000;modeNoticeTimer.restart();window.backend.firstUse.dismissHudHelp() }
        property string modeNotice: ""
        function showModeNotice() { modeNotice=window.backend.clickThrough ? "鼠标穿透中 · "+window.backend.features.viewPreferences.keys[1]+" 恢复交互" : window.backend.team.tool==='pan' ? "浏览模式 · 左拖窗口 / 右拖地图" : window.backend.team.tool==='route' ? "路线模式 · 左键添加节点 / Esc退出" : "画笔模式 · 左键绘制 / Esc退出";modeNoticeTimer.restart() }
        Timer { id: modeNoticeTimer; interval: 3500; onTriggered: hud.modeNotice="" }
        Connections { target: window.backend; function onOptionsChanged() { hud.showModeNotice() } }
        Connections { target: window.backend.team; function onChanged() { const mode=window.backend.team.tool;if (mode!==hud.lastTool) { hud.lastTool=mode;hud.showModeNotice() } } }
        property string lastTool: "pan"
        property real moveStartX: 0
        property real moveStartY: 0
        width: 330; height: 330; minimumWidth: 220; minimumHeight: 220; maximumWidth: 640; maximumHeight: 640; opacity: window.backend.features.hudState.opacity; visible: false
        onXChanged: if (geometryReady) geometrySave.restart()
        onYChanged: if (geometryReady) geometrySave.restart()
        onHeightChanged: if (geometryReady && height!==width) height=width
        onWidthChanged: if (geometryReady) { height=width;geometrySave.restart() }
        Timer { id: geometrySave; interval: 700; onTriggered: if (!resizeRing.pressed) window.backend.features.saveHud(hud.x,hud.y,hud.width,hud.opacity) }
        Component.onCompleted: { const state=window.backend.features.hudState;const p=window.backend.features.constrainHud(state.x>=0 ? state.x : window.x+window.width-state.size-10,state.x>=0 ? state.y : window.y+100,state.size);hud.setGeometry(p.x,p.y,state.size,state.size);Qt.callLater(function() { hud.geometryReady=true }) }
        x: 0; y: 0
        transientParent: null
        color: "transparent"
        flags: Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus
        Item {
            anchors.fill: parent
            Rectangle { id: circleMask; anchors.fill: parent; anchors.margins: 16; radius: width / 2; color: "white"; visible: false; layer.enabled: true }
            MapViewport {
                id: hudMap; objectName: "hudMap"
                anchors.fill: parent; anchors.margins: 16
                scene: window.data; team: window.data.imported ? null : window.backend.team; features: window.data.imported ? null : window.backend.features; brushColor: sidebar.brushColor; brushWidth: sidebar.brushWidth; points: window.backend.pointsData; selectedId: window.backend.selectedPointId; showNames: sidebar.showNames; livePosition: window.backend.positionData; compact: true
                markerSize: sidebar.iconSize; playerSize: sidebar.playerSize; playerOpacity: sidebar.playerAlpha
                onWindowMoveStarted: { hud.moveStartX=hud.x;hud.moveStartY=hud.y }
                onWindowMoveRequested: function(dx,dy) { const p=window.backend.features.constrainHud(hud.moveStartX+dx,hud.moveStartY+dy,hud.width);hud.x=p.x;hud.y=p.y }
                layer.enabled: true
                layer.effect: MultiEffect { maskEnabled: true; maskSource: circleMask }
                onPointSelected: function(name) { window.selectionText = name }
                onInteractionStarted: window.dismissDetail()
                onPointHovered: function(ident,gx,gy) { window.showDetail(ident,gx,gy,true,false) }
                onPointLeft: window.scheduleHide()
                onPointPressed: function(ident,gx,gy) { window.showDetail(ident,gx,gy,true,true) }
                onPointGallery: function(ident) { window.showGallery(ident,true) }
            }
            Rectangle { anchors.horizontalCenter: parent.horizontalCenter; anchors.bottom: parent.bottom; anchors.bottomMargin: 35; width: Math.min(parent.width-44,modeLabel.implicitWidth+16); height: modeLabel.implicitHeight+12; radius: 4; color: "#ee182623"; border.color: "#8e825a"; visible: hud.modeNotice.length>0; z: 20
                Label { id: modeLabel; anchors.fill: parent; anchors.margins: 6; text: hud.modeNotice; color: "#eee1b9"; wrapMode: Text.Wrap; horizontalAlignment: Text.AlignHCenter }
            }
            TacticalBezel {
                objectName: "hudBezel"
                anchors.fill: parent
                title: window.backend.gameMode+" · "+window.data.title+" · "+window.data.floorName
                located: !!window.backend.positionData.valid && !window.backend.positionData.demo
                status: window.backend.clickThrough ? "穿透中 · "+window.backend.features.viewPreferences.keys[1]+"恢复" : window.backend.team.tool==='paint' ? "画笔 · 右键浏览" : window.backend.team.tool==='route' ? "路线 · 右键浏览" : "离线浏览"
            }
            MouseArea {
                id: resizeRing; objectName: "hudResizeRing"
                anchors.fill: parent
                acceptedButtons: Qt.LeftButton
                hoverEnabled: true
                cursorShape: Math.abs(mouseX-width/2)>Math.abs(mouseY-height/2)*1.8 ? Qt.SizeHorCursor : Math.abs(mouseY-height/2)>Math.abs(mouseX-width/2)*1.8 ? Qt.SizeVerCursor : (mouseX-width/2)*(mouseY-height/2)>=0 ? Qt.SizeFDiagCursor : Qt.SizeBDiagCursor
                property real initialSize: 0
                property real centreX: 0
                property real centreY: 0
                property real initialRadius: 0
                function resizeFromCursor() {
                    const p=window.backend.features.cursorPosition()
                    const size=Math.max(220,Math.min(640,Math.round(initialSize+2*(Math.hypot(p.x-centreX,p.y-centreY)-initialRadius))))
                    const origin=window.backend.features.constrainHud(centreX-size/2,centreY-size/2,size)
                    if (hud.width!==size || hud.x!==Math.round(origin.x) || hud.y!==Math.round(origin.y)) hud.setGeometry(Math.round(origin.x),Math.round(origin.y),size,size)
                }
                Timer { interval: 16; repeat: true; running: resizeRing.pressed; onTriggered: resizeRing.resizeFromCursor() }
                containmentMask: QtObject {
                    function contains(point: point): bool {
                        const d = Math.hypot(point.x - hud.width / 2, point.y - hud.height / 2)
                        return d > hud.width / 2 - 17 && d < hud.width / 2
                    }
                }
                onPressed: function(mouse) {
                    initialSize=hud.width;centreX=hud.x+hud.width/2;centreY=hud.y+hud.height/2
                    const p=mapToGlobal(mouse.x,mouse.y);initialRadius=Math.hypot(p.x-centreX,p.y-centreY)
                }
                onReleased: { resizeFromCursor();geometrySave.restart() }
                onCanceled: geometrySave.restart()
            }
            Rectangle {
                x: parent.width * 0.82; y: parent.height * 0.12; width: 23; height: 23; radius: 3; rotation: 45
                color: "#20291f"; border.color: "#9d9164"; antialiasing: true
                Text { anchors.centerIn: parent; text: "×"; rotation: -45; color: "#d9cca1" }
                MouseArea { anchors.fill: parent; onClicked: hud.visible = false }
            }
        }
    }
}
