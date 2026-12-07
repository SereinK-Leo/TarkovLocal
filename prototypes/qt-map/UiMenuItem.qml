import QtQuick
import QtQuick.Controls.Basic as B
B.MenuItem {
 id: c
 objectName: "uiMenuItem"
 implicitHeight: visible ? 34 : 0; implicitWidth: 230; leftPadding: 10; rightPadding: 10
 contentItem: Text { text: c.text; font: c.font; color: !c.enabled ? "#8c9b91" : c.highlighted ? "#fff0bc" : "#e4e9dd"; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight }
 background: Rectangle { radius: 7; color: c.highlighted && c.enabled ? "#405247" : "#182623"; border.color: c.activeFocus ? "#c5ad72" : "transparent" }
}
