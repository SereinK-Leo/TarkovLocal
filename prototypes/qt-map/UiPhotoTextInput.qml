pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: dialog
    objectName:"photoTextInputWindow"
    flags: Qt.Tool | Qt.WindowTitleHint | Qt.WindowCloseButtonHint | Qt.WindowStaysOnTopHint
    visible:false; color:"#202c27"; modality:Qt.NonModal
    width:Math.min(420,Screen.desktopAvailableWidth); height:205
    minimumWidth:Math.min(310,Screen.desktopAvailableWidth); minimumHeight:184
    property int maxCharacters:160
    property bool allowEmpty:false
    property string helpText:""
    readonly property string normalizedText: field.text.replace(/\r\n?/g,"\n").replace(/\t/g," ").trim()
    readonly property int characterCount:Array.from(normalizedText).length
    readonly property bool valid:characterCount<=maxCharacters && (allowEmpty || characterCount>0)
    signal accepted(string value)
    signal canceled()
    function begin(windowTitle,initialText,maxChars,permitEmpty) {
        title=windowTitle; maxCharacters=maxChars===undefined ? 160 : maxChars; allowEmpty=!!permitEmpty
        field.text=initialText || ""; field.cursorPosition=field.length
        if (transientParent && transientParent.visible) {
            x=transientParent.x+Math.round((transientParent.width-width)/2)
            y=transientParent.y+Math.max(0,Math.round((transientParent.height-height)/2))
        }
        show(); raise(); requestActivate(); field.forceActiveFocus()
    }
    function dismiss() { if (visible) { Qt.inputMethod.hide(); hide() } }
    function cancel() { dismiss(); canceled() }
    function confirm() {
        Qt.inputMethod.commit()
        if (!valid) return
        const value=normalizedText
        dismiss(); accepted(value)
    }
    onClosing:event=>{event.accepted=false; cancel()}
    Shortcut { sequence:"Escape"; enabled:dialog.visible && !field.inputMethodComposing; onActivated:dialog.cancel() }
    Shortcut { sequence:"Ctrl+Return"; enabled:dialog.visible && !field.inputMethodComposing; onActivated:dialog.confirm() }
    ColumnLayout {
        anchors.fill:parent; anchors.margins:12; spacing:9
        ScrollView {
            Layout.fillWidth:true; Layout.fillHeight:true
            UiTextArea {
                id:field; objectName:"photoInputField"; wrapMode:TextEdit.Wrap
                placeholderText:"输入文字"; selectByMouse:true
            }
        }
        Label { visible:dialog.helpText.length>0; text:dialog.helpText; color:"#b8c6b9"; wrapMode:Text.Wrap; Layout.fillWidth:true }
        RowLayout {
            Layout.fillWidth:true; spacing:8
            Label { Layout.fillWidth:true; color:dialog.characterCount>dialog.maxCharacters ? "#ffb194" : "#aebeb1"; text:dialog.characterCount+" / "+dialog.maxCharacters }
            UiButton { objectName:"photoInputCancel"; text:"取消"; onClicked:dialog.cancel() }
            UiButton { objectName:"photoInputAccept"; text:"完成"; symbol:"check"; checked:true; enabled:dialog.valid || field.inputMethodComposing; onClicked:dialog.confirm() }
        }
    }
}
