import QtQuick
Item {
 id: c
 property real radius: 14
 property color color: "#111b1e"
 Repeater {
  model: 4
  Canvas {
   required property int index
   width: c.radius; height: c.radius
   x: index===1 || index===2 ? c.width-width : 0
   y: index>=2 ? c.height-height : 0
   rotation: index*90; antialiasing: true
   onPaint: { const p=getContext('2d');p.reset();p.fillStyle=c.color;p.beginPath();p.moveTo(0,0);p.lineTo(width,0);p.arc(width,height,width,-Math.PI/2,-Math.PI,true);p.closePath();p.fill() }
   onWidthChanged: requestPaint();onHeightChanged: requestPaint()
  }
 }
}
