import QtQuick

Item {
    id: c
    property string text: ""
    property bool running: false
    property color color: "#b9cbb9"
    readonly property bool animate: running && visible && Window.window && Window.window.visible
                                    && Window.visibility !== Window.Minimized
                                    && GraphicsInfo.api !== GraphicsInfo.Software
                                    && (typeof appMotion === "undefined" || appMotion.enabled)
    implicitWidth: label.implicitWidth
    implicitHeight: label.implicitHeight

    Text {
        id: label
        width: Math.min(c.width, Math.ceil(implicitWidth))
        height: c.height
        text: c.text
        color: c.color
        elide: Text.ElideRight
        verticalAlignment: Text.AlignVCenter
        layer.enabled: c.animate && width > 0
        layer.effect: ShaderEffect {
            property var source
            property real phase: 0
            property real bandRadius: Math.min(0.55, 64 / Math.max(1, label.width))
            fragmentShader: "BusySweep.frag.qsb"
            UniformAnimator on phase {
                from: 0; to: 1; duration: 1850; loops: Animation.Infinite
                running: c.animate
            }
        }
    }
}
