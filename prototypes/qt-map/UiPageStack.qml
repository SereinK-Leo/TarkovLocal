import QtQuick
import QtQuick.Layouts
StackLayout {
    id: c
    property var previousPage: null
    function reveal() {
        fade.stop()
        if (previousPage) previousPage.opacity=1
        const page=children[currentIndex]
        previousPage=page || null
        if (page && visible && Window.visibility!==Window.Hidden && (typeof appMotion==="undefined" || appMotion.enabled)) {
            fade.target=page;fade.start()
        }
    }
    onCurrentIndexChanged: Qt.callLater(reveal)
    onVisibleChanged: if (!visible) { fade.stop();if (previousPage) previousPage.opacity=1 }
    NumberAnimation { id: fade; property: "opacity"; from: .35; to: 1; duration: 140 }
}
