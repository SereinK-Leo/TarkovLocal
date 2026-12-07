import QtQuick
import QtQuick.Controls.Basic as B
B.ComboBox {
 id: c
 readonly property bool motionEnabled: typeof appMotion==="undefined" || appMotion.enabled
 objectName: "uiComboBox"
 implicitHeight: 36; leftPadding: 10; rightPadding: 28
 palette.buttonText: "#e4e9dd"; palette.text: "#e4e9dd"; palette.highlight: "#405247"; palette.highlightedText: "#fff0bc"; palette.base: "#182623"
 contentItem: Text { text: c.displayText; font: c.font; color: c.enabled ? "#e4e9dd" : "#8c9b91"; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight }
 indicator: Canvas { x: c.width-width-9; y: (c.height-height)/2; width: 12; height: 8
  onPaint: { const p=getContext('2d');p.reset();p.strokeStyle='#d2ba7d';p.lineWidth=1.7;p.lineCap='round';p.beginPath();p.moveTo(2,2);p.lineTo(6,6);p.lineTo(10,2);p.stroke() }
 }
 background: Rectangle { Behavior on color { ColorAnimation { duration: c.motionEnabled ? 110 : 0 } } radius: 8; color: c.hovered ? "#2c4035" : "#203129"; border.width: c.activeFocus ? 2 : 1; border.color: c.activeFocus ? "#c5ad72" : "#506454" }
 delegate: UiMenuItem { required property int index; width: c.width; text: c.textAt(index); highlighted: c.highlightedIndex===index }
 popup: B.Popup { y: c.height+3; width: c.width; padding: 4; implicitHeight: Math.min(contentItem.implicitHeight+8,320)
  contentItem: ListView { clip: true; implicitHeight: contentHeight; model: c.popup.visible ? c.delegateModel : null; currentIndex: c.highlightedIndex; B.ScrollIndicator.vertical: B.ScrollIndicator {} }
  enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: c.motionEnabled ? 100 : 0 } }
  exit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: c.motionEnabled ? 70 : 0 } }
  background: Rectangle { color: "#182623"; border.color: "#70745b"; radius: 8 }
 }
}
