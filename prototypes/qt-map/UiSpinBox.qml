import QtQuick
import QtQuick.Controls.Basic as B
B.SpinBox {
 id: c
 objectName: "uiSpinBox"
 palette.text: "#e4e9dd"; palette.buttonText: "#e4e9dd"; palette.base: "#14211e"; palette.highlight: "#556d50"; palette.highlightedText: "#ffffff"
 background: Rectangle { color: "#14211e"; radius: 8; border.color: c.activeFocus ? "#c5ad72" : "#506454" }
 up.indicator: Rectangle { x: c.mirrored ? 0 : c.width-width; width: 32; height: c.height; color: c.up.pressed ? "#52664c" : "#2b3c34"; Text { anchors.centerIn: parent; text: "+"; font.pixelSize: 20; color: c.up.enabled ? "#e4e9dd" : "#8c9b91" } }
 down.indicator: Rectangle { x: c.mirrored ? c.width-width : 0; width: 32; height: c.height; color: c.down.pressed ? "#52664c" : "#2b3c34"; Text { anchors.centerIn: parent; text: "−"; font.pixelSize: 20; color: c.down.enabled ? "#e4e9dd" : "#8c9b91" } }
}
