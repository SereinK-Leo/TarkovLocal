pragma ComponentBehavior: Bound
import QtQuick

Item {
    id: bezel
    required property string title
    required property string status
    property bool located: false
    readonly property real unit: 1
    readonly property real ring: 14*unit
    // Static scene items: pan and zoom never repaint this bezel.
    Rectangle { anchors.fill: parent; anchors.margins: 1; radius: width/2; color: "transparent"; border.width: bezel.ring; border.color: "#18201b"; antialiasing: true }
    Rectangle { anchors.fill: parent; anchors.margins: 1; radius: width/2; color: "transparent"; border.width: 1.5; border.color: "#6e7355"; antialiasing: true }
    Rectangle { anchors.fill: parent; anchors.margins: 4*bezel.unit; radius: width/2; color: "transparent"; border.width: 1; border.color: "#9a8d61"; antialiasing: true }
    Rectangle { anchors.fill: parent; anchors.margins: 14*bezel.unit; radius: width/2; color: "transparent"; border.width: 1; border.color: "#535e48"; antialiasing: true }
    Repeater {
        model: 60
        delegate: Item {
            required property int index
            anchors.fill: parent; rotation: index*6
            Rectangle {
                visible: !(index<=9 || index>=51 || (index>=23 && index<=37))
                anchors.horizontalCenter: parent.horizontalCenter; y: 5*bezel.unit
                width: index%5===0 ? 1.5 : 1
                height: (index%5===0 ? 6 : 3)*bezel.unit
                color: index%5===0 ? "#a7986a" : "#505b46"; antialiasing: true
            }
        }
    }
    // Dark backing only on the narrow rim, never over the map.
    Repeater {
        model: bezel.title.length
        delegate: Text {
            required property int index
            readonly property real step: Math.min(11.6/(bezel.width/2-10)*180/Math.PI,100/Math.max(1,bezel.title.length))
            readonly property real angle: (index-(bezel.title.length-1)/2)*step
            readonly property real radians: angle*Math.PI/180
            text: bezel.title.charAt(index); color: "#ded3ac"
            font.pixelSize: Math.max(9,10.5*bezel.unit); font.bold: true
            width: font.pixelSize; height: font.pixelSize+2
            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
            x: bezel.width/2+Math.sin(radians)*(bezel.width/2-10*bezel.unit)-width/2
            y: bezel.height/2-Math.cos(radians)*(bezel.height/2-10*bezel.unit)-height/2
            rotation: angle; style: Text.Outline; styleColor: "#111a14"
        }
    }
    Repeater {
        model: bezel.status.length
        delegate: Text {
            required property int index
            readonly property real angle: (index-(bezel.status.length-1)/2)*Math.min(11.8/(bezel.width/2-10)*180/Math.PI,100/Math.max(1,bezel.status.length))
            readonly property real radians: angle*Math.PI/180
            text: bezel.status.charAt(index); color: bezel.located ? "#bcc5a1" : "#c7b277"
            font.pixelSize: Math.max(8,9.5*bezel.unit)
            width: font.pixelSize; height: font.pixelSize+2
            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
            x: bezel.width/2+Math.sin(radians)*(bezel.width/2-10*bezel.unit)-width/2
            y: bezel.height/2+Math.cos(radians)*(bezel.height/2-10*bezel.unit)-height/2
            rotation: -angle; style: Text.Outline; styleColor: "#111a14"
        }
    }
    Rectangle { x: 15*bezel.unit; y: parent.height/2-2; width: 4; height: 4; radius: 2; color: bezel.located ? "#aabd84" : "#c6a45f" }
    Rectangle { x: parent.width-19*bezel.unit; y: parent.height/2-2; width: 4; height: 4; radius: 2; color: "#8b805b" }
}
