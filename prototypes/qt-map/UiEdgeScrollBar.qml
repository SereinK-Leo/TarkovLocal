import QtQuick
UiScrollBar {
    required property var view
    objectName: "edgeListScrollBar"
    // A window-level sibling avoids both list clipping and layout participation.
    parent: view.Window.contentItem
    x: { const geometry=view.x+view.width; return parent ? view.mapToItem(parent,view.width+1,0).x : 0 }
    y: { const geometry=view.y+view.height; return parent ? view.mapToItem(parent,0,0).y : 0 }
    height: view.height
    visible: view.visible && size<1
}
