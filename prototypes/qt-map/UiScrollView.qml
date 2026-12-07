import QtQuick
import QtQuick.Controls.Basic as B
B.ScrollView {
    id: c
    objectName: "safeScrollView"
    // Clip the scrolling content, not the bar in the enclosing panel's margin.
    clip: false
    readonly property bool edgeScrollLayout: true
    leftPadding: 0; rightPadding: 0; topPadding: 2; bottomPadding: 2
    contentWidth: availableWidth
    Binding { target: c.contentItem; property: "clip"; value: true }
    B.ScrollBar.horizontal.policy: B.ScrollBar.AlwaysOff
    B.ScrollBar.vertical: UiScrollBar {
        parent: c; x: c.width+1; y: c.topPadding
        height: c.availableHeight
    }
}
