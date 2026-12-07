import QtQuick
Item {
    id: c
    objectName: "activitySpinner"
    property bool running: false
    property color color: "#d6c18c"
    readonly property bool motionEnabled: typeof appMotion==="undefined" || appMotion.enabled
    implicitWidth: 18; implicitHeight: 18
    Canvas {
        id: ring; anchors.fill: parent
        onWidthChanged: requestPaint(); onHeightChanged: requestPaint()
        Connections { target: c; function onColorChanged() { ring.requestPaint() } }
        onPaint: {
            const p=getContext('2d');p.reset();const r=Math.max(1,Math.min(width,height)/2-2)
            p.lineWidth=1.7;p.strokeStyle=c.color;p.globalAlpha=0.18;p.beginPath();p.arc(width/2,height/2,r,0,Math.PI*2);p.stroke()
            p.globalAlpha=1;p.lineCap='round';p.beginPath();p.arc(width/2,height/2,r,-Math.PI/2,Math.PI*.8);p.stroke()
        }
        RotationAnimator on rotation {
            from: 0; to: 360; duration: 950; loops: Animation.Infinite
            running: c.running && c.visible && c.Window.window && c.Window.window.visible
                     && c.Window.visibility !== Window.Minimized && c.motionEnabled
        }
    }
}
