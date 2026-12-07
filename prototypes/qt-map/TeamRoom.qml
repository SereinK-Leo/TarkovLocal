pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: win
    objectName: "teamRoomWindow"
    required property var backend
    property var team: backend.team
    property string chosenColor: team.colors[0]
    width: 760; height: 680; minimumWidth: 650; minimumHeight: 540
    visible: false; transientParent: null
    title: "FRP 联机 · "+backend.gameMode
    property string materialRole: "base"
    property bool materialApplied: false
    color: "#202927"
    palette.window: "#202927"; palette.windowText: "#dce4d9"; palette.text: "#dce4d9"; palette.button: "#34443b"; palette.buttonText: "#e2dac5"; palette.base: "#182321"; palette.highlight: "#61745b"; palette.placeholderText: "#84978a"
    ColumnLayout {
        anchors.fill: parent; anchors.margins: 14; spacing: 10
        UiActivityLine { objectName: "roomConnectionActivity"; Layout.fillWidth: true; busy: win.team.connectionIndicator.pulse; message: win.team.status }
        RowLayout {
            Label { text: "昵称" }
            UiTextField { id: name; objectName: "teamNickname"; text: win.team.nickname; Layout.fillWidth: true; maximumLength: 24 }
            UiButton { objectName: "renameTeam"; text: "应用昵称"; symbol: "check"; onClicked: win.team.rename(name.text) }
        }
        RowLayout {
            Label { text: "偏好颜色" }
            Repeater {
                model: win.team.colors
                delegate: Rectangle {
                    id: colorChoice
                    required property string modelData
                    width: 28; height: 28; radius: 14; color: modelData
                    border.width: win.chosenColor===modelData ? 3 : 0; border.color: "#f4edce"
                    opacity: win.team.active ? 0.5 : 1
                    MouseArea { anchors.fill: parent; enabled: !win.team.active; onClicked: win.chosenColor=colorChoice.modelData }
                }
            }
            Label { text: "冲突颜色由房间自动区分"; color: "#a1b7a3" }
        }
        Label { objectName: "roomConnectionSummary"; text: !win.team.active ? "尚未加入房间" : win.team.hosting ? "房间已创建 · "+(win.team.address ? "公网地址已填写（未验证连通）" : "未填写公网地址")+" · 其他队员 "+Math.max(0,win.team.members.length-1)+" 人" : win.team.connected ? "已连接房间" : "正在连接 / 重试"; color: "#d8cb9e"; wrapMode: Text.Wrap; Layout.fillWidth: true }
        Label { text: win.team.status; color: "#bad4ad"; Layout.fillWidth: true; wrapMode: Text.Wrap }
        UiFeedback { message: win.team.message; revision: win.team.feedbackSerial; failure: win.team.hasError; nextStep: "核对本页输入后重试"; Layout.fillWidth: true }
        UiPageStack {
            currentIndex: win.team.active ? 1 : 0; Layout.fillWidth: true; Layout.fillHeight: true
            ColumnLayout {
                UiTabBar { id: tabs; objectName: "roomTabs"; Layout.fillWidth: true; UiTabButton { text: "创建房间" } UiTabButton { text: "加入房间" } }
                UiPageStack {
                    currentIndex: tabs.currentIndex; Layout.fillWidth: true; Layout.fillHeight: true
                    ColumnLayout {
                        Label { text: "房主 · 本地服务"; color: "#d6c59c"; font.bold: true }
                        RowLayout { Label { text: "本地端口" } UiSpinBox { id: port; from: 1; to: 65535; value: win.team.localPort; editable: true } }
                        UiHint { caption: "FRP 连接说明"; text: "创建后，将 FRP TCP 隧道的本地目标设置为 127.0.0.1 和这里的端口；队友使用隧道的公网地址加入。FRP 客户端需自行启动。"; Layout.fillWidth: true }
                        Label { text: "邀请中使用的公网地址（域名:端口）" }
                        UiTextField { id: hostAddress; objectName: "teamHostAddress"; text: win.team.address; placeholderText: "例如 example.com:12345"; Layout.fillWidth: true }
                        UiButton { objectName: "hostTeam"; text: "创建房间"; symbol: "team"; onClicked: win.team.host(name.text,port.value,hostAddress.text,win.chosenColor) }
                        Item { Layout.fillHeight: true }
                    }
                    ColumnLayout {
                        Label { text: "队员 · 连接已有房间"; color: "#d6c59c"; font.bold: true }
                        Label { text: "公网地址或完整邀请" }
                        UiTextField { id: address; objectName: "teamAddress"; text: win.team.address; placeholderText: "粘贴队友提供的邀请或域名:端口"; Layout.fillWidth: true }
                        UiButton { text: "粘贴完整邀请"; symbol: "copy"; onClicked: { const invite=win.team.pasteInvite(); if (invite.address) { address.text=invite.address; password.text=invite.key } } }
                        Label { text: "房间口令" }
                        UiTextField { id: password; text: ""; echoMode: reveal.checked ? TextInput.Normal : TextInput.Password; Layout.fillWidth: true }
                        UiCheckBox { id: reveal; text: "显示口令"; hint: checked ? "口令已显示 · 点击隐藏" : "口令已隐藏 · 点击显示" }
                        UiButton { objectName: "joinTeam"; text: "加入房间"; symbol: "team"; onClicked: win.team.join(name.text,address.text,password.text,win.chosenColor) }
                        Item { Layout.fillHeight: true }
                    }
                }
            }
            ColumnLayout {
                Label { text: (win.team.hosting ? '房主 · 本地目标 '+win.team.localEndpoint : '队员 · '+win.backend.gameMode)+' · '+win.team.members.length+'人'; color: "#c2d4b4"; wrapMode: Text.Wrap; Layout.fillWidth: true }
                Label { text: "邀请公网地址"; visible: win.team.hosting }
                UiTextField { id: inviteAddress; visible: win.team.hosting; text: win.team.address; placeholderText: "域名:端口"; Layout.fillWidth: true }
                RowLayout {
                    UiIconButton { symbol: "copy"; hint: "复制房间邀请（包含口令）"; onClicked: win.team.copyInvite(win.team.hosting ? inviteAddress.text : win.team.address) }
                    Item { Layout.fillWidth: true }
                    UiButton { objectName: "leaveTeam"; text: win.team.hosting ? "关闭房间…" : "离开房间"; onClicked: { if (win.team.hosting) closeRoom.open();else win.team.leave() } }
                }
                ListView {
                    id: roster
                    Layout.fillWidth: true; Layout.fillHeight: true; clip: true; spacing: 6; model: win.team.members
                    ScrollBar.vertical: UiEdgeScrollBar { view: roster }
                    delegate: Rectangle {
                        id: member
                        required property var modelData
                        width: roster.width; height: 64; radius: 5; color: "#22332c"; border.color: modelData.color
                        ColumnLayout {
                            anchors.fill: parent; anchors.margins: 8
                            Label { text: member.modelData.name; color: member.modelData.color; font.bold: true }
                            Label { text: member.modelData.location+' · '+member.modelData.age; color: "#b0c4b0"; elide: Text.ElideRight; Layout.fillWidth: true }
                        }
                    }
                }
            }
        }
        UiHint { caption: "联机操作说明"; text: "关闭窗口不会退出房间。每人截图后同步位置与朝向，超过30秒标为过期；断线自动重试。最多8人，房间内模式一致。邀请包含口令，请只发给队友。"; Layout.fillWidth: true }
    }
    Dialog {
        background: Rectangle { radius: 12; color: "#202e2a"; border.color: "#52665a" }
 id: closeRoom; objectName: "closeRoomConfirm"; anchors.centerIn: parent; width: Math.min(440,win.width-40); modal: true; title: "关闭房间"; standardButtons: Dialog.Ok | Dialog.Cancel; contentItem: Label { text: "关闭房间会断开所有队员。个人规划仍会保留，是否继续？"; wrapMode: Text.Wrap } onAccepted: win.team.leave() }
}
