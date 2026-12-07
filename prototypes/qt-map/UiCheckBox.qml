import QtQuick
import QtQuick.Controls.Basic as B
B.CheckBox {
 id: c
 hoverEnabled: true
 readonly property bool motionEnabled: typeof appMotion==="undefined" || appMotion.enabled
 property bool tipSuppressed: false
 property string hint: ""
 UiToolTip { owner: c; text: c.hint }
 onPressed: tipSuppressed=false
 onHoveredChanged: if (!hovered) tipSuppressed=false
 objectName: "uiCheckBox"
 spacing: 7; padding: 4
 indicator: Rectangle { implicitWidth: 20; implicitHeight: 20; x: c.leftPadding; y: (c.height-height)/2; radius: 3; color: c.checked ? "#52664c" : "#14211e"; border.width: c.activeFocus ? 2 : 1; border.color: !c.enabled ? "#526056" : c.activeFocus || c.hovered ? "#d2ba7d" : "#93a18b"
 Canvas { id: mark; anchors.centerIn: parent; width: 14; height: 14; visible: c.checkState!==Qt.Unchecked
  onVisibleChanged: requestPaint()
  Connections { target: c; function onCheckStateChanged() { mark.requestPaint() } }
  onPaint: {
    const p=getContext('2d');p.reset();p.strokeStyle='#fff0bc';p.lineWidth=2;p.lineCap='round';p.lineJoin='round';p.beginPath();p.moveTo(2,7)
    if (c.checkState===Qt.PartiallyChecked) p.lineTo(12,7)
    else { p.lineTo(6,11);p.lineTo(12,3) }
    p.stroke()
  }
 }

 }
 contentItem: Text { text: c.text; font: c.font; color: c.enabled ? "#e4e9dd" : "#8c9b91"; leftPadding: c.indicator.width+c.spacing; verticalAlignment: Text.AlignVCenter; wrapMode: Text.Wrap }
}
