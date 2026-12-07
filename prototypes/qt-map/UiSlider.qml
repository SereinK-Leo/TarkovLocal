import QtQuick
import QtQuick.Controls.Basic as B
B.Slider {
        id: control
        implicitHeight: 32; leftPadding: 10; rightPadding: 10
        background: Rectangle {
            x: control.leftPadding; y: control.topPadding+(control.availableHeight-height)/2
            width: control.availableWidth; height: 6; radius: 3
            color: "#40524a"
            Rectangle { objectName: "sliderValueFill"; width: control.position*parent.width; height: parent.height; radius: 3; color: control.enabled ? "#c5ad72" : "#74806e" }
        }
        handle: Rectangle {
            x: control.leftPadding+control.visualPosition*control.availableWidth-width/2
            y: control.topPadding+(control.availableHeight-height)/2
            width: 18; height: 18; radius: 9
            color: control.pressed ? "#fff0c2" : control.hovered ? "#ecd49a" : "#d6c18c"
            border.width: control.activeFocus ? 2 : 1
            border.color: "#101c19"
        }
    }
