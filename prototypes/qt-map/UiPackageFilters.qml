pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: tools
    required property var backend
    readonly property var state: backend.state
    implicitWidth: buttons.implicitWidth
    implicitHeight: buttons.implicitHeight

    RowLayout {
        id: buttons
        anchors.fill: parent
        UiButton { objectName: "packageCategoryPlans"; text: "自定义"; Layout.fillWidth: true; onClicked: plans.open() }
        UiButton { objectName: "packageLootLists"; text: "搜刮清单"; checkable: true; checked: tools.state.enabled; Layout.fillWidth: true; onClicked: loot.open() }
    }

    Dialog {
        id: plans
        anchors.centerIn: Overlay.overlay
        title: "自定义类别方案"
        width: 440
        modal: true
        standardButtons: Dialog.Close
        contentItem: ColumnLayout {
            UiComboBox {
                id: planPicker
                Layout.fillWidth: true
                model: tools.state.plans
                currentIndex: Math.max(0, model.indexOf(tools.state.plan))
            }
            RowLayout {
                UiButton { text: "应用"; enabled: planPicker.count>0; onClicked: tools.backend.categoryPlan("apply",planPicker.currentText,"") }
                UiButton { text: "保存当前筛选"; enabled: planPicker.count>0; onClicked: tools.backend.categoryPlan("update",planPicker.currentText,"") }
                UiButton { text: "删除"; enabled: planPicker.count>0; onClicked: tools.backend.categoryPlan("delete",planPicker.currentText,"") }
            }
            UiTextField { id: planName; placeholderText: "方案名称"; Layout.fillWidth: true; maximumLength: 80 }
            RowLayout {
                UiButton { text: "保存为新方案"; enabled: !!planName.text.trim(); onClicked: { if (tools.backend.categoryPlan("create","",planName.text)) planName.clear() } }
                UiButton { text: "重命名所选"; enabled: !!planName.text.trim() && planPicker.count>0; onClicked: { if (tools.backend.categoryPlan("rename",planPicker.currentText,planName.text)) planName.clear() } }
            }
            Label { text: tools.state.message; visible: !!text; Layout.fillWidth: true; wrapMode: Text.Wrap }
        }
    }

    Dialog {
        id: loot
        anchors.centerIn: Overlay.overlay
        title: "搜刮清单"
        width: 460
        modal: true
        standardButtons: Dialog.Close
        property var results: []
        contentItem: ColumnLayout {
            UiComboBox {
                Layout.fillWidth: true
                model: tools.state.lists
                currentIndex: model.indexOf(tools.state.selected)
                onActivated: tools.backend.lootList("select",currentText,"")
            }
            UiTextField { id: listName; Layout.fillWidth: true; placeholderText: "清单名称"; maximumLength: 80 }
            RowLayout {
                UiButton { text: "新建"; enabled: !!listName.text.trim(); onClicked: { if (tools.backend.lootList("create","",listName.text)) listName.clear() } }
                UiButton { text: "重命名"; enabled: !!listName.text.trim() && !!tools.state.selected; onClicked: { if (tools.backend.lootList("rename",tools.state.selected,listName.text)) listName.clear() } }
                UiButton { text: "删除"; enabled: !!tools.state.selected; onClicked: tools.backend.lootList("delete",tools.state.selected,"") }
            }
            UiCheckBox { text: "地图仅显示清单命中的点位"; enabled: !!tools.state.selected; checked: tools.state.enabled; onToggled: tools.backend.setEnabled(checked) }
            RowLayout {
                Label { text: "组合图标" }
                Repeater {
                    model: tools.state.icons
                    UiButton {
                        required property var modelData
                        text: modelData.name; icon.source: modelData.source; icon.color: "transparent"
                        checkable: true; checked: tools.state.icon===modelData.id; enabled: !!tools.state.selected
                        onClicked: tools.backend.setIcon(modelData.id)
                    }
                }
            }
            UiTextField {
                id: search
                Layout.fillWidth: true; placeholderText: "搜索包内物品"; enabled: !!tools.state.selected
                onTextChanged: loot.results=tools.backend.searchItems(text)
            }
            UiScrollView {
                Layout.fillWidth: true; Layout.preferredHeight: 175
                ColumnLayout {
                    Repeater {
                        model: search.text.trim() ? loot.results : tools.state.items
                        UiCheckBox {
                            required property var modelData
                            text: modelData.name
                            checked: tools.state.items.some(row=>row.id===modelData.id)
                            onToggled: tools.backend.toggleItem(modelData.id)
                        }
                    }
                }
            }
            Label { text: tools.state.message; visible: !!text; Layout.fillWidth: true; wrapMode: Text.Wrap }
        }
    }
}
