pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: gallery
    palette.window: "#202b29"
    palette.windowText: "#dce4d9"
    palette.button: "#34443b"
    palette.buttonText: "#e2dac5"
    palette.text: "#dce4d9"
    palette.base: "#182321"
    palette.highlight: "#61745b"
    objectName: "imageGalleryWindow"
    required property var backend
    property var pointData: backend.galleryData
    property bool passive: false
    property bool editing: false
    signal fileRequested(string ident,string photo)
    property int imageIndex: 0
    property string pointId: ""
    property var currentImage: (pointData.images || [])[imageIndex] || ({source:"",status:""})
    property real zoom: 1
    property real panX: 0
    property real panY: 0
    property real dragX: 0
    property real dragY: 0
    width: 1000; height: 740
    minimumWidth: 640; minimumHeight: 440
    visible: false; transientParent: null
    title: "位置截图 · "+(pointData.name || "")
    color: "#152122"
    flags: Qt.Window | (passive ? Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus : 0)
    onPointDataChanged: {
        if (!pointData.id) { visible=false; return }
        if (pointId!==pointData.id) { pointId=pointData.id; imageIndex=0; fit() }
        imageIndex=Math.max(0,Math.min(imageIndex,(pointData.images || []).length-1))
    }
    function fit() { zoom=1; panX=0; panY=0 }
    function step(delta) { imageIndex=Math.max(0,Math.min((pointData.images || []).length-1,imageIndex+delta)); fit() }
    function zoomAt(x,y,factor) {
        const next=Math.max(0.1,Math.min(12,zoom*factor)); const r=next/zoom
        panX=(panX-(x-viewport.width/2))*r+x-viewport.width/2
        panY=(panY-(y-viewport.height/2))*r+y-viewport.height/2
        zoom=next
    }
    Shortcut { sequence: "Left"; enabled: gallery.visible && !gallery.passive; onActivated: gallery.step(-1) }
    Shortcut { sequence: "Right"; enabled: gallery.visible && !gallery.passive; onActivated: gallery.step(1) }
    ColumnLayout {
        anchors.fill: parent; spacing: 0
        Rectangle {
            Layout.fillWidth: true; visible: gallery.passive; height: visible ? 42 : 0; color: "#283530"
            Label { anchors.left: parent.left; anchors.leftMargin: 12; anchors.verticalCenter: parent.verticalCenter; text: gallery.title; color: "#dfcfaa" }
            MouseArea { anchors.fill: parent; anchors.rightMargin: 44; onPressed: gallery.startSystemMove() }
            ToolButton { anchors.right: parent.right; text: "×"; focusPolicy: Qt.NoFocus; onClicked: gallery.backend.closeGallery() }
        }
        Flow {
            Layout.fillWidth: true; Layout.margins: 8; spacing: 6
            UiIconButton { objectName: "galleryPrevious"; symbol: "previous"; hint: "上一张实战截图"; enabled: gallery.imageIndex>0; focusPolicy: Qt.NoFocus; onClicked: gallery.step(-1) }
            UiIconButton { objectName: "galleryNext"; symbol: "next"; hint: "下一张实战截图"; enabled: gallery.imageIndex<(gallery.pointData.images || []).length-1; focusPolicy: Qt.NoFocus; onClicked: gallery.step(1) }
            Label { height: 40; verticalAlignment: Text.AlignVCenter; text: (gallery.imageIndex+1)+" / "+(gallery.pointData.images || []).length; color: "#cfddce" }
            UiIconButton { symbol: "fit"; hint: "图片适应窗口"; focusPolicy: Qt.NoFocus; onClicked: gallery.fit() }
            UiButton { text: "1:1"; hint: "按原始像素显示"; focusPolicy: Qt.NoFocus; onClicked: { gallery.zoom=1/(Math.max(.001,fullImage.fitScale)*gallery.Screen.devicePixelRatio);gallery.panX=0;gallery.panY=0 } }
            UiButton {
                text: "编辑此图"; symbol: "pen"; visible: gallery.editing && !!gallery.currentImage.editId; focusPolicy: Qt.NoFocus
                onClicked: gallery.backend.packagePhotos.editImage(gallery.pointData.id,gallery.currentImage.editId)
            }
            UiButton {
                text: "图片备注"; symbol: "text"; visible: gallery.editing && !!gallery.currentImage.editId; focusPolicy: Qt.NoFocus
                onClicked: gallery.backend.packagePhotos.editText(gallery.pointData.id,gallery.currentImage.editId,gallery.currentImage.caption || "")
            }
            UiButton {
                id: organizeButton
                text: "整理图片"; symbol: "list"; visible: gallery.editing && (!!gallery.currentImage.personal || !!gallery.pointData.canUndoPhoto); focusPolicy: Qt.NoFocus
                onClicked: organizeMenu.popup(organizeButton,0,organizeButton.height)
                Menu {
                    id: organizeMenu
                    MenuItem { text: "换成本机图片"; enabled: !!gallery.currentImage.personal; onTriggered: gallery.fileRequested(gallery.pointData.id,gallery.currentImage.editId) }
                    MenuItem { text: "用游戏截图替换"; enabled: !!gallery.currentImage.personal; onTriggered: gallery.backend.packagePhotos.armForPhoto(gallery.pointData.id,gallery.currentImage.editId) }
                    MenuItem { text: "设为首图"; enabled: !!gallery.currentImage.canMoveEarlier; onTriggered: gallery.act("cover") }
                    MenuItem { text: "前移一位"; enabled: !!gallery.currentImage.canMoveEarlier; onTriggered: gallery.act("up") }
                    MenuItem { text: "后移一位"; enabled: !!gallery.currentImage.canMoveLater; onTriggered: gallery.act("down") }
                    MenuItem { text: "删除此图"; enabled: !!gallery.currentImage.personal; onTriggered: gallery.act("remove") }
                    MenuItem { text: "撤销上次图库修改"; enabled: !!gallery.pointData.canUndoPhoto; onTriggered: gallery.act("undo") }
                }
            }
        }
        Item {
            id: viewport
            objectName: "galleryViewport"
            Layout.fillWidth: true; Layout.fillHeight: true; clip: true
            Image {
                id: fullImage
                objectName: "galleryImage"
                source: gallery.currentImage.source
                asynchronous: true; smooth: true
                onStatusChanged: if (status===Image.Ready && !gallery.backend.headless && gallery.backend.motion.enabled) imageReveal.start()
                NumberAnimation { id: imageReveal; target: fullImage; property: "opacity"; from: .25; to: 1; duration: 140 }
                property real fitScale: Math.min(viewport.width/Math.max(1,implicitWidth),viewport.height/Math.max(1,implicitHeight),1)
                width: implicitWidth; height: implicitHeight
                scale: fitScale*gallery.zoom
                x: (viewport.width-width)/2+gallery.panX; y: (viewport.height-height)/2+gallery.panY
                transformOrigin: Item.Center
            }
            Label { anchors.centerIn: parent; visible: fullImage.status===Image.Error; text: "无法打开本地图片"; color: "#c8d6cb" }
            DragHandler {
                target: null
                onActiveChanged: if (active) { gallery.dragX=gallery.panX; gallery.dragY=gallery.panY }
                onActiveTranslationChanged: if (active) { gallery.panX=gallery.dragX+activeTranslation.x; gallery.panY=gallery.dragY+activeTranslation.y }
            }
            MouseArea {
                anchors.fill: parent; acceptedButtons: Qt.LeftButton
                onDoubleClicked: gallery.fit()
                onWheel: function(wheel) { gallery.zoomAt(wheel.x,wheel.y,wheel.angleDelta.y>0 ? 1.15 : 1/1.15); wheel.accepted=true }
            }
        }
        Label { text: gallery.currentImage.caption || ""; visible: text.length>0; Layout.fillWidth: true; padding: 10; wrapMode: Text.Wrap; maximumLineCount: 3; elide: Text.ElideRight; color: "#c8d6cb"; textFormat: Text.PlainText }
        Label { text: gallery.pointData.note || ""; visible: text.length>0; Layout.fillWidth: true; padding: 10; wrapMode: Text.Wrap; maximumLineCount: 3; elide: Text.ElideRight; color: "#c8d6cb"; textFormat: Text.PlainText }
        UiActivityLine { Layout.fillWidth: true; Layout.leftMargin: 8; visible: gallery.editing && message.length>0; busy: gallery.backend.packagePhotos.state.busy; message: gallery.backend.packagePhotos.state.message || "" }
        Label { text: "滚轮缩放 · 左键拖动 · 双击适应窗口"+(gallery.passive ? " · 不抢游戏焦点" : ""); padding: 8; color: "#98b0a1" }
    }
    function act(action) { backend.packagePhotos.photoAction(pointData.id,currentImage.editId || "",action) }
}
