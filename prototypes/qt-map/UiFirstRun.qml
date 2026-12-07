import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Dialog {
    id: c
    required property var backend
    signal directoriesRequested()
    objectName: "firstRunDialog"
    title: "欢迎使用塔科夫地图"
    modal: true; closePolicy: Popup.NoAutoClose
    width: 520
    background: Rectangle { radius: 14; color: "#202e2a"; border.color: "#52665a" }
    contentItem: ColumnLayout {
        spacing: 14
        Label { text: "先选模式，其余设置已为你准备好"; color: "#e3d5ad"; font.pixelSize: 18 }
        UiComboBox { id: mode; model: ["PVE","PVP"]; currentIndex: c.backend.gameMode==="PVE" ? 0 : 1; Layout.fillWidth: true }
        Label { Layout.fillWidth: true; wrapMode: Text.Wrap; text: "已默认开启：成功定位后删除对应截图、对局战术提示音、自动切图和切层。可在设置中调整。"; color: "#b7c8bc" }
        Label { Layout.fillWidth: true; wrapMode: Text.Wrap; text: c.backend.firstUse.state.busy ? "正在自动识别游戏目录…" : (c.backend.firstUse.state.shotsReady ? "✓ 截图目录已就绪" : "○ 截图目录待配置")+"\n"+(c.backend.firstUse.state.logsReady ? "✓ 日志目录已就绪" : "○ 日志目录待配置"); color: "#dce4d9" }
        UiButton { text: "查看 / 手动选择目录"; onClicked: c.directoriesRequested() }
        RowLayout {
            Layout.alignment: Qt.AlignRight
            UiButton { objectName: "finishFirstUse"; text: "开始使用"; onClicked: { c.backend.firstUse.finish(mode.currentText);c.close() } }
        }
    }
}
