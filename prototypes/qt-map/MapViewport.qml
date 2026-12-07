pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.VectorImage
import QtQuick.Shapes
import Tarkov.Render 1.0

Item {
    id: view
    required property var scene
    property bool compact: false
    property var team: null
    property var features: null
    property string tool: team ? team.tool : "pan"
    property string brushColor: "#ffcf66"
    property int brushWidth: 3
    property var pendingStroke: []
    property bool painting: false
    function cancelStroke() { painting=false; pendingStroke=[] }
    onToolChanged: cancelStroke()
    Connections { target: view.team; function onClearOccurred() { view.cancelStroke() } }
    function brushPoint(x,y) { return {x:(x-offsetX)/viewScale,y:(y-offsetY)/viewScale,sx:x,sy:y} }
    property var livePosition: ({valid: false, demo: true})
    property bool followEnabled: true
    property bool showMarkers: true
    property var points: scene.points
    property bool showNames: false
    property real markerSize: 30
    property real playerSize: 15
    property real playerOpacity: 0.65
    property real zoom: 1
    property real panX: 0
    property real panY: 0
    property real dragStartX: 0
    property real dragStartY: 0
    property string selectedId: ""
    property int vectorStatus: vector.status
    property bool mapReady: scene.rasterUrl ? raster.status===Image.Ready : vector.status===VectorImage.Ready
    // HUD resizing changes the field of view, never the map's units per pixel.
    property real baseScale: Math.min((compact ? 298 : width) / scene.width, (compact ? 298 : height) / scene.height)
    property real viewScale: baseScale * zoom
    property real offsetX: (width - scene.width * viewScale) / 2 + panX
    property real offsetY: (height - scene.height * viewScale) / 2 + panY
    signal pointSelected(string name)
    signal pointHovered(string ident, real gx, real gy)
    signal pointLeft()
    signal pointPressed(string ident, real gx, real gy)
    signal pointGallery(string ident)
    signal contextRequested(real mx, real my, real px, real py, string ident)
    signal interactionStarted()
    signal windowMoveStarted()
    signal windowMoveRequested(real dx, real dy)
    clip: true
    function benchmarkStep(t) {
        zoom = (compact ? 6 : 3.0) + Math.sin(t * Math.PI * 4) * (compact ? 2.5 : 1.4)
        panX = (scene.width / 2 - scene.focusX) * viewScale + Math.sin(t * Math.PI * 6) * (compact ? 40 : 170)
        panY = (scene.height / 2 - scene.focusY) * viewScale + Math.cos(t * Math.PI * 4) * (compact ? 30 : 100)
    }
    function centerPlayer() {
        if (!livePosition.valid) return
        panX = (scene.width / 2 - livePosition.mx) * viewScale
        panY = (scene.height / 2 - livePosition.my) * viewScale
    }
    onLivePositionChanged: if (compact || followEnabled) centerPlayer()
    function allMap() { zoom = 1; panX = 0; panY = 0 }
    function focusCase() {
        zoom = compact ? 6 : 2.2
        panX = (scene.width / 2 - scene.focusX) * viewScale
        panY = (scene.height / 2 - scene.focusY) * viewScale
    }
    function zoomAt(x, y, factor) {
        const old = viewScale
        const mx = (x - offsetX) / old
        const my = (y - offsetY) / old
        zoom = Math.max(0.5, Math.min(24, zoom * factor))
        panX = x - mx * viewScale - (width - scene.width * viewScale) / 2
        panY = y - my * viewScale - (height - scene.height * viewScale) / 2
    }
    Rectangle { anchors.fill: parent; color: view.compact ? "#101a1c" : "#293732" }
    Item {
        id: camera
        x: view.offsetX; y: view.offsetY
        width: view.scene.width; height: view.scene.height
        scale: view.viewScale
        transformOrigin: Item.TopLeft
        VectorImage {
            id: vector
            objectName: "vectorMap"
            anchors.fill: parent
            visible: !view.scene.rasterUrl
            source: view.scene.svgUrl
            preferredRendererType: VectorImage.CurveRenderer
            asynchronous: true
            retainWhileLoading: true
        }
        Image {
            id: raster
            objectName: "rasterMap"
            anchors.fill: parent
            visible: !!view.scene.rasterUrl
            source: view.scene.rasterUrl || ""
            fillMode: Image.Stretch
            asynchronous: true
        }
        Shape {
            anchors.fill: parent
            visible: view.painting && view.pendingStroke.length>1
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
                fillColor: "transparent"; strokeColor: view.brushColor; strokeWidth: view.brushWidth; cosmeticStroke: true
                capStyle: ShapePath.RoundCap; joinStyle: ShapePath.RoundJoin
                PathPolyline { path: view.pendingStroke.map(p => Qt.point(p.x,p.y)) }
            }
        }
    }
    MapOverlay {
        id: overlay; objectName: "mapOverlay"
        anchors.fill: parent
        points: view.points; plans: view.team ? view.team.plans : []; peers: view.team ? view.team.peers : []
        target: view.features ? view.features.navigation : ({}); trail: view.features ? view.features.trail : []
        scene: view.scene; position: view.livePosition
        viewScale: view.viewScale; offsetX: view.offsetX; offsetY: view.offsetY
        showMarkers: view.showMarkers; showNames: view.showNames; selectedId: view.selectedId; compact: view.compact
        markerSize: view.markerSize; playerSize: view.playerSize; playerOpacity: view.playerOpacity
    }
    Image {
        objectName: "mapOverlayFrame"
        width: overlay.frameSize.width
        height: overlay.frameSize.height
        source: overlay.imageUrl
        cache: false; asynchronous: false; smooth: false
    }
    Text { anchors.top: parent.top; anchors.right: parent.right; anchors.margins: 8; visible: overlay.preparingHand; text: "共享画线准备中…"; color: "#dccda5"; style: Text.Outline; styleColor: "#132021"; font.pixelSize: 11 }
    Text { anchors.right: parent.right; anchors.bottom: parent.bottom; anchors.margins: 8; visible: !view.compact && overlay.groupedNodes>0; text: "密集编号合并为首序号 + 数量，放大展开"; color: "#d7cdad"; style: Text.Outline; styleColor: "#132021"; font.pixelSize: 11 }
    MouseArea {
        id: pointer
        objectName: "mapPointer"
        anchors.fill: parent; enabled: view.tool==='pan'; acceptedButtons: Qt.LeftButton | Qt.RightButton; hoverEnabled: true
        property string hoverId: ""
        property point moveOrigin: Qt.point(0,0)
        property bool windowDragged: false
        property bool hoverBlocked: false
        property bool gestureDragged: false
        function clearHover() { if (hoverId) view.pointLeft(); hoverId="" }
        function beginInteraction() { hoverBlocked=true; clearHover() }
        cursorShape: view.compact ? (pressed ? Qt.ClosedHandCursor : hoverId ? Qt.PointingHandCursor : Qt.OpenHandCursor) : Qt.ArrowCursor
        function refreshHover() {
            if (pressed || mapDrag.active || hoverBlocked || view.painting || view.tool!=="pan") { clearHover(); return }
            const hit=containsMouse ? overlay.hit(mouseX,mouseY) : ({})
            if ((hit.id || "")===hoverId) return
            if (hoverId) view.pointLeft()
            hoverId=hit.id || ""
            if (hoverId) { const p=mapToGlobal(hit.sx,hit.sy);view.pointHovered(hoverId,p.x,p.y) }
        }
        onPressed: function(mouse) {
            windowDragged=false; gestureDragged=false; beginInteraction()
            if (view.compact && mouse.button===Qt.LeftButton) { moveOrigin=mapToGlobal(mouse.x,mouse.y); view.windowMoveStarted() }
        }
        onPositionChanged: function(mouse) {
            if (view.compact && pressed && (pressedButtons & Qt.LeftButton)) {
                const p=mapToGlobal(mouse.x,mouse.y);const dx=p.x-moveOrigin.x;const dy=p.y-moveOrigin.y
                if (windowDragged || Math.hypot(dx,dy)>=Qt.styleHints.startDragDistance) {
                    if (!windowDragged) { gestureDragged=true; view.interactionStarted() }
                    windowDragged=true;view.windowMoveRequested(dx,dy);return
                }
            }
            if (!pressed && !mapDrag.active) { hoverBlocked=false; refreshHover() }
        }
        onCanceled: beginInteraction()
        onExited: { if (hoverId) view.pointLeft(); hoverId="" }
        onClicked: function(mouse) { if (windowDragged || gestureDragged) return; if (mouse.button===Qt.RightButton) { if (!view.compact && view.features) { const p=view.brushPoint(mouse.x,mouse.y);const hit=overlay.hit(mouse.x,mouse.y);view.contextRequested(p.x,p.y,mouse.x,mouse.y,hit.id || '') }; return }; const hit=overlay.hit(mouse.x,mouse.y);if (hit.id) { const p=mapToGlobal(hit.sx,hit.sy);view.pointSelected(hit.name);view.pointPressed(hit.id,p.x,p.y) } }
        onDoubleClicked: function(mouse) { if (windowDragged || gestureDragged) return; const hit=overlay.hit(mouse.x,mouse.y);if (hit.id) view.pointGallery(hit.id) }
    }
    Connections { target: overlay; function onImageChanged() { Qt.callLater(pointer.refreshHover) } }
    DragHandler {
        id: mapDrag
        objectName: "mapDrag"
        enabled: view.compact || view.tool==='pan'
        target: null
        acceptedButtons: view.compact ? Qt.RightButton : Qt.LeftButton
        onActiveChanged: if (active) { pointer.gestureDragged=true; pointer.beginInteraction(); view.interactionStarted(); if (!view.compact) view.followEnabled = false; view.dragStartX = view.panX; view.dragStartY = view.panY }
        onActiveTranslationChanged: {
            if (active) { view.panX = view.dragStartX + activeTranslation.x; view.panY = view.dragStartY + activeTranslation.y }
        }
    }
    MouseArea {
        objectName: "planningInput"
        anchors.fill: parent
        enabled: view.tool!=='pan' && view.team!==null
        acceptedButtons: Qt.LeftButton
        cursorShape: view.tool==='paint' ? Qt.CrossCursor : Qt.PointingHandCursor
        onPressed: function(mouse) {
            if (view.compact && Math.hypot(mouse.x-width/2,mouse.y-height/2)>Math.min(width,height)/2-8) { mouse.accepted=false; return }
            view.followEnabled=false
            if (view.tool==='paint') { view.painting=true; view.pendingStroke=[view.brushPoint(mouse.x,mouse.y)] }
        }
        onPositionChanged: function(mouse) {
            if (!view.painting) return
            let p=view.pendingStroke.slice();let last=p[p.length-1]
            if (Math.hypot(last.sx-mouse.x,last.sy-mouse.y)<1.5) return
            p.push(view.brushPoint(mouse.x,mouse.y))
            if (p.length>512) p=p.filter((v,i) => i===0 || i===p.length-1 || i%2===0)
            view.pendingStroke=p
        }
        onReleased: function(mouse) {
            if (view.tool==='route') { const p=view.brushPoint(mouse.x,mouse.y); view.team.addRoute(p.x,p.y) }
            if (view.painting) {
                let p=view.pendingStroke.slice();p.push(view.brushPoint(mouse.x,mouse.y));view.team.addStroke(p,view.brushColor,view.brushWidth);view.cancelStroke()
            }
        }
        onCanceled: view.cancelStroke()
    }
    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.NoButton
        onWheel: function(wheel) { view.zoomAt(view.compact ? width/2 : wheel.x, view.compact ? height/2 : wheel.y, wheel.angleDelta.y > 0 ? 1.15 : 1 / 1.15); wheel.accepted = true }
    }
    onOffsetXChanged: Qt.callLater(pointer.refreshHover)
    onOffsetYChanged: Qt.callLater(pointer.refreshHover)
    onViewScaleChanged: Qt.callLater(pointer.refreshHover)
    onSceneChanged: Qt.callLater(function() {
        cancelStroke()
        if (scene.imported) allMap()
        else { focusCase(); if (compact || followEnabled) centerPlayer() }
    })
    Component.onCompleted: Qt.callLater(function() { if (scene.imported) allMap(); else focusCase() })
}
