pragma ComponentBehavior: Bound
import QtQuick

Item {
    id: view
    objectName: "photoCanvas"
    required property url source
    required property var operations
    required property string tool
    required property string ink
    required property int thickness
    signal completed(var operation)
    signal textRequested(var position, int target)
    readonly property bool ready: picture.status === Image.Ready
    readonly property bool failed: picture.status === Image.Error
    property int selected: -1
    property var shapes: []
    property var crop: [0, 0, 1, 1]
    property var cropBox: null
    property var startingBox: null
    property string cropGrip: ""
    property bool redrawCrop: false
    property bool circle: false
    property var draft: null
    property var origin: null
    property var originalPoints: null
    property int endpoint: -1
    property bool panning: false
    property real zoom: 1
    property real panX: 0
    property real panY: 0
    property real startPanX: 0
    property real startPanY: 0

    readonly property real imageAspect: picture.implicitWidth / Math.max(1, picture.implicitHeight)
    readonly property real cropW: crop[2] - crop[0]
    readonly property real cropH: crop[3] - crop[1]
    readonly property real frameW: Math.min(width, height * imageAspect * cropW / cropH) * zoom
    readonly property real frameH: frameW / Math.max(.000001, imageAspect * cropW / cropH)
    readonly property real wholeW: frameW / cropW
    readonly property real wholeH: frameH / cropH
    readonly property real frameX: (width - frameW) / 2 + panX
    readonly property real frameY: (height - frameH) / 2 + panY
    clip: true

    onOperationsChanged: rebuild()
    onToolChanged: {
        abortDrag()
        if (tool !== "browse") selected = -1
        if (tool === "crop") initializeCrop(); else cropBox = null
    }
    onCropBoxChanged: inkLayer.requestPaint()
    onSelectedChanged: inkLayer.requestPaint()
    onWholeWChanged: inkLayer.requestPaint()
    onWholeHChanged: inkLayer.requestPaint()
    onReadyChanged: inkLayer.requestPaint()

    function fit() { zoom = 1; panX = 0; panY = 0 }
    function reset() { selected = -1; abortDrag(); fit() }
    function abortDrag() {
        origin = null; draft = null; originalPoints = null; endpoint = -1; panning = false
        startingBox=null; cropGrip=""
        inkLayer.requestPaint()
    }
    function rebuild() {
        const history = operations || []
        const items = []
        const indexed = {}
        let bounds = [0, 0, 1, 1]
        for (let i = 0; i < history.length; ++i) {
            const op = history[i]
            if (op.tool === "crop" || op.tool === "restoreBottom") {
                bounds = [op.points[0][0], op.points[0][1], op.points[1][0], op.points[1][1]]
            } else if (op.tool === "edit") {
                const item = indexed[op.target]
                if (item) {
                    if (op.points) item.points = op.points
                    if (op.color) item.color = op.color
                    if (op.width) item.width = op.width
                    if (op.text !== undefined) item.text = op.text
                    if (op.fontSize !== undefined) item.fontSize = op.fontSize
                }
            } else {
                const item = { id: i, tool: op.tool, color: op.color, width: op.width || 3, points: op.points,
                               text: op.text, fontSize: op.fontSize }
                items.push(item); indexed[i] = item
            }
        }
        shapes = items
        if (!indexed[selected]) selected = -1
        if (crop.toString() !== bounds.toString()) { crop = bounds; fit(); if (tool === "crop") initializeCrop() }
        inkLayer.requestPaint()
    }
    function restyle(color, lineWidth) {
        if (selected < 0 || tool !== "browse") return
        const shape = selectedShape()
        if (shape && (color !== shape.color || lineWidth !== shape.width))
            completed({tool:"edit", target:selected, color:color, width:lineWidth})
    }
    function selectedShape() {
        for (const shape of shapes) if (shape.id === selected) return shape
        return null
    }
    function clamp(value, low, high) { return Math.max(low, Math.min(high, value)) }
    function sourcePoint(x, y) {
        return [clamp(crop[0] + (x-frameX)/wholeW, crop[0], crop[2]),
                clamp(crop[1] + (y-frameY)/wholeH, crop[1], crop[3])]
    }
    function screenPoint(point) { return [(point[0]-crop[0])*wholeW, (point[1]-crop[1])*wholeH] }
    function distance(a, b) { return Math.hypot(a[0]-b[0], a[1]-b[1]) }
    function segmentDistance(p, a, b) {
        const dx = b[0]-a[0], dy = b[1]-a[1]
        const t = clamp(((p[0]-a[0])*dx+(p[1]-a[1])*dy)/(dx*dx+dy*dy || 1), 0, 1)
        return distance(p, [a[0]+dx*t,a[1]+dy*t])
    }
    function hit(item, p) {
        const points = item.points.map(screenPoint)
        const a = points[0], b = points[points.length-1]
        const slop = 8 + Math.min(wholeW,wholeH)*.001*item.width
        if (item.tool === "text") {
            const box=textBox(item)
            return p[0]>=a[0]-4 && p[0]<=a[0]+box[0]+4 && p[1]>=a[1]-4 && p[1]<=a[1]+box[1]+4
        }
        if (item.tool === "rect" || item.tool === "ellipse") {
            const dx = Math.abs(a[0]-b[0])/2, dy = Math.abs(a[1]-b[1])/2
            const x = Math.abs(p[0]-(a[0]+b[0])/2), y = Math.abs(p[1]-(a[1]+b[1])/2)
            if (item.tool === "rect") return x <= dx+slop && y <= dy+slop
            return (x/(dx+slop))**2 + (y/(dy+slop))**2 <= 1
        }
        if (points.length === 1) return distance(p,a) <= slop
        for (let i=1; i<points.length; ++i)
            if (segmentDistance(p,points[i-1],points[i]) <= slop) return true
        return false
    }
    function inside(x,y) { return x >= frameX && y >= frameY && x <= frameX+frameW && y <= frameY+frameH }
    function initializeCrop() {
        redrawCrop=false
        cropBox=[crop[0]+cropW*.1,crop[1]+cropH*.1,crop[2]-cropW*.1,crop[3]-cropH*.1]
    }
    function cropHandle(p) {
        if (!cropBox || redrawCrop) return "new"
        const x=(p[0]-cropBox[0])*wholeW, y=(p[1]-cropBox[1])*wholeH
        const w=(cropBox[2]-cropBox[0])*wholeW, h=(cropBox[3]-cropBox[1])*wholeH
        if (x < -9 || x > w+9 || y < -9 || y > h+9) return "new"
        const side = Math.min(Math.abs(x),Math.abs(w-x))<=9 ? (x<w/2 ? "w" : "e") : ""
        const end = Math.min(Math.abs(y),Math.abs(h-y))<=9 ? (y<h/2 ? "n" : "s") : ""
        return end+side || "move"
    }
    function changeCrop(p) {
        const old=startingBox
        if (cropGrip==="new") {
            cropBox=[Math.min(origin[0],p[0]),Math.min(origin[1],p[1]),Math.max(origin[0],p[0]),Math.max(origin[1],p[1])]
        } else if (cropGrip==="move") {
            const dx=clamp(p[0]-origin[0],crop[0]-old[0],crop[2]-old[2])
            const dy=clamp(p[1]-origin[1],crop[1]-old[1],crop[3]-old[3])
            cropBox=[clamp(old[0]+dx,crop[0],crop[2]),clamp(old[1]+dy,crop[1],crop[3]),
                     clamp(old[2]+dx,crop[0],crop[2]),clamp(old[3]+dy,crop[1],crop[3])]
        } else {
            const next=old.slice()
            const minW=Math.min(old[2]-old[0],4/wholeW), minH=Math.min(old[3]-old[1],4/wholeH)
            if (cropGrip.includes("w")) next[0]=Math.min(p[0],old[2]-minW)
            if (cropGrip.includes("e")) next[2]=Math.max(p[0],old[0]+minW)
            if (cropGrip.includes("n")) next[1]=Math.min(p[1],old[3]-minH)
            if (cropGrip.includes("s")) next[3]=Math.max(p[1],old[1]+minH)
            cropBox=next
        }
    }
    function cropCursor(p) {
        const handle=cropHandle(p)
        if (handle==="move") return Qt.SizeAllCursor
        if (handle==="e" || handle==="w") return Qt.SizeHorCursor
        if (handle==="n" || handle==="s") return Qt.SizeVerCursor
        if (handle==="nw" || handle==="se") return Qt.SizeFDiagCursor
        if (handle==="sw" || handle==="ne") return Qt.SizeBDiagCursor
        return Qt.CrossCursor
    }
    function applyCrop() {
        if (!cropBox || !ready) return
        const c=cropBox
        if (c[2]<=c[0] || c[3]<=c[1]) return
        if (crop.toString() !== c.toString()) completed({tool:"crop",preset:"manual",points:[[c[0],c[1]],[c[2],c[3]]]})
    }
    function start(x,y,button) {
        if (!ready) return
        if (button === Qt.MiddleButton) { beginPan(x,y); return }
        if (!inside(x,y)) { selected = -1; return }
        const norm = sourcePoint(x,y)
        if (tool === "crop") {
            origin=norm; startingBox=cropBox; cropGrip=cropHandle(norm); redrawCrop=false
            return
        }
        if (tool === "text") { origin=norm; return }
        if (tool === "browse") {
            const local = screenPoint(norm)
            let item = selectedShape()
            endpoint = -1
            if (item && item.tool === "arrow") {
                for (let i=0; i<2; ++i)
                    if (distance(screenPoint(item.points[i]),local) <= 10) { endpoint=i; break }
            }
            if (endpoint < 0) {
                item = null
                for (let k=shapes.length-1; k>=0; --k)
                    if (hit(shapes[k],local)) { item=shapes[k]; break }
            }
            selected = item ? item.id : -1
            if (!item) { beginPan(x,y); return }
            originalPoints = item.points
            draft = Object.assign({},item)
        } else {
            const points = tool === "pen" ? [norm] : [norm,norm]
            draft = {tool:tool, color:ink, width:thickness, points:points}
        }
        origin = norm
        inkLayer.requestPaint()
    }
    function beginPan(x,y) {
        panning=true; origin=[x,y]; startPanX=panX; startPanY=panY
    }
    function move(x,y) {
        if (!origin) return
        if (panning) {
            panX=clamp(startPanX+x-origin[0],-Math.max(0,(frameW-width)/2),Math.max(0,(frameW-width)/2))
            panY=clamp(startPanY+y-origin[1],-Math.max(0,(frameH-height)/2),Math.max(0,(frameH-height)/2))
            return
        }
        if (tool==="text") return
        const norm=sourcePoint(x,y)
        if (tool==="crop") { changeCrop(norm); return }
        if (tool === "browse") {
            if (endpoint >= 0) {
                const points = originalPoints.slice(); points[endpoint]=norm; draft.points=points
            } else {
                let dx=norm[0]-origin[0], dy=norm[1]-origin[1]
                for (const p of originalPoints) {
                    dx=clamp(dx,-p[0],1-p[0]); dy=clamp(dy,-p[1],1-p[1])
                }
                draft.points=originalPoints.map(p=>[clamp(p[0]+dx,0,1),clamp(p[1]+dy,0,1)])
            }
        } else if (tool === "pen") {
            const points=draft.points
            if (points.length < 4096 && distance(screenPoint(points[points.length-1]),screenPoint(norm)) >= 1)
                points.push(norm)
        } else {
            if (tool==="ellipse" && circle) {
                const dx=(norm[0]-origin[0])*wholeW, dy=(norm[1]-origin[1])*wholeH
                const sx=dx<0 ? -1 : 1, sy=dy<0 ? -1 : 1
                const maxX=(sx<0 ? origin[0]-crop[0] : crop[2]-origin[0])*wholeW
                const maxY=(sy<0 ? origin[1]-crop[1] : crop[3]-origin[1])*wholeH
                const edge=Math.min(Math.max(Math.abs(dx),Math.abs(dy)),maxX,maxY)
                draft.points=[origin,[clamp(origin[0]+sx*edge/wholeW,crop[0],crop[2]),
                                      clamp(origin[1]+sy*edge/wholeH,crop[1],crop[3])]]
            } else draft.points=[origin,norm]
        }
        inkLayer.requestPaint()
    }
    function end(x,y) {
        if (!origin) return
        if (tool==="text" && !panning) {
            const pos=origin
            abortDrag()
            if (inside(x,y)) textRequested(pos,-1)
            return
        }
        move(x,y)
        if (tool==="crop" && cropGrip==="new" && ((cropBox[2]-cropBox[0])*wholeW<4 || (cropBox[3]-cropBox[1])*wholeH<4))
            cropBox=startingBox
        if (draft) {
            if (tool === "browse") {
                if (JSON.stringify(draft.points) !== JSON.stringify(originalPoints))
                    completed({tool:"edit", target:selected, points:draft.points})
            } else {
                const a = draft.points[0], b=draft.points[draft.points.length-1]
                if (tool === "pen" || distance(screenPoint(a),screenPoint(b)) >= 2) {
                    completed(draft)
                }
            }
        }
        abortDrag()
    }
    function zoomAt(x,y,factor) {
        if (!ready || origin) return
        const old=zoom, oldX=panX, oldY=panY
        zoom=clamp(zoom*factor,1,8)
        const delta=zoom/old
        panX=clamp((oldX-(x-width/2))*delta+x-width/2,-Math.max(0,(frameW-width)/2),Math.max(0,(frameW-width)/2))
        panY=clamp((oldY-(y-height/2))*delta+y-height/2,-Math.max(0,(frameH-height)/2),Math.max(0,(frameH-height)/2))
    }
    function labelPixels(item) { return Math.max(1, Math.min(wholeW,wholeH)*item.fontSize/1080) }
    function labelFont(px) { return px.toFixed(2)+"px 'Microsoft YaHei'" }
    function textBox(item) {
        const ctx=inkLayer.getContext("2d"), px=labelPixels(item), lines=item.text.split("\n")
        ctx.save(); ctx.font=labelFont(px)
        let width=0
        for (const line of lines) width=Math.max(width,ctx.measureText(line).width)
        ctx.restore()
        return [width,lines.length*px*1.25]
    }
    function placeLabel(point, value, fontSize) {
        const box=textBox({text:value,fontSize:fontSize})
        return [clamp(point[0],crop[0],Math.max(crop[0],crop[2]-box[0]/wholeW)),
                clamp(point[1],crop[1],Math.max(crop[1],crop[3]-box[1]/wholeH))]
    }
    function drawLabel(ctx,item,anchor) {
        const px=labelPixels(item), lines=item.text.split("\n")
        const color=item.color
        const lightness=.299*parseInt(color.slice(1,3),16)+.587*parseInt(color.slice(3,5),16)+.114*parseInt(color.slice(5,7),16)
        ctx.save(); ctx.font=labelFont(px); ctx.textBaseline="alphabetic"; ctx.textAlign="left"
        ctx.lineWidth=Math.max(1,px*.148); ctx.lineJoin="round"; ctx.strokeStyle=lightness>115 ? "#15201c" : "#f4efdf"
        ctx.fillStyle=color
        for (let i=0;i<lines.length;++i) {
            const baseline=anchor[1]+px+i*px*1.25
            ctx.strokeText(lines[i],anchor[0],baseline); ctx.fillText(lines[i],anchor[0],baseline)
        }
        ctx.restore()
    }
    function drawShape(ctx, shape) {
        const points=shape.points.map(screenPoint), a=points[0], b=points[points.length-1]
        if (shape.tool==="text") { drawLabel(ctx,shape,a); return }
        const sw=Math.max(.5,Math.min(wholeW,wholeH)*shape.width*.002)
        ctx.lineWidth=sw; ctx.strokeStyle=shape.color; ctx.fillStyle=shape.color
        ctx.lineCap="round"; ctx.lineJoin="round"; ctx.beginPath()
        if (shape.tool === "ellipse" || shape.tool === "rect") {
            const x=Math.min(a[0],b[0]), y=Math.min(a[1],b[1]), w=Math.abs(b[0]-a[0]), h=Math.abs(b[1]-a[1])
            if (shape.tool==="rect") ctx.rect(x,y,w,h)
            else ctx.ellipse(x,y,w,h)
        } else if (points.length === 1) {
            ctx.arc(a[0],a[1],sw/2,0,Math.PI*2); ctx.fill(); return
        } else {
            ctx.moveTo(a[0],a[1])
            for (let i=1;i<points.length;++i) ctx.lineTo(points[i][0],points[i][1])
            if (shape.tool === "arrow") {
                const angle=Math.atan2(b[1]-a[1],b[0]-a[0]), head=Math.min(distance(a,b)*.45,sw*5)
                for (const offset of [-Math.PI/6,Math.PI/6]) {
                    ctx.moveTo(b[0],b[1])
                    ctx.lineTo(b[0]-head*Math.cos(angle+offset),b[1]-head*Math.sin(angle+offset))
                }
            }
        }
        ctx.stroke()
    }
    function drawSelection(ctx,item) {
        const points=item.points.map(screenPoint)
        let x1=Infinity, y1=Infinity, x2=-Infinity, y2=-Infinity
        for (const p of points) { x1=Math.min(x1,p[0]); y1=Math.min(y1,p[1]); x2=Math.max(x2,p[0]); y2=Math.max(y2,p[1]) }
        if (item.tool==="text") { const box=textBox(item); x2=x1+box[0]; y2=y1+box[1] }
        ctx.strokeStyle="#fff0bc"; ctx.lineWidth=1; ctx.setLineDash([4,3])
        ctx.strokeRect(x1-4,y1-4,x2-x1+8,y2-y1+8); ctx.setLineDash([])
        if (item.tool === "arrow") {
            ctx.fillStyle="#fff0bc"; ctx.strokeStyle="#28352d"
            for (const p of points) { ctx.beginPath(); ctx.arc(p[0],p[1],4,0,Math.PI*2); ctx.fill(); ctx.stroke() }
        }
    }
    Rectangle { anchors.fill: parent; color: "#101716" }
    Item {
        x: view.frameX; y: view.frameY; width: view.frameW; height: view.frameH; clip: true
        Image {
            id: picture; objectName: "photoEditorImage"
            x: -view.crop[0]*view.wholeW; y: -view.crop[1]*view.wholeH
            width: view.wholeW; height: view.wholeH; source: view.source
            asynchronous: true; autoTransform: true; smooth: true; mipmap: true; cache: false
            sourceSize.width: 2048; sourceSize.height: 2048; fillMode: Image.PreserveAspectFit
        }
    }
    Canvas {
        id: inkLayer; anchors.fill: parent
        onPaint: {
            const ctx=getContext("2d"); ctx.reset()
            if (!view.ready) return
            ctx.save(); ctx.translate(view.frameX,view.frameY)
            ctx.beginPath(); ctx.rect(0,0,view.frameW,view.frameH); ctx.clip()
            for (const item of view.shapes) {
                const dragged = view.tool==="browse" && view.draft && view.selected===item.id
                view.drawShape(ctx,dragged ? view.draft : item)
            }
            if (view.cropBox && view.tool==="crop") {
                const box=view.cropBox
                const [l,t]=view.screenPoint([box[0],box[1]]), [r,d]=view.screenPoint([box[2],box[3]])
                ctx.fillStyle="rgba(0,0,0,.48)"
                ctx.fillRect(0,0,view.frameW,t); ctx.fillRect(0,d,view.frameW,view.frameH-d)
                ctx.fillRect(0,t,l,d-t); ctx.fillRect(r,t,view.frameW-r,d-t)
                ctx.strokeStyle="#fff0bc"; ctx.lineWidth=1.6; ctx.strokeRect(l,t,r-l,d-t)
                ctx.fillStyle="#fff0bc"; ctx.strokeStyle="#35433b"; ctx.lineWidth=1
                for (const x of [l,(l+r)/2,r]) for (const y of [t,(t+d)/2,d]) {
                    if (x===(l+r)/2 && y===(t+d)/2) continue
                    ctx.fillRect(x-3,y-3,6,6); ctx.strokeRect(x-3,y-3,6,6)
                }
            } else if (view.draft && view.tool!=="browse") view.drawShape(ctx,view.draft)
            const selected=view.selectedShape()
            if (selected) view.drawSelection(ctx,view.draft || selected)
            ctx.restore()
        }
    }
    onFrameXChanged: inkLayer.requestPaint()
    onFrameYChanged: inkLayer.requestPaint()
    MouseArea {
        objectName: "photoCanvasMouse"; anchors.fill: parent; enabled: view.ready
        acceptedButtons: Qt.LeftButton | Qt.MiddleButton; preventStealing: true; hoverEnabled:true
        cursorShape: view.panning ? Qt.ClosedHandCursor : view.tool === "crop" && view.ready
                     ? view.cropCursor(view.sourcePoint(mouseX,mouseY)) : view.tool === "browse" ? Qt.ArrowCursor : Qt.CrossCursor
        onPressed: mouse=>view.start(mouse.x,mouse.y,mouse.button)
        onPositionChanged: mouse=>view.move(mouse.x,mouse.y)
        onReleased: mouse=>view.end(mouse.x,mouse.y)
        onDoubleClicked: mouse=>{
            const item=view.selectedShape()
            if (view.tool==="browse" && item && item.tool==="text") {
                view.abortDrag()
                view.textRequested(item.points[0],item.id)
            }
        }
        onCanceled: view.abortDrag()
        onWheel: wheel=>{ view.zoomAt(wheel.x,wheel.y,wheel.angleDelta.y>0 ? 1.2 : 1/1.2); wheel.accepted=true }
    }
}
