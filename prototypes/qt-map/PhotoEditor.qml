pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: editor
    objectName: "pointPhotoEditor"
    property url photoSource: ""
    property string pointName: ""
    property bool saving: false
    property string errorMessage: ""
    property var features: null
    property var photoTools: null
    property bool gameScreenshot: false
    property bool passive: true
    property var marks: []
    property string mode: "arrow"
    property string previousMode: "arrow"
    property bool confirmingDiscard: false
    property int preferredFontSize:36
    property var pendingText:null
    readonly property var selectedShape: drawing.selectedShape()
    readonly property bool textSelected: !!selectedShape && selectedShape.tool==="text"
    readonly property var bottomCrop: photoTools ? photoTools.bottomCrop(marks) : ({checked:false,operation:{},note:""})
    readonly property bool canSave:drawing.ready && !saving && mode!=="crop" && !textInput.visible
    signal editsChanged(var marks)
    signal saveRequested(var marks)
    signal saveAndContinueRequested(var operations)
    signal retakeRequested()
    signal cancelRequested()
    signal discardRequested()

    width:Math.min(1060,Screen.desktopAvailableWidth); height:Math.min(750,Screen.desktopAvailableHeight)
    minimumWidth:Math.min(560,Screen.desktopAvailableWidth); minimumHeight:Math.min(405,Screen.desktopAvailableHeight)
    visible:false; transientParent:null; color:"#202b29"
    flags:Qt.Window | (passive ? Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus : 0)
    title:"编辑实景图"+(pointName ? " · "+pointName : "")
    palette.windowText:"#dce4d9"; palette.text:"#dce4d9"; palette.highlight:"#61745b"
    function begin(sourceUrl,name,initialMarks) {
        textInput.dismiss(); pendingText=null
        photoSource=sourceUrl; pointName=name || ""
        marks=Array.from(initialMarks || [])
        confirmingDiscard=false; paletteBar.expanded=false; mode="arrow"
        drawing.reset()
        show()
        if (!passive) requestActivate()
    }
    function finish() {
        textInput.dismiss(); pendingText=null
        hide(); photoSource=""; pointName=""; marks=[]
        confirmingDiscard=false; paletteBar.expanded=false; drawing.reset()
    }
    function park() {
        if (saving) return
        textInput.dismiss(); pendingText=null
        drawing.abortDrag(); confirmingDiscard=false; paletteBar.expanded=false
        hide(); cancelRequested()
    }
    function addEdit(op) {
        if (saving || !op || marks.length >= 256) return
        marks=marks.concat([op]); editsChanged(marks)
    }
    function selectTool(tool) {
        if (mode!==tool && tool==="crop") previousMode=mode
        mode=tool; paletteBar.expanded=false
    }
    function undo() {
        if (saving || mode==="crop" || !marks.length) return
        drawing.abortDrag()
        marks=marks.slice(0,-1); editsChanged(marks)
    }
    function inputText(point,target) {
        if (saving || marks.length>=256) return
        const item=target<0 ? null : drawing.selectedShape()
        pendingText={point:point, target:target, color:paletteBar.preferences.color, size:preferredFontSize}
        textInput.begin(target<0 ? "添加文字标注" : "编辑文字标注",item ? item.text : "",160,false)
    }
    UiPhotoTextInput {
        id:textInput; transientParent:editor
        onCanceled:editor.pendingText=null
        onAccepted:value=>{
            const action=editor.pendingText
            editor.pendingText=null
            if (!action || editor.saving) return
            if (action.target>=0) {
                if (editor.selectedShape && editor.selectedShape.id===action.target && editor.selectedShape.text!==value)
                    editor.addEdit({tool:"edit",target:action.target,text:value})
            } else {
                const index=editor.marks.length
                const anchor=drawing.placeLabel(action.point,value,action.size)
                editor.addEdit({tool:"text",points:[anchor],color:action.color,fontSize:action.size,text:value})
                editor.selectTool("browse"); drawing.selected=index
            }
        }
    }
    onClosing: event=>{event.accepted=false; park()}
    Shortcut { sequences:[StandardKey.Undo]; enabled:editor.visible && !editor.passive && !editor.confirmingDiscard; onActivated:editor.undo() }
    ColumnLayout {
        anchors.fill:parent; spacing:0
        Rectangle {
            Layout.fillWidth:true; implicitHeight:38; visible:editor.passive; color:"#26332e"
            Label {
                anchors.left:parent.left; anchors.leftMargin:14; anchors.right:hideButton.left
                anchors.verticalCenter:parent.verticalCenter; elide:Text.ElideRight
                text:editor.title; textFormat:Text.PlainText; color:"#e7d8ad"; font.bold:true
            }
            MouseArea { anchors.fill:parent; anchors.rightMargin:48; onPressed:editor.startSystemMove() }
            UiIconButton {
                id:hideButton; objectName:"photoTitleHide"; anchors.right:parent.right; anchors.rightMargin:4
                anchors.verticalCenter:parent.verticalCenter; buttonSize:30; symbol:"close"; hint:"收起，保留草稿"
                enabled:!editor.saving; focusPolicy:Qt.NoFocus; onClicked:editor.park()
            }
        }
        ColumnLayout {
            Layout.fillWidth:true; Layout.leftMargin:10; Layout.rightMargin:10; Layout.topMargin:8; Layout.bottomMargin:7; spacing:6
            enabled:!editor.saving && !editor.confirmingDiscard && !textInput.visible
            RowLayout {
                Layout.fillWidth:true; spacing:4
                Repeater {
                    model:[
                        {id:"browse",name:"浏览",symbol:"pan",hint:"选择、移动标记，拖动箭头端点调整方向"},
                        {id:"arrow",name:"箭头",symbol:"arrow",hint:"从箭尾拖向要指出的位置"},
                        {id:"rect",name:"矩形",symbol:"rect",hint:"拖动框出矩形区域"},
                        {id:"ellipse",name:"椭圆",symbol:"ellipse",hint:"拖动圈出位置"},
                        {id:"pen",name:"画笔",symbol:"pen",hint:"按住左键自由绘制"},
                        {id:"text",name:"文字",symbol:"text",hint:"点击照片放置文字"},
                        {id:"crop",name:"裁剪",symbol:"crop",hint:"调整选框，应用后保留框内画面"}
                    ]
                    delegate:UiButton {
                        required property var modelData
                        objectName:"photoMode_"+modelData.id
                        text:editor.width<610 ? "" : modelData.name; symbol:modelData.symbol; hint:modelData.name+" · "+modelData.hint
                        padding:5; focusPolicy:Qt.NoFocus; checked:editor.mode===modelData.id
                        onClicked:editor.selectTool(modelData.id)
                    }
                }
                Item { Layout.fillWidth:true }
                UiIconButton {
                    objectName:"photoUndo"; symbol:"undo"; hint:"撤销上一步"
                    enabled:editor.marks.length>0 && editor.mode!=="crop"; focusPolicy:Qt.NoFocus; onClicked:editor.undo()
                }
                UiIconButton { symbol:"fit"; hint:"图片适应窗口"; focusPolicy:Qt.NoFocus; onClicked:drawing.fit() }
            }
            RowLayout {
                Layout.fillWidth:true; visible:editor.mode!=="crop"
                UiPhotoPalette {
                    id:paletteBar; Layout.fillWidth:true; features:editor.features
                    editingSelection:!!editor.selectedShape
                    textMode:editor.mode==="text" || editor.textSelected
                    selectedFontSize:editor.textSelected ? editor.selectedShape.fontSize : editor.preferredFontSize
                    selectedColor:editor.selectedShape ? editor.selectedShape.color : preferences.color
                    selectedWidth:editor.selectedShape ? editor.selectedShape.width : preferences.width
                    onColorPicked:value=>{if (editor.selectedShape) drawing.restyle(value,editor.selectedShape.width)}
                    onWidthPicked:value=>{if (editor.selectedShape) drawing.restyle(editor.selectedShape.color,value)}
                    onFontSizePicked:value=>{
                        if (!editor.textSelected) editor.preferredFontSize=value
                        else if (editor.selectedShape.fontSize!==value)
                            editor.addEdit({tool:"edit",target:editor.selectedShape.id,fontSize:value})
                    }
                }
            }
            RowLayout {
                Layout.fillWidth:true; visible:editor.mode==="crop"; spacing:5
                UiButton {
                    objectName:"photoNewCrop"; text:"重新框选"; hint:"在图上拖出一个新的裁剪范围"
                    symbol:"crop"; checked:drawing.redrawCrop; focusPolicy:Qt.NoFocus; onClicked:drawing.redrawCrop=true
                }
                Item { Layout.fillWidth:true }
                UiButton {
                    objectName:"photoCancelCrop"; text:"取消裁剪"; focusPolicy:Qt.NoFocus
                    onClicked:editor.selectTool(editor.previousMode)
                }
                UiButton {
                    objectName:"photoApplyCrop"; text:"应用裁剪"; symbol:"check"; checked:true
                    enabled:drawing.ready && editor.marks.length<256; focusPolicy:Qt.NoFocus
                    onClicked:{ drawing.applyCrop(); editor.selectTool(editor.previousMode) }
                }
            }
        }
        UiPhotoCanvas {
            id:drawing; Layout.fillWidth:true; Layout.fillHeight:true
            source:editor.photoSource; operations:editor.marks; tool:editor.mode
            ink:paletteBar.preferences.color; thickness:paletteBar.preferences.width
            enabled:!editor.saving && !editor.confirmingDiscard && !textInput.visible
            onCompleted:op=>editor.addEdit(op)
            onTextRequested:(position,target)=>editor.inputText(position,target)
            Label {
                anchors.centerIn:parent; visible:!drawing.ready
                text:drawing.failed ? "无法打开这张图片" : "正在载入图片…"; color:"#bed0c3"
            }
        }
        GridLayout {
            columns:editor.width<740 ? 1 : 2; Layout.fillWidth:true; Layout.leftMargin:8; Layout.rightMargin:8; Layout.topMargin:6
            columnSpacing:12; rowSpacing:3
            RowLayout {
                spacing:5
                UiCheckBox {
                    objectName:"photoBottomCrop"; text:"裁掉底部信息"
                    checked:!!editor.bottomCrop.checked
                    nextCheckState:()=>checkState
                    hint:editor.bottomCrop.note || "按原图高度裁掉底部 2.5%，可随时撤销"
                    enabled:editor.canSave && !!editor.bottomCrop.operation.tool && editor.marks.length<256
                    focusPolicy:Qt.NoFocus; onClicked:editor.addEdit(editor.bottomCrop.operation)
                }
                UiButton {
                    objectName:"photoRetake"; text:"重新截图"; symbol:"refresh"; visible:editor.gameScreenshot
                    hint:"用下一张游戏截图替换当前草稿"; enabled:!editor.saving && !textInput.visible
                    focusPolicy:Qt.NoFocus; onClicked:editor.retakeRequested()
                }
                UiButton {
                    objectName:"photoEditText"; text:"编辑文字"; symbol:"text"; visible:editor.textSelected
                    enabled:editor.canSave; focusPolicy:Qt.NoFocus
                    onClicked:editor.inputText(editor.selectedShape.points[0],editor.selectedShape.id)
                }
            }
            Label {
                objectName:"photoPrivacyHint"; Layout.fillWidth:true; wrapMode:Text.Wrap; color:"#b5c5ba"
                text:(editor.bottomCrop.note ? editor.bottomCrop.note+"\n" : "")+"本功能仅供参考。分享前请检查预览，确认需要隐藏的信息已裁掉。"
            }
        }
        RowLayout {
            Layout.fillWidth:true; Layout.margins:8; spacing:6
            UiButton {
                objectName:"photoCircle"; text:"正圆"; visible:editor.mode==="ellipse"
                hint:"拖出正圆"; symbol:"circle"; focusPolicy:Qt.NoFocus
                checked:drawing.circle; onClicked:drawing.circle=!drawing.circle
            }
            Label {
                Layout.fillWidth:true; color:editor.errorMessage ? "#ffb09b" : "#b5c5ba"
                text:editor.errorMessage || (editor.saving ? "正在保存实景图…" : editor.marks.length>=256 ? "已达编辑步数上限，可撤销或保存"
                      : editor.textSelected ? "拖动移动文字，双击编辑内容"
                      : editor.mode==="browse" ? "点击选择标记，拖动移动；选中箭头可拖动端点"
                      : editor.mode==="crop" ? "拖动边角调整范围，拖动框内移动，满意后应用裁剪"
                      : editor.mode==="text" ? "点击照片放置文字" : editor.mode==="arrow" ? "从箭尾拖向目标位置" : editor.mode==="pen" ? "按住左键绘制" : "拖动标出范围")
                textFormat:Text.PlainText; wrapMode:Text.Wrap; maximumLineCount:3; elide:Text.ElideRight
            }
            UiIconButton {
                objectName:"photoDiscard"; symbol:"trash"; hint:"丢弃这份草稿"
                focusPolicy:Qt.NoFocus; enabled:!editor.saving
                onClicked:editor.confirmingDiscard=true
            }
            UiButton { objectName:"photoPark"; text:"收起"; hint:"收起编辑器并保留草稿"; enabled:!editor.saving; focusPolicy:Qt.NoFocus; onClicked:editor.park() }
            UiButton {
                objectName:"photoSaveContinue"; text:"保存并继续截图"; visible:editor.gameScreenshot
                enabled:editor.canSave; focusPolicy:Qt.NoFocus
                onClicked:editor.saveAndContinueRequested(editor.marks)
            }
            UiButton {
                objectName:"photoSave"; text:editor.saving ? "保存中…" : "保存此图"; symbol:"check"
                hint:editor.marks.length ? "保存当前效果" : "直接保存原图"
                checked:true; enabled:editor.canSave
                focusPolicy:Qt.NoFocus; onClicked:editor.saveRequested(editor.marks)
            }
        }
    }
    Rectangle {
        anchors.fill:parent; z:5; visible:editor.confirmingDiscard; color:"#990a100f"
        MouseArea { anchors.fill:parent; acceptedButtons:Qt.AllButtons; onWheel:wheel=>wheel.accepted=true }
        Rectangle {
            anchors.centerIn:parent; width:Math.min(354,parent.width-32); height:dialogBox.implicitHeight+32
            radius:12; color:"#25352e"; border.color:"#526358"
            ColumnLayout {
                id:dialogBox; anchors.fill:parent; anchors.margins:16; spacing:12
                Label { text:"丢弃这份实景图草稿？"; color:"#eee1bd"; font.bold:true }
                Label { text:"此次选择的图片和未保存的编辑将一起从草稿中移除。"; color:"#cad8cc"; Layout.fillWidth:true; wrapMode:Text.Wrap }
                RowLayout {
                    Layout.alignment:Qt.AlignRight
                    UiButton { text:"继续编辑"; focusPolicy:Qt.NoFocus; onClicked:editor.confirmingDiscard=false }
                    UiButton {
                        objectName:"photoConfirmDiscard"; text:"丢弃草稿"; symbol:"trash"; focusPolicy:Qt.NoFocus
                        onClicked:{ editor.confirmingDiscard=false; editor.discardRequested() }
                    }
                }
            }
        }
    }
}
