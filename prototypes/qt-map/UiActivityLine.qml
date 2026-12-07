import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
ColumnLayout {
    id: c
    objectName: "activityLine"
    property bool busy: false
    property string message: ""
    property bool compact: false
    property bool canCancel: false
    property double started: 0
    property int elapsed: 0
    property bool hadResult: false
    property bool busyVisual: false
    readonly property bool cancelled: /已取消|取消完成/.test(message)
    readonly property bool failure: /失败|错误|无法|未应用|未恢复|不可用/.test(message)
    signal cancelRequested()
    spacing: 3
    onBusyChanged: { if (busy) { started=Date.now();elapsed=0;hadResult=false;revealBusy.restart() } else { revealBusy.stop();busyVisual=false;hadResult=true } }
    Component.onCompleted: if (busy) { started=Date.now();revealBusy.restart() }
    Timer { id: revealBusy; interval: 200; onTriggered: c.busyVisual=c.busy }
    Timer {
        interval: 1000; repeat: true
        running: c.busy && !c.compact && c.visible && c.Window.window && c.Window.window.visible
                 && c.Window.visibility !== Window.Minimized
        onTriggered: c.elapsed=Math.max(0,Math.floor((Date.now()-c.started)/1000))
    }
    RowLayout {
        Layout.fillWidth: true; spacing: 7
        UiSpinner { Layout.preferredWidth: 18; Layout.preferredHeight: 18; visible: c.busyVisual; running: c.busyVisual }
        UiGlyph { Layout.preferredWidth: 17; Layout.preferredHeight: 17; visible: !c.busy && (c.hadResult || c.failure); symbol: c.failure || c.cancelled ? "info" : "check"; color: c.failure ? "#eda28e" : "#a7cfab" }
        UiBusyText { Layout.fillWidth: true; text: c.message; running: c.busyVisual; color: c.failure ? "#eda28e" : "#c2d1bc" }
        UiButton { visible: c.canCancel && c.busy; text: "取消"; onClicked: c.cancelRequested() }
    }
    Label { visible: !c.compact && c.busy && c.elapsed>=5; text: "已用 "+c.elapsed+" 秒"+(c.elapsed>=30 ? " · 仍在处理，可继续使用地图" : ""); color: "#97aaa0"; font.pixelSize: 11; Layout.fillWidth: true; wrapMode: Text.Wrap }
}
