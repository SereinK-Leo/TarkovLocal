import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
UiButton {
 id: c
 symbol: "locate"
 property alias tooltipSuppressed: c.tipSuppressed
 property real buttonSize: 36
 implicitWidth: buttonSize; implicitHeight: buttonSize; padding: 7
 horizontalPadding: padding; verticalPadding: padding
 leftPadding: padding; rightPadding: padding; topPadding: padding; bottomPadding: padding
 Layout.minimumWidth: buttonSize; Layout.maximumWidth: buttonSize; Layout.preferredWidth: buttonSize
 Layout.minimumHeight: buttonSize; Layout.maximumHeight: buttonSize; Layout.preferredHeight: buttonSize
 contentItem: UiGlyph { symbol: c.symbol; color: !c.enabled ? "#8c9b91" : c.checked ? "#fff0bc" : "#e4e9dd" }
}
