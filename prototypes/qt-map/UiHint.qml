import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
ColumnLayout {
 id: c
 property string text: ""
 property string caption: "操作说明"
 spacing: 4
 UiButton { text: (checked ? "收起" : "展开")+c.caption; checkable: true; id: toggle; objectName: "hintToggle"; implicitHeight: 30 }
 Label { text: c.text; visible: toggle.checked; wrapMode: Text.Wrap; Layout.fillWidth: true; color: "#a8c0a5" }
}
