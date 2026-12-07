import QtQuick
import QtQuick.Controls.Basic as B
B.ScrollBar {
    id: c
    objectName: "safeScrollBar"
    implicitWidth: 8; implicitHeight: 8
    hoverEnabled: true; interactive: true
    padding: 0; minimumSize: 0.07
    policy: B.ScrollBar.AsNeeded
    background: Item {}
    contentItem: Item {
        implicitWidth: 8; implicitHeight: 24
        Rectangle {
            anchors.centerIn: parent
            width: c.orientation===Qt.Vertical ? (c.hovered || c.pressed ? 4 : 2) : parent.width
            height: c.orientation===Qt.Vertical ? parent.height : (c.hovered || c.pressed ? 4 : 2)
            radius: 3; color: c.pressed ? "#d6c08d" : "#91a299"
            opacity: c.active || c.hovered || c.pressed ? 0.9 : 0
            Behavior on opacity { NumberAnimation { duration: 160 } }
            Behavior on width { NumberAnimation { duration: 100 } }
        }
    }
}
