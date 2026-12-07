import QtQuick
import QtQuick.Controls.Basic as B
B.Button {
 id: c
 hoverEnabled: true
 property string symbol: ""
 property string hint: ""
 property bool tipSuppressed: false
 readonly property bool motionEnabled: typeof appMotion==="undefined" || appMotion.enabled
 onPressed: if (!checkable) tipSuppressed=true
 onHoveredChanged: if (!hovered) tipSuppressed=false
 objectName: "uiButton"
 implicitHeight: 36; padding: 9; spacing: 6
 palette.buttonText: enabled ? "#e4e9dd" : "#8c9b91"
 Accessible.name: hint || text
 UiToolTip { owner: c; text: c.hint }
 contentItem: Item {
  implicitWidth: title.implicitWidth+(c.symbol ? 24 : 0); implicitHeight: Math.max(20,title.implicitHeight)
  Row {
   anchors.centerIn: parent; spacing: 6
   UiGlyph { width: 18; height: 18; anchors.verticalCenter: parent.verticalCenter; visible: !!c.symbol; symbol: c.symbol; color: c.enabled ? (c.checked ? "#fff0bc" : "#e4e9dd") : "#8c9b91" }
   Text { id: title; text: c.text; width: Math.max(0,Math.min(implicitWidth,parent.parent.width-(c.symbol ? 24 : 0))); font: c.font; color: !c.enabled ? "#8c9b91" : c.checked ? "#fff0bc" : "#e4e9dd"; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight }
  }
 }
 background: Rectangle {
  radius: 8; color: !c.enabled ? "#24312d" : c.down ? "#4c5e4b" : c.checked ? "#4b5940" : c.hovered ? "#354a3e" : "#2b3531"
  border.width: c.activeFocus ? 2 : 1; border.color: c.activeFocus || c.checked ? "#c5ad72" : "#42504a"
  Behavior on color { ColorAnimation { duration: c.motionEnabled ? 110 : 0 } }
  Behavior on border.color { ColorAnimation { duration: c.motionEnabled ? 110 : 0 } }
 }
}
