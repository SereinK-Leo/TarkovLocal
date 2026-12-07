import QtQuick
import QtQuick.Controls.Basic as B
B.TextArea {
 id: c
 objectName: "uiTextArea"
 color: "#e4e9dd"; placeholderTextColor: "#a3b0a5"; selectionColor: "#556d50"; selectedTextColor: "#ffffff"; selectByMouse: true
 background: Rectangle { color: "#192420"; radius: 8; border.width: c.activeFocus ? 2 : 1; border.color: c.activeFocus ? "#c5ad72" : "#42504a" }
}
