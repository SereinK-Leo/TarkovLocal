import QtQuick
Canvas {
  id: glyph
  implicitWidth: 20; implicitHeight: 20
  onWidthChanged: requestPaint(); onHeightChanged: requestPaint()
  property string symbol: "locate"
  property color color: "#e4e9dd"
  onSymbolChanged: requestPaint(); onColorChanged: requestPaint()
  onPaint: {
   const p=getContext('2d');p.reset();const unit=Math.min(width,height)/24;p.translate((width-24*unit)/2,(height-24*unit)/2);p.scale(unit,unit);p.strokeStyle=glyph.color;p.lineWidth=1.7;p.lineCap='round';p.lineJoin='round'
   function line(x,y,a,b) { p.beginPath();p.moveTo(x,y);p.lineTo(a,b);p.stroke() }
   function circle(x,y,r) { p.beginPath();p.arc(x,y,r,0,Math.PI*2);p.stroke() }
   switch(glyph.symbol) {
    case 'close':line(6,6,18,18);line(18,6,6,18);break
    case 'menu':line(4,6,20,6);line(4,12,20,12);line(4,18,20,18);break
    case 'fit':line(4,9,4,4);line(4,4,9,4);line(15,4,20,4);line(20,4,20,9);line(20,15,20,20);line(20,20,15,20);line(9,20,4,20);line(4,20,4,15);break
    case 'copy':p.strokeRect(8,8,12,12);line(15,4,4,4);line(4,4,4,15);break
    case 'search':circle(10,10,6);line(15,15,21,21);break
    case 'settings':circle(12,12,6);circle(12,12,2);for(let i=0;i<8;i++){let a=i*Math.PI/4;line(12+Math.cos(a)*8,12+Math.sin(a)*8,12+Math.cos(a)*10,12+Math.sin(a)*10)}break
    case 'task':p.strokeRect(5,4,14,17);line(8,8,16,8);line(8,12,16,12);line(8,16,13,16);break
    case 'team':circle(9,8,3);circle(17,9,2);p.beginPath();p.arc(9,20,6,Math.PI,0);p.stroke();p.beginPath();p.arc(17,19,4,Math.PI,0);p.stroke();break
    case 'hud':circle(12,12,9);line(12,12,18,6);circle(12,12,2);break
    case 'info':circle(12,12,9);line(12,11,12,17);circle(12,7,.4);break
    case 'follow':line(5,19,12,4);line(12,4,19,19);line(19,19,12,15);line(12,15,5,19);break
    case 'pan':p.beginPath();p.moveTo(7,12);p.lineTo(7,5);p.quadraticCurveTo(9,3,10,5);p.lineTo(10,10);p.lineTo(10,3);p.quadraticCurveTo(12,1,13,3);p.lineTo(13,10);p.lineTo(13,5);p.quadraticCurveTo(15,3,16,5);p.lineTo(16,11);p.lineTo(17,8);p.quadraticCurveTo(20,6,20,10);p.lineTo(19,17);p.quadraticCurveTo(18,21,12,21);p.lineTo(7,18);p.lineTo(3,12);p.quadraticCurveTo(3,9,6,11);p.closePath();p.stroke();break
    case 'route':line(5,18,10,6);line(10,6,20,14);circle(5,18,2.6);circle(10,6,2.6);circle(20,14,2.6);break
    case 'pen':p.beginPath();p.moveTo(4,20);p.lineTo(6,14);p.lineTo(16,4);p.lineTo(20,8);p.lineTo(10,18);p.closePath();p.stroke();line(6,14,10,18);line(14,6,18,10);break
    case 'undo':p.beginPath();p.moveTo(8,7);p.bezierCurveTo(21,2,24,19,10,19);p.stroke();line(8,7,8,2);line(8,7,13,9);break
    case 'arrow':line(4,20,20,4);line(20,4,12,4);line(20,4,20,12);break
    case 'rect':p.strokeRect(3,5,18,14);break
    case 'crop':line(6,2,6,17);line(6,17,22,17);line(2,6,17,6);line(17,6,17,21);break
    case 'ellipse':p.beginPath();p.ellipse(3,5,18,14);p.stroke();break
    case 'circle':circle(12,12,8);break
    case 'text':line(4,7,4,4);line(4,4,20,4);line(20,4,20,7);line(12,4,12,20);line(8,20,16,20);break
    case 'refresh':p.beginPath();p.arc(12,12,8,.1,Math.PI*1.65);p.stroke();line(17,4,19,8);line(19,8,14,8);break
    case 'previous':line(15,5,8,12);line(8,12,15,19);break
    case 'next':line(9,5,16,12);line(16,12,9,19);break
    case 'person':circle(12,7,3);p.beginPath();p.arc(12,20,7,Math.PI,0);p.stroke();break
    case 'target':line(7,21,7,3);line(7,3,19,5);line(19,5,16,11);line(16,11,7,9);break
    case 'image':p.strokeRect(3,4,18,16);circle(8,9,2);line(4,18,10,12);line(10,12,14,16);line(14,16,18,12);line(18,12,21,15);break
    case 'folder':p.beginPath();p.moveTo(3,7);p.lineTo(3,4);p.lineTo(10,4);p.lineTo(12,7);p.lineTo(21,7);p.lineTo(21,20);p.lineTo(3,20);p.closePath();p.stroke();break
    case 'import':case 'export':p.strokeRect(4,3,16,18);if(glyph.symbol==='import'){line(12,6,12,17);line(8,13,12,17);line(12,17,16,13)}else{line(12,17,12,6);line(8,10,12,6);line(12,6,16,10)}break
    case 'trash':line(4,6,20,6);line(9,3,15,3);line(6,6,7,21);line(7,21,17,21);line(17,21,18,6);line(10,10,10,17);line(14,10,14,17);break
    case 'clock':circle(12,12,9);line(12,6,12,12);line(12,12,17,15);break
    case 'check':line(4,12,9,18);line(9,18,20,5);break
    case 'eye':case 'eyeOff':p.beginPath();p.moveTo(2,12);p.quadraticCurveTo(12,-1,22,12);p.quadraticCurveTo(12,25,2,12);p.stroke();circle(12,12,3);if(glyph.symbol==='eyeOff')line(3,3,21,21);break
    case 'keyboard':p.strokeRect(2,5,20,14);for(let j=0;j<2;j++)for(let i=0;i<5;i++)line(5+i*3.5,8+j*4,5.5+i*3.5,8+j*4);line(7,16,17,16);break
    case 'volume':p.beginPath();p.moveTo(3,9);p.lineTo(7,9);p.lineTo(12,4);p.lineTo(12,20);p.lineTo(7,15);p.lineTo(3,15);p.closePath();p.stroke();p.beginPath();p.arc(12,12,6,-.7,.7);p.stroke();p.beginPath();p.arc(12,12,10,-.7,.7);p.stroke();break
    case 'branch':line(5,4,5,20);line(5,12,18,12);line(18,4,18,20);circle(5,4,2);circle(5,20,2);circle(18,4,2);circle(18,20,2);break
    case 'list':for(let i=0;i<3;i++){circle(4,6+i*6,.8);line(9,6+i*6,21,6+i*6)}break
    case 'palette':circle(12,12,9);circle(8,8,1);circle(14,6,1);circle(18,11,1);circle(8,16,1);break
    default:circle(12,12,6);circle(12,12,1);line(12,2,12,6);line(12,18,12,22);line(2,12,6,12);line(18,12,22,12)
   }
  }
 }
