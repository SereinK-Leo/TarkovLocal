import QtQuick
import QtQuick.Controls
Rectangle {
    id: c
    property real markerSize: 15
    property real markerOpacity: .65
    implicitHeight: 64; radius: 8; color: "#1c2925"
    Canvas {
        id: preview; width: 64; height: 64
        onPaint: {
            const p=getContext('2d');p.reset();p.save();p.translate(32,32);p.rotate(Math.PI);p.scale(c.markerSize/15,c.markerSize/15);p.globalAlpha=c.markerOpacity;
            p.beginPath();p.moveTo(0,10);p.lineTo(-6.5,-6);p.lineTo(0,-2.5);p.lineTo(6.5,-6);p.closePath();
            p.fillStyle='#e4d59b';p.fill();p.lineJoin='round';p.lineWidth=3;p.strokeStyle='#13221e';p.stroke();p.lineWidth=1;p.strokeStyle='#f3f0dc';p.stroke();p.restore()
        }
    }
    Text { x: 70; anchors.verticalCenter: parent.verticalCenter; text: "自身标记预览 · "+Math.round(c.markerSize)+" 像素 / "+Math.round(c.markerOpacity*100)+"%"; color: "#b5c9b7"; font.pixelSize: 12 }
    onMarkerSizeChanged: preview.requestPaint()
    onMarkerOpacityChanged: preview.requestPaint()
}
