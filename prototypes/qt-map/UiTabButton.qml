import QtQuick
import QtQuick.Controls.Basic as B
import QtQuick.Layouts
B.TabButton {
 id: c
 property string symbol: ""
 property real iconThreshold: 100
 readonly property bool motionEnabled: typeof appMotion==="undefined" || appMotion.enabled
 objectName: "uiTabButton"
 implicitHeight: 38; padding: 8
 contentItem: RowLayout {
  spacing: 6
  UiGlyph { Layout.preferredWidth: 17; Layout.preferredHeight: 17; visible: !!c.symbol && c.width>=c.iconThreshold; symbol: c.symbol; color: c.checked ? "#fff0bc" : "#b9c9be" }
  Text { text: c.text; font: c.font; color: !c.enabled ? "#8c9b91" : c.checked ? "#fff0bc" : "#d4ded0"; Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight }
 }
 background: Rectangle { Behavior on color { ColorAnimation { duration: c.motionEnabled ? 110 : 0 } } radius: 8; color: c.checked ? "#354a3e" : c.hovered ? "#2c4035" : "#203129"; border.color: c.activeFocus ? "#c5ad72" : "#3c5043"; Rectangle { anchors.bottom: parent.bottom; anchors.bottomMargin: 2; x: 8; width: parent.width-16; height: 2; radius: 1; color: c.checked ? "#c5ad72" : "transparent" } }
}
