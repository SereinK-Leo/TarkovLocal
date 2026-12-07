import QtQuick
import QtQuick.Controls.Basic as B
B.TextField {
 id: c
 objectName: "uiTextField"
 color: enabled ? "#e4e9dd" : "#8c9b91"; placeholderTextColor: "#a3b0a5"; selectionColor: "#556d50"; selectedTextColor: "#ffffff"; selectByMouse: true
 background: Rectangle { implicitHeight: 36; implicitWidth: 140; radius: 8; color: "#192420"; border.width: c.activeFocus ? 2 : 1; border.color: c.activeFocus ? "#c5ad72" : "#42504a" }
}
