import QtQuick
import QtQuick.Controls
ToolTip {
    id: tip
    required property var owner
    objectName: "actionToolTip"
    parent: owner
    delay: 400
    timeout: -1
    visible: owner.visible && owner.Window.visibility!==Window.Hidden && !!text && (owner.hovered || owner.visualFocus) && (!owner.pressed || owner.checkable) && !owner.tipSuppressed
    readonly property point anchorPosition: owner.Window.contentItem ? owner.mapToItem(owner.Window.contentItem,0,0) : Qt.point(0,0)
    width: Math.min(340,implicitWidth,Math.max(100,owner.Window.width-12))
    x: Math.max(6-anchorPosition.x,Math.min((owner.width-width)/2,owner.Window.width-anchorPosition.x-width-6))
    y: anchorPosition.y+owner.height+8+height<=owner.Window.height ? owner.height+8 : -height-8
    padding: 9
    contentItem: Text { text: tip.text; color: "#eee5c7"; font.pixelSize: 12; wrapMode: Text.Wrap }
    background: Rectangle { color: "#18221f"; border.color: "#626a52"; radius: 6 }
    enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: typeof appMotion!=="undefined" && !appMotion.enabled ? 0 : 100 } }
    exit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: typeof appMotion!=="undefined" && !appMotion.enabled ? 0 : 70 } }
}
