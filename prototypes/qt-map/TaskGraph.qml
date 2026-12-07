pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Shapes

Item {
    id: view
    required property var book
    property var graph: book.graphData
    property bool merchantMode: false
    signal relatedRequested(string ident)
    onMerchantModeChanged: requestFit()
    onGraphChanged: if (merchantMode) requestFit()
    property real zoom: 1
    property real panX: 0
    property real panY: 0
    property real dragX: 0
    property real dragY: 0
    clip: true
    function fit() {
        if (width<=32 || height<=32) return
        const nodes=graph.nodes || []
        let bx=0,by=0,bw=graph.width || 800,bh=graph.height || 500
        if (nodes.length) {
            bx=Math.min(...nodes.map(n => n.x));by=Math.min(...nodes.map(n => n.y))
            bw=Math.max(...nodes.map(n => n.x+240))-bx;bh=Math.max(...nodes.map(n => n.y+76))-by
        }
        zoom=Math.min(1,Math.max(0.02,Math.min((width-32)/Math.max(1,bw),(height-32)/Math.max(1,bh))))
        panX=(width-bw*zoom)/2-bx*zoom
        panY=(height-bh*zoom)/2-by*zoom
    }
    function requestFit() { fitTimer.restart() }
    Timer { id: fitTimer; interval: 0; onTriggered: Qt.callLater(view.fit) }
    onVisibleChanged: if (visible) requestFit()
    onWidthChanged: if (visible) requestFit()
    onHeightChanged: if (visible) requestFit()
    Connections { target: view.book; function onFocusRequested() { view.requestFit() } }
    Rectangle { anchors.fill: parent; color: "#101b1c" }
    Item {
        x: view.panX; y: view.panY; scale: view.zoom; transformOrigin: Item.TopLeft
        width: view.graph.width || 800; height: view.graph.height || 500
        Repeater {
            model: view.graph.edges || []
            delegate: Item {
                id: edge
                required property var modelData
                Shape {
                    width: view.graph.width; height: view.graph.height
                    preferredRendererType: Shape.CurveRenderer
                    ShapePath {
                        strokeColor: edge.modelData.failure ? "#d68a76" : "#809b81"
                        strokeWidth: 1.4; cosmeticStroke: true
                        strokeStyle: edge.modelData.failure ? ShapePath.DashLine : ShapePath.SolidLine
                        fillColor: "transparent"
                        startX: edge.modelData.x1; startY: edge.modelData.y1
                        PathCubic {
                            x: edge.modelData.x2; y: edge.modelData.y2
                            control1X: edge.modelData.vertical ? edge.modelData.x1 : (edge.modelData.x1+edge.modelData.x2)/2; control1Y: edge.modelData.vertical ? (edge.modelData.y1+edge.modelData.y2)/2 : edge.modelData.y1
                            control2X: edge.modelData.vertical ? edge.modelData.x2 : (edge.modelData.x1+edge.modelData.x2)/2; control2Y: edge.modelData.vertical ? (edge.modelData.y1+edge.modelData.y2)/2 : edge.modelData.y2
                        }
                    }
                }
                Shape {
                    x: edge.modelData.x2; y: edge.modelData.y2; width: 10; height: 10
                    rotation: edge.modelData.vertical ? 0 : -90; transformOrigin: Item.TopLeft
                    preferredRendererType: Shape.CurveRenderer
                    ShapePath {
                        strokeColor: edge.modelData.failure ? "#d68a76" : "#8ca492"; strokeWidth: 1.4; cosmeticStroke: true; fillColor: "transparent"
                        startX: -4; startY: -7
                        PathLine { x: 0; y: -1 }
                        PathLine { x: 4; y: -7 }
                    }
                }
                Rectangle {
                    x: (edge.modelData.x1+edge.modelData.x2)/2-width/2; y: (edge.modelData.y1+edge.modelData.y2)/2-height/2
                    width: conditionText.implicitWidth+12; height: conditionText.implicitHeight+6; radius: 4; color: "#20312b"
                    visible: edge.modelData.failure || edge.modelData.label!=="已完成"
                    Text { id: conditionText; anchors.centerIn: parent; text: (edge.modelData.failure ? "失败条件：" : "前置：")+edge.modelData.label; color: edge.modelData.failure ? "#efb19b" : "#c5d1c5"; font.pixelSize: 10 }
                }
            }
        }
        Repeater {
            model: view.graph.nodes || []
            delegate: Rectangle {
                id: node
                required property var modelData
                x: modelData.x; y: modelData.y; width: 240; height: 76; radius: 6
                color: modelData.cardColor || "#232b32"
                border.color: modelData.id===view.book.taskDetails.id ? "#e0c99a" : modelData.color
                border.width: modelData.id===view.book.taskDetails.id ? 2 : 1
                Text { anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 9; text: node.modelData.name; textFormat: Text.PlainText; color: "#e0dbc5"; font.pixelSize: 14; wrapMode: Text.Wrap; maximumLineCount: 2; elide: Text.ElideRight }
                Rectangle { x: 0; y: 6; width: 4; height: parent.height-12; radius: 2; color: node.modelData.color }
                Row {
                    id: statusRow
                    anchors.left: parent.left; anchors.bottom: parent.bottom; anchors.leftMargin: 10; anchors.bottomMargin: 9; spacing: 6
                    Rectangle {
                        width: 17; height: 17; radius: 4; color: node.modelData.color
                        Canvas {
                            anchors.fill: parent; anchors.margins: 3
                            onPaint: {
                                const p=getContext('2d');p.reset();p.strokeStyle='#13221c';p.fillStyle='#13221c';p.lineWidth=1.8;p.lineCap='round';p.lineJoin='round'
                                const state=node.modelData.state
                                p.beginPath()
                                if(state==='complete'){p.moveTo(1,5);p.lineTo(4,9);p.lineTo(10,2)}
                                else if(state==='active'){p.moveTo(3,1);p.lineTo(9,5.5);p.lineTo(3,10);p.closePath();p.fill()}
                                else if(state==='ready'){p.moveTo(5.5,1);p.lineTo(10,5.5);p.lineTo(5.5,10);p.lineTo(1,5.5);p.closePath()}
                                else if(state==='failed'){p.moveTo(2,2);p.lineTo(9,9);p.moveTo(9,2);p.lineTo(2,9)}
                                else {p.moveTo(2,5.5);p.lineTo(9,5.5)}
                                p.stroke()
                            }
                        }
                    }
                    Text { text: node.modelData.status; color: node.modelData.color; font.pixelSize: 12; font.bold: true }
                }
                Rectangle {
                    id: traderAvatar; objectName: "taskCardTraderAvatar"
                    anchors.right: parent.right; anchors.bottom: parent.bottom; anchors.rightMargin: 9; anchors.bottomMargin: 7
                    width: 25; height: 25; radius: 4; color: "#24332c"; border.color: "#66755d"; clip: true; z: 2
                    Text { anchors.centerIn: parent; text: (node.modelData.trader || '?').slice(0,1); color: "#d8d0b5"; font.pixelSize: 11 }
                    HoverHandler { id: avatarHover }
                    ToolTip { parent: traderAvatar; visible: avatarHover.hovered; delay: 300; text: node.modelData.trader || '未分类商人'; contentItem: Text { text: node.modelData.trader || '未分类商人'; textFormat: Text.PlainText; color: "#eee5c7" } background: Rectangle { color: "#18221f"; border.color: "#626a52"; radius: 4 } }
                }
                Text {
                    objectName: "taskCardTraderName"
                    anchors.right: traderAvatar.left; anchors.rightMargin: 5; anchors.verticalCenter: traderAvatar.verticalCenter
                    width: Math.max(0,traderAvatar.x-5-(statusRow.x+statusRow.implicitWidth+8))
                    text: node.modelData.trader || "未分类商人"; textFormat: Text.PlainText; color: "#b4c5b7"; font.pixelSize: 11; elide: Text.ElideRight; horizontalAlignment: Text.AlignRight
                }
                MouseArea { anchors.fill: parent; onClicked: view.book.selectTask(node.modelData.id); onDoubleClicked: { if (view.merchantMode) view.relatedRequested(node.modelData.id);else view.book.focusTask(node.modelData.id) } }
            }
        }
    }
    DragHandler {
        target: null
        onActiveChanged: if (active) { view.dragX=view.panX; view.dragY=view.panY }
        onActiveTranslationChanged: if (active) { view.panX=view.dragX+activeTranslation.x; view.panY=view.dragY+activeTranslation.y }
    }
    MouseArea {
        anchors.fill: parent; acceptedButtons: Qt.NoButton
        onWheel: function(wheel) {
            const next=Math.max(0.02,Math.min(2.5,view.zoom*(wheel.angleDelta.y>0 ? 1.15 : 1/1.15)));const ratio=next/view.zoom
            view.panX=wheel.x-(wheel.x-view.panX)*ratio;view.panY=wheel.y-(wheel.y-view.panY)*ratio;view.zoom=next;wheel.accepted=true
        }
    }
    Label { anchors.centerIn: parent; visible: view.merchantMode && !(view.graph.nodes || []).length; text: "该商人在当前筛选下没有任务"; color: "#b8c7b1" }
    Component.onCompleted: requestFit()
}
