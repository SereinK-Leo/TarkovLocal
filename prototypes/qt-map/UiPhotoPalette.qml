pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: bar
    property var features: null
    property string localColor: "#ffcf66"
    property int localWidth: 3
    property var localRecent: []
    readonly property var preferences: features ? features.brushPreferences : ({
        color:localColor, width:localWidth, recent:localRecent, presets:["#ffcf66","#6edbff","#ff8fbc","#78e6a5","#ffffff"]
    })
    readonly property var swatches: ["#ff5454","#ff9038"].concat(preferences.presets)
    property string selectedColor: preferences.color
    property bool editingSelection: false
    readonly property color selectedPaint: selectedColor
    readonly property bool stackTools: !!Window.window && Window.window.width < 625
    property int selectedWidth: preferences.width
    property bool textMode:false
    property int selectedFontSize:36
    signal colorPicked(string value)
    signal widthPicked(int value)
    signal fontSizePicked(int value)
    property bool expanded: false
    property real hue: 0
    property real saturation: 1
    property real brightness: 1
    readonly property color customColor: Qt.hsva(hue, saturation, brightness, 1)
    spacing: 4

    function choose(value) {
        if (features && !editingSelection) features.setBrushColor(value)
        else {
            if (!editingSelection) localColor=value
            if (!preferences.presets.includes(value)) localRecent=[value].concat(localRecent.filter(c=>c!==value)).slice(0,6)
        }
        colorPicked(value)
        expanded=false
    }
    function setWidth(value) {
        if (!editingSelection) {
            if (features) features.setBrushWidth(value)
            else localWidth=value
        }
        widthPicked(value)
    }
    function openPicker() {
        if (selectedPaint.hsvHue >= 0) hue = selectedPaint.hsvHue
        saturation = selectedPaint.hsvSaturation
        brightness = selectedPaint.hsvValue
        expanded=true
    }
    onExpandedChanged: { if (expanded) picker.open(); else picker.close() }

    component Caption: Label { color:"#b8c7bd"; verticalAlignment:Text.AlignVCenter }
    component Swatch: UiIconButton {
        id: swatch
        required property string tint
        objectName:"photoSwatch"+tint
        buttonSize:29; focusPolicy:Qt.NoFocus
        checked:bar.selectedColor.toLowerCase()===tint.toLowerCase()
        hint:"使用颜色 "+tint.toUpperCase(); onClicked:bar.choose(tint)
        contentItem: Item {
            Rectangle { anchors.centerIn:parent; width:16; height:16; radius:8; color:swatch.tint; border.color:"#ccdbd0" }
        }
    }
    GridLayout {
        Layout.fillWidth:true; columns:bar.stackTools ? 1 : 2; rowSpacing:3; columnSpacing:8
        RowLayout {
            spacing:4; Layout.alignment:Qt.AlignLeft
            Caption { text:"颜色"; Layout.rightMargin:3 }
            Repeater {
                model:bar.swatches
                delegate:Swatch { required property string modelData; tint:modelData }
            }
            UiIconButton {
                id: customButton
                objectName:"photoCustomColor"; buttonSize:29; hint:"自定义颜色与最近使用的颜色"
                checked:bar.expanded || !bar.swatches.includes(bar.selectedColor); focusPolicy:Qt.NoFocus
                onClicked:if (bar.expanded) bar.expanded=false; else bar.openPicker()
                contentItem: Item {
                    Rectangle {
                        anchors.centerIn:parent; width:19; height:19; radius:10
                        color:bar.selectedPaint; border.color:"#ccdbd0"
                        Label {
                            anchors.centerIn:parent; text:"+"; font.pixelSize:18
                            color:bar.selectedPaint.r*.299+bar.selectedPaint.g*.587+bar.selectedPaint.b*.114>.55 ? "#182522" : "white"
                        }
                    }
                }
            }
        }
        RowLayout {
            spacing:4; Layout.fillWidth:true
            Rectangle { visible:!bar.stackTools; width:1; height:18; color:"#43524b"; Layout.rightMargin:7 }
            Caption { text:bar.textMode ? "字号" : "粗细"; Layout.rightMargin:3 }
            Repeater {
                model:bar.textMode ? [18,26,36,52] : [1,3,5,8]
                delegate: UiIconButton {
                    id:widthButton; required property int modelData
                    objectName:(bar.textMode ? "photoFontSize" : "photoWidth")+modelData; buttonSize:29
                    checked:(bar.textMode ? bar.selectedFontSize : bar.selectedWidth)===modelData
                    hint:(bar.textMode ? "字号 " : "线宽 ")+modelData; focusPolicy:Qt.NoFocus
                    onClicked:if (bar.textMode) bar.fontSizePicked(modelData); else bar.setWidth(modelData)
                    contentItem:Item {
                        Rectangle { visible:!bar.textMode; anchors.centerIn:parent; width:14; height:widthButton.modelData; radius:height/2; color:bar.selectedColor }
                        Label { visible:bar.textMode; anchors.centerIn:parent; text:widthButton.modelData; font.pixelSize:12; color:"#e4e9dd" }
                    }
                }
            }
            UiSlider {
                objectName:bar.textMode ? "photoFontSlider" : "photoWidthSlider"; from:bar.textMode ? 12 : 1; to:bar.textMode ? 96 : 8
                value:bar.textMode ? bar.selectedFontSize : bar.selectedWidth; stepSize:1; snapMode:Slider.SnapAlways
                Layout.preferredWidth:74; implicitHeight:25; focusPolicy:Qt.NoFocus
                onMoved:if (bar.textMode) bar.fontSizePicked(Math.round(value)); else bar.setWidth(Math.round(value))
            }
            Caption { text:bar.textMode ? bar.selectedFontSize : bar.selectedWidth; Layout.preferredWidth:18 }
            Item { Layout.fillWidth:true }
        }
    }

    Popup {
        id: picker
        objectName: "photoColorPicker"
        parent: bar
        x: Math.max(0, Math.min(customButton.mapToItem(bar,0,0).x, bar.width-width))
        y: customButton.mapToItem(bar,0,customButton.height).y+4
        width: Math.min(326, bar.width)
        padding: 10
        modal: false; focus: false
        closePolicy: Popup.CloseOnPressOutsideParent | Popup.CloseOnEscape
        onClosed: bar.expanded=false
        background: Rectangle { radius:8; color:"#22312c"; border.color:"#61756a" }
        contentItem: ColumnLayout {
            spacing:8
            RowLayout {
                Layout.fillWidth:true; spacing:8
                Rectangle {
                    id: field
                    objectName:"photoSaturationValue"
                    Accessible.name:"选择颜色深浅"; Accessible.role:Accessible.Slider
                    Layout.fillWidth:true; Layout.preferredHeight:104
                    color: Qt.hsva(bar.hue,1,1,1)
                    Rectangle {
                        anchors.fill:parent
                        gradient: Gradient {
                            orientation: Gradient.Horizontal
                            GradientStop { position:0; color:"white" }
                            GradientStop { position:1; color:"#00ffffff" }
                        }
                    }
                    Rectangle {
                        anchors.fill:parent
                        gradient: Gradient {
                            GradientStop { position:0; color:"transparent" }
                            GradientStop { position:1; color:"black" }
                        }
                    }
                    Rectangle {
                        width:12; height:12; radius:6; color:"transparent"; border.width:2; border.color:"white"
                        x:bar.saturation*(field.width-width); y:(1-bar.brightness)*(field.height-height)
                        Rectangle { anchors.fill:parent; anchors.margins:2; radius:4; color:"transparent"; border.color:"#343434" }
                    }
                    MouseArea {
                        anchors.fill:parent; cursorShape:Qt.CrossCursor; preventStealing:true
                        function pick(mouse) {
                            bar.saturation=Math.max(0,Math.min(1,mouse.x/(width-1)))
                            bar.brightness=1-Math.max(0,Math.min(1,mouse.y/(height-1)))
                        }
                        onPressed:mouse=>pick(mouse)
                        onPositionChanged:mouse=>{ if (pressed) pick(mouse) }
                    }
                }
                Rectangle {
                    id: spectrum
                    objectName:"photoHue"
                    Accessible.name:"选择色相"; Accessible.role:Accessible.Slider
                    Layout.preferredWidth:19; Layout.fillHeight:true
                    gradient: Gradient {
                        GradientStop { position:0; color:"#ff0000" }
                        GradientStop { position:1/6; color:"#ffff00" }
                        GradientStop { position:2/6; color:"#00ff00" }
                        GradientStop { position:.5; color:"#00ffff" }
                        GradientStop { position:4/6; color:"#0000ff" }
                        GradientStop { position:5/6; color:"#ff00ff" }
                        GradientStop { position:1; color:"#ff0000" }
                    }
                    Rectangle {
                        x:-2; width:spectrum.width+4; height:5; radius:2; color:"transparent"; border.color:"white"
                        y:bar.hue*(spectrum.height-height)
                        Rectangle { anchors.fill:parent; anchors.margins:1; radius:1; color:"transparent"; border.color:"#343434" }
                    }
                    MouseArea {
                        anchors.fill:parent; cursorShape:Qt.PointingHandCursor; preventStealing:true
                        function pick(mouse) { bar.hue=Math.max(0,Math.min(1,mouse.y/(height-1))) }
                        onPressed:mouse=>pick(mouse)
                        onPositionChanged:mouse=>{ if (pressed) pick(mouse) }
                    }
                }
                ColumnLayout {
                    Layout.preferredWidth:77; Layout.fillHeight:true; spacing:4
                    Caption { text:bar.textMode ? "文字预览" : "笔触预览"; Layout.alignment:Qt.AlignHCenter }
                    Rectangle {
                        Layout.fillWidth:true; Layout.fillHeight:true; radius:4; color:"#16201e"; border.color:"#42554a"
                        Rectangle {
                            objectName:"photoStrokePreview"; anchors.centerIn:parent; visible:!bar.textMode
                            width:parent.width*.68; height:bar.selectedWidth; radius:height/2; color:bar.customColor
                        }
                        Label {
                            visible:bar.textMode; anchors.centerIn:parent; text:"文字"; font.family:"Microsoft YaHei"
                            font.pixelSize:Math.max(12,Math.min(30,bar.selectedFontSize/2))
                            color:bar.customColor; style:Text.Outline; styleColor:"#18221b"
                        }
                    }
                    UiButton {
                        objectName:"photoApplyColor"; text:"使用此色"; Layout.fillWidth:true; implicitHeight:30
                        focusPolicy:Qt.NoFocus
                        onClicked:bar.choose(bar.customColor.toString())
                    }
                }
            }
            RowLayout {
                visible:bar.preferences.recent.length>0; spacing:4
                Caption { text:"最近使用" }
                Repeater { model:bar.preferences.recent; delegate:Swatch { required property string modelData; tint:modelData } }
            }
        }
    }
}
