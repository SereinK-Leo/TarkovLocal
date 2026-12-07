pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
UiButton {
 id: c
 required property var team
 property alias tooltipSuppressed: c.tipSuppressed
 onPressed: tipSuppressed=true
 onHoveredChanged: if (!hovered) tipSuppressed=false
 property bool compact: false
 readonly property var connectionState: team.connectionIndicator
 implicitHeight: compact ? 36 : 60
 Layout.minimumHeight: compact ? 36 : 60; Layout.maximumHeight: compact ? 36 : 60
 Layout.preferredHeight: compact ? 36 : 60; Layout.alignment: Qt.AlignVCenter
 padding: 0; horizontalPadding: 0; verticalPadding: 0
 Accessible.name: "多人联机 · "+connectionState.label
 contentItem: Item {
  Item {
   width: 20; height: 20; x: 10; anchors.verticalCenter: parent.verticalCenter
   Rectangle { anchors.fill: parent; radius: 10; color: c.connectionState.color; opacity: .16 }
   Rectangle { id: lamp; objectName: "connectionLamp"; anchors.centerIn: parent; width: 10; height: 10; radius: 5; color: c.connectionState.color
    SequentialAnimation on opacity { running: c.connectionState.pulse && c.visible && (typeof appMotion==="undefined" || appMotion.enabled); loops: Animation.Infinite; NumberAnimation { from: 1; to: .35; duration: 850 } NumberAnimation { from: .35; to: 1; duration: 850 } }
    onColorChanged: if (!c.connectionState.pulse) opacity=1
   }
  }
  Label {
   objectName: "compactConnectionLabel"
   visible: c.compact; x: 38; width: parent.width-x-10; height: parent.height
   text: c.connectionState.label; color: "#e8e5cf"; elide: Text.ElideRight; verticalAlignment: Text.AlignVCenter
  }
  Column {
   visible: !c.compact; x: 38; width: parent.width-x-10; anchors.verticalCenter: parent.verticalCenter; spacing: 3
   Row {
    spacing: 6; width: parent.width
    UiGlyph { objectName: "teamEntryIcon"; symbol: "team"; width: 18; height: 18; color: "#e0d2a4"; anchors.verticalCenter: parent.verticalCenter }
    Label { objectName: "teamEntryTitle"; text: "多人联机"; color: "#e8e5cf"; font.bold: true; elide: Text.ElideRight; width: parent.width-24; anchors.verticalCenter: parent.verticalCenter }
   }
   Label { text: c.connectionState.label; color: c.connectionState.color; font.pixelSize: 12; elide: Text.ElideRight; width: parent.width }
  }
 }
 hint: connectionState.detail
}
