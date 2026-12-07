pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
ColumnLayout {
    id: c
    required property var features
    readonly property var preferences: features.brushPreferences
    signal customColorRequested()
    spacing: 8
    Label { text: "颜色"; color: "#c1d1b8" }
    component Swatch: UiIconButton {
        required property string swatchColor
        buttonSize: 30; checkable: true; checked: c.preferences.color===swatchColor
        hint: (checked ? "当前颜色 " : "使用颜色 ")+swatchColor.toUpperCase()
        onClicked: c.features.setBrushColor(swatchColor)
        contentItem: Item {
            Rectangle { anchors.centerIn: parent; width: 17; height: 17; radius: 8.5; color: parent.parent.swatchColor; border.width: 1; border.color: "#b7c6bc" }
        }
    }
    Flow {
        Layout.fillWidth: true; spacing: 6
        Repeater { model: c.preferences.presets
            delegate: Swatch { required property string modelData; swatchColor: modelData }
        }
        UiIconButton { objectName: "customBrushColor"; buttonSize: 30; symbol: "palette"; hint: "自定义画笔颜色"; onClicked: c.customColorRequested() }
    }
    Flow {
        visible: c.preferences.recent.length>0; Layout.fillWidth: true; spacing: 6
        Repeater { model: c.preferences.recent
            delegate: Swatch { required property string modelData; swatchColor: modelData }
        }
    }
    RowLayout {
        Label { text: "线宽"; color: "#c1d1b8"; Layout.fillWidth: true }
        Label { text: c.preferences.width+" px"; color: "#ddd3b8" }
    }
    RowLayout {
        spacing: 6
        Repeater { model: [1,3,5,8]
            delegate: UiIconButton {
                required property int modelData
                objectName: "brushWidthPreset"+modelData
                checkable: true; checked: c.preferences.width===modelData
                hint: "线宽 "+modelData+" 像素"; onClicked: c.features.setBrushWidth(modelData)
                contentItem: Item { Rectangle { anchors.centerIn: parent; width: 21; height: parent.parent.modelData; radius: height/2; color: c.preferences.color } }
            }
        }
    }
    UiSlider { objectName: "brushWidthSlider"; Layout.fillWidth: true; from: 1; to: 8; stepSize: 1; snapMode: Slider.SnapAlways; value: c.preferences.width; onMoved: c.features.setBrushWidth(Math.round(value)) }
    Rectangle {
        Layout.fillWidth: true; height: 40; color: "#1b2723"; radius: 6
        Canvas {
            id: sample; objectName: "brushPreview"; anchors.fill: parent
            Connections { target: c; function onPreferencesChanged() { sample.requestPaint() } }
            onWidthChanged: requestPaint()
            onPaint: { const p=getContext('2d');p.reset();p.strokeStyle=c.preferences.color;p.lineWidth=c.preferences.width;p.lineCap='round';p.beginPath();p.moveTo(14,height*.65);p.bezierCurveTo(width*.35,0,width*.6,height,width-14,height*.35);p.stroke() }
        }
    }
}
