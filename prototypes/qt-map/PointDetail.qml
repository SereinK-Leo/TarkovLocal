pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: panel
    palette.window: "#202b29"
    palette.windowText: "#dce4d9"
    palette.button: "#34443b"
    palette.buttonText: "#e2dac5"
    palette.text: "#dce4d9"
    palette.base: "#182321"
    palette.highlight: "#61745b"
    objectName: "pointDetailWindow"
    required property var backend
    property var detail: backend.pointDetails
    property bool passive: false
    property bool pinned: false
    property real maxHeight: 480
    signal pointerInside(bool inside)
    signal galleryRequested(string ident)
    signal fileRequested(string ident)
    signal shareRequested(string ident)
    signal editGalleryRequested(string ident)
    property bool editingPhotos: false
    property string editingPoint: ""
    property string tipSide: ""
    property real tipOffset: 0
    readonly property int tipSize: 10
    width: 340
    height: Math.max(100,Math.min(maxHeight,content.implicitHeight+detailHeader.height+24+tipSize))
    visible: false
    color: "transparent"
    flags: Qt.Tool | Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus | (passive ? Qt.WindowStaysOnTopHint : 0)
    onDetailChanged: {
        if (!detail.id) { visible=false; pinned=false }
        if (editingPoint !== (detail.id || "")) {
            editingPoint=detail.id || ""
            editingPhotos=false
        }
    }
    onVisibleChanged: if (visible && pinned && !backend.headless && backend.motion.enabled) reveal.start()
    NumberAnimation { id: reveal; target: detailCard; property: "opacity"; from: .35; to: 1; duration: 120 }
    Rectangle {
        id: detailCard
        anchors.fill: parent
        anchors.leftMargin: panel.tipSide==="left" ? panel.tipSize : 0
        anchors.rightMargin: panel.tipSide==="right" ? panel.tipSize : 0
        anchors.topMargin: panel.tipSide==="top" ? panel.tipSize : 0
        anchors.bottomMargin: panel.tipSide==="bottom" ? panel.tipSize : 0
        radius: 10; color: "#202b29"; border.color: "#526057"; border.width: 1
        RowLayout {
            id: detailHeader; objectName: "detailHeader"
            anchors.top: parent.top; anchors.left: parent.left; anchors.right: parent.right
            anchors.topMargin: 8; anchors.leftMargin: 10; anchors.rightMargin: 8
            height: 32; spacing: 6
            Label {
                text: panel.detail.name || ""; textFormat: Text.PlainText; font.bold: true; font.pixelSize: 14; color: "#e2d1a6"
                elide: Text.ElideRight; Layout.fillWidth: true
                HoverHandler { id: titleHover }
                ToolTip.visible: titleHover.hovered; ToolTip.text: panel.detail.name || ""
            }
            Label { objectName: "detailPinnedState"; text: panel.pinned ? "已固定" : "预览"; font.pixelSize: 11; color: "#aabd9f" }
            ToolButton {
                objectName: "closePointDetail"; text: "×"; font.pixelSize: 20
                Layout.preferredWidth: 32; Layout.preferredHeight: 32; focusPolicy: Qt.NoFocus
                Accessible.name: "关闭详情"; ToolTip.visible: hovered && !pressed; ToolTip.timeout: 2500; ToolTip.text: "关闭详情"
                onClicked: { panel.backend.clearDetails(); panel.visible=false; panel.pinned=false }
            }
        }
        UiScrollView {
            id: scroller
            objectName: "detailScroll"
            anchors.top: detailHeader.bottom; anchors.bottom: parent.bottom; anchors.left: parent.left; anchors.right: parent.right
            anchors.topMargin: 4; anchors.bottomMargin: 8; anchors.leftMargin: 10; anchors.rightMargin: 10
             contentWidth: availableWidth
            ColumnLayout {
                id: content
                width: scroller.availableWidth; spacing: 5
                Label { text: (panel.detail.kind || "")+" · "+(panel.detail.floor || "")+" · "+(panel.detail.relation || "")+(panel.detail.height ? " · "+panel.detail.height : ""); color: "#bbd0bb"; wrapMode: Text.Wrap; Layout.fillWidth: true }
                Label { text: (panel.detail.photoEditable && panel.detail.note ? "备注 · " : "")+(panel.detail.note || ""); visible: text.length>0; color: "#d8ded5"; wrapMode: Text.Wrap; Layout.fillWidth: true; textFormat: Text.PlainText }
                Repeater {
                    model: panel.detail.taskObjectiveRows || []
                    RowLayout {
                        required property var modelData
                        Layout.fillWidth: true
                        Label { objectName: "mapTaskObjective"; text: parent.modelData.label; textFormat: Text.PlainText; color: "#c9d8bb"; wrapMode: Text.Wrap; Layout.fillWidth: true }
                        UiButton { objectName: "openPointTaskObjective"; text: "任务书"; symbol: "task"; focusPolicy: Qt.NoFocus
                            visible: parent.modelData.canOpen; onClicked: panel.backend.openTaskObjective(parent.modelData.taskId,parent.modelData.objectiveId) }
                    }
                }
                Repeater {
                    model: panel.detail.probabilities || []
                    Label { required property string modelData; text: modelData; textFormat: Text.PlainText; color: "#c9d8bb"; wrapMode: Text.Wrap; Layout.fillWidth: true }
                }
                Flow {
                    visible: (panel.detail.items || []).length>0; Layout.fillWidth: true; spacing: 6
                    Repeater {
                        model: panel.detail.items || []
                        UiButton {
                            required property var modelData
                            text: modelData.name; icon.source: modelData.icon; icon.color: "transparent"
                            checkable: !!panel.backend.packageFilters.state.selected
                            checked: panel.backend.packageFilters.state.items.some(row=>row.id===modelData.id)
                            focusPolicy: Qt.NoFocus
                            onClicked: panel.backend.packageFilters.toggleItem(modelData.id)
                        }
                    }
                }
                Flow {
                    visible: (panel.detail.links || []).length>0; Layout.fillWidth: true; spacing: 5
                    Repeater {
                        model: panel.detail.links || []
                        UiButton {
                            required property var modelData
                            text: modelData.label; symbol: "target"; focusPolicy: Qt.NoFocus
                            enabled: modelData.available
                            onClicked: panel.backend.locatePackagePoint(modelData.id)
                        }
                    }
                }
                Flow {
                    visible: !!panel.detail.photoEditable; Layout.fillWidth: true; spacing: 5
                    UiButton { objectName: "editPointPhotos"; text: "编辑实景图"; symbol: "image"; focusPolicy: Qt.NoFocus; checked: panel.editingPhotos; onClicked: panel.editingPhotos=!panel.editingPhotos }
                    UiButton { text: panel.detail.note ? "编辑备注" : "添加备注"; symbol: "pen"; focusPolicy: Qt.NoFocus; onClicked: panel.backend.packagePhotos.editText(panel.detail.id,"",panel.detail.note || "") }
                    UiIconButton { symbol: "export"; hint: "分享此点位的实景图与备注"; focusPolicy: Qt.NoFocus; onClicked: panel.shareRequested(panel.detail.id) }
                }
                Flow {
                    visible: !!panel.detail.photoEditable && panel.editingPhotos; Layout.fillWidth: true; spacing: 5
                    UiButton { text: "本机选图"; symbol: "folder"; focusPolicy: Qt.NoFocus; onClicked: panel.fileRequested(panel.detail.id) }
                    UiButton {
                        text: panel.backend.packagePhotos.state.waiting ? "取消等待" : "游戏截图"; symbol: "image"; focusPolicy: Qt.NoFocus
                        onClicked: panel.backend.packagePhotos.state.waiting ? panel.backend.packagePhotos.cancelCapture() : panel.backend.packagePhotos.arm(panel.detail.id)
                    }
                    UiButton { text: "编辑图片"; symbol: "pen"; enabled: (panel.detail.images || []).length>0; focusPolicy: Qt.NoFocus; onClicked: panel.editGalleryRequested(panel.detail.id) }
                    Repeater {
                        model: panel.detail.photoDrafts || []
                        UiButton {
                            required property var modelData
                            required property int index
                            text: "草稿 "+(index+1); symbol: "pen"; focusPolicy: Qt.NoFocus
                            onClicked: panel.backend.packagePhotos.resume(panel.detail.id,modelData.revision)
                        }
                    }
                }
                UiActivityLine {
                    visible: !!panel.detail.photoEditable && panel.editingPhotos && message.length>0
                    Layout.fillWidth: true; busy: panel.backend.packagePhotos.state.busy; message: panel.backend.packagePhotos.state.message || ""
                }
                Repeater {
                    model: panel.detail.images || []
                    delegate: ColumnLayout {
                        id: picture
                        required property var modelData
                        required property int index
                        Layout.fillWidth: true; spacing: 3
                        Rectangle {
                            Layout.fillWidth: true; height: 160; color: "#111c1d"; radius: 4
                            Image { objectName: "detailImage"; anchors.fill: parent; source: picture.modelData.source; sourceSize: Qt.size(900,600); fillMode: Image.PreserveAspectFit; asynchronous: true; smooth: true }
                            MouseArea { anchors.fill: parent; onDoubleClicked: panel.galleryRequested(panel.detail.id) }
                        }
                        Label { text: "实战截图 "+(picture.index+1)+" / "+(panel.detail.images || []).length+(picture.modelData.error ? " · "+picture.modelData.status : ""); color: "#aebba7"; wrapMode: Text.Wrap; Layout.fillWidth: true }
                        Label { visible: !!picture.modelData.caption; text: picture.modelData.caption || ""; textFormat: Text.PlainText; color: "#bbd0bb"; wrapMode: Text.Wrap; Layout.fillWidth: true }
                    }
                }
                Flow {
                    Layout.fillWidth: true; spacing: 5
                    UiButton {
                        objectName: "detailNavigation"
                        visible: !panel.backend.packageState.active
                        readonly property bool navigating: !!panel.detail.id && panel.backend.features.navigation.id===panel.detail.id
                        implicitHeight: 30
                        text: navigating ? "取消导航" : "导航"; symbol: "target"; checkable: true; checked: navigating; hint: navigating ? "正在导航到此点 · 点击取消" : "导航到此点"; focusPolicy: Qt.NoFocus
                        onClicked: { if (navigating) panel.backend.features.clearTarget();else panel.backend.features.setTarget(panel.detail.id) }
                    }
                    UiButton { implicitHeight: 30; text: "编辑"; symbol: "pen"; visible: panel.detail.kind==='自定义'; focusPolicy: Qt.NoFocus; onClicked: panel.backend.features.editMarker(panel.detail.id) }
                    UiButton { implicitHeight: 30; text: "查看大图"; symbol: "image"; visible: !panel.detail.photoEditable && (panel.detail.images || []).length>0; focusPolicy: Qt.NoFocus; onClicked: panel.galleryRequested(panel.detail.id) }
                }
            }
        }
    }
    HoverHandler { onHoveredChanged: panel.pointerInside(hovered) }
    Canvas {
        id: pointerTip
        objectName: "detailPointer"
        anchors.fill: parent
        opacity: detailCard.opacity
        visible: panel.tipSide !== ""
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        Connections {
            target: panel
            function onTipSideChanged() { pointerTip.requestPaint() }
            function onTipOffsetChanged() { pointerTip.requestPaint() }
        }
        onPaint: {
            const ctx=getContext("2d")
            ctx.reset()
            const at=panel.tipOffset, edge=panel.tipSize+1
            const points=panel.tipSide==="left" ? [[edge,at-7],[1,at],[edge,at+7]]
                : panel.tipSide==="right" ? [[width-edge,at-7],[width-1,at],[width-edge,at+7]]
                : panel.tipSide==="top" ? [[at-7,edge],[at,1],[at+7,edge]]
                : [[at-7,height-edge],[at,height-1],[at+7,height-edge]]
            ctx.beginPath()
            ctx.moveTo(points[0][0],points[0][1])
            ctx.lineTo(points[1][0],points[1][1])
            ctx.lineTo(points[2][0],points[2][1])
            ctx.fillStyle=detailCard.color
            ctx.fill()
            ctx.strokeStyle=detailCard.border.color
            ctx.stroke()
        }
    }
}
