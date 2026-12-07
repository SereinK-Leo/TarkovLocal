import QtQuick
import QtQuick.Controls
Label {
 id: c
 property string message: ""
 property int revision: 0
 onRevisionChanged: { expired=false; if (!failure) dismiss.restart() }
 property bool failure: /失败|错误|无法|未完成|不能|必须|禁止|未保存|未导出/.test(message)
 property bool expired: false
 property string nextStep: ""
 text: message+(failure && nextStep ? " · "+nextStep : "")
 visible: message.length>0 && (!expired || failure)
 color: failure ? "#f0b19d" : "#c7dbab"; wrapMode: Text.Wrap; padding: 6
 background: Rectangle { radius: 4; color: c.failure ? "#3c2d26" : "#25382c" }
 onMessageChanged: { expired=false; if (!failure) dismiss.restart();else dismiss.stop() }
 Timer { id: dismiss; interval: 5000; onTriggered: c.expired=true }
}
