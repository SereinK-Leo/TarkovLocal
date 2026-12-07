"""Bounded transparent overlay; retained SVG stays in Qt's vector scene.
Paths/images/text are cached. Painting never regenerates the base map.
"""
import math,time,threading
from collections import OrderedDict
from PySide6 import QtCore,QtGui,QtQuick,QtQml
from app_paths import SOURCE

AI_PMC_BADGE=(SOURCE/"icons"/"ai_pmc_badge.svg").as_uri()

class OverlayImages(QtQuick.QQuickImageProvider):
    def __init__(self):super().__init__(QtQuick.QQuickImageProvider.Image);self.images={}
    def requestImage(self,ident,size,requestedSize):
        image=self.images.get(ident.split('/')[0],QtGui.QImage())
        size.setWidth(image.width());size.setHeight(image.height());return image

class MapOverlay(QtQuick.QQuickItem):
    changed=QtCore.Signal()
    imageChanged=QtCore.Signal()
    handReady=QtCore.Signal(object)
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setAcceptedMouseButtons(QtCore.Qt.NoButton)
        self.provider=None
        self.uid=str(id(self))
        self.revision=0
        self._image_url=""
        self._frame_size=QtCore.QSizeF(0,0)
        self.widthChanged.connect(self.schedule)
        self.heightChanged.connect(self.schedule)
        self.values=dict(points=[],plans=[],peers=[],scene={},position={},viewScale=1.,offsetX=0.,offsetY=0.,markerSize=30.,playerSize=15.,playerOpacity=.65,showMarkers=True,showNames=False,compact=False,selectedId='',target={},trail=[])
        self.images={};self.node_sprites=OrderedDict();self._grouped=0;self.texts=OrderedDict();self.areas=[];self.paths=[];self.route_paths=[];self.route_segments=[];self.trail_path=QtGui.QPainterPath();self.hand_version=0;self.hand_values=[];self.hand_vertices=0;self.hand_cache=None;self.hand_busy=False;self.handReady.connect(self.accept_hand_cache);self.hits=[];self._visible=0;self._paint_ms=0
        self.floor_badges={}
        self.ordered_points=[]
    def componentComplete(self):
        super().componentComplete();engine=QtQml.qmlEngine(self)
        if not hasattr(engine,'_overlay_images'):engine._overlay_images=OverlayImages();engine.addImageProvider('mapoverlay',engine._overlay_images)
        self.provider=engine._overlay_images
        if self.window():self.window().visibleChanged.connect(self.schedule);self.window().screenChanged.connect(self.schedule)
        self.schedule()
    @QtCore.Property(str,notify=imageChanged)
    def imageUrl(self):return self._image_url
    @QtCore.Property(QtCore.QSizeF,notify=imageChanged)
    def frameSize(self):
        return self._frame_size
    @QtCore.Slot()
    def schedule(self):
        # Coalesce resize and camera changes before the next scene-graph sync.
        self.polish()
    def updatePolish(self):
        self.render_image()
    def render_image(self):
        if not self.provider or (self.window() and not self.window().isVisible()) or self.width()<=0 or self.height()<=0:return
        ratio=self.window().devicePixelRatio() if self.window() else 1
        image=QtGui.QImage(math.ceil(self.width()*ratio),math.ceil(self.height()*ratio),QtGui.QImage.Format_ARGB32_Premultiplied);image.setDevicePixelRatio(ratio);image.fill(QtCore.Qt.transparent)
        painter=QtGui.QPainter(image)
        try:self.paint(painter)
        finally:painter.end()
        self.provider.images[self.uid]=image
        self._frame_size=image.deviceIndependentSize()
        self.revision+=1
        self._image_url=f'image://mapoverlay/{self.uid}/{self.revision}'
        self.imageChanged.emit()
    def get(self,key):return self.values[key]
    def put(self,key,value):
        if self.values[key]==value:return
        old=self.values[key]
        self.values[key]=value
        if key=='points' or (key=='target' and old.get('id')!=value.get('id')):
            self.ordered_points=sorted(self.values['points'],key=self.point_priority)
        if key=='points':
            self.areas=[]
            for p in value:
                self.cache_point_art(p)
                outline=p.get('outline',[])
                if len(outline)>2:self.areas.append((self.path(outline,True),p['id'],p.get('danger',p['kind']=='危险区')))
        if key=='trail':
            path=QtGui.QPainterPath()
            for i,p in enumerate(value):
                if i==0 or p.get('breakBefore'):path.moveTo(p['x'],p['y'])
                else:path.lineTo(p['x'],p['y'])
            self.trail_path=path
        if key=='plans':
            hand_values=[plan['strokes'] for plan in value]
            if hand_values!=self.hand_values:self.hand_values=hand_values;self.hand_vertices=sum(len(s['points']) for ss in hand_values for s in ss);self.hand_version+=1;self.hand_cache=None
            self.paths=[[(self.path(s['points']),s['color'],s['width']) for s in plan['strokes']] for plan in value] if self.hand_vertices<=4096 else []
            self.route_paths=[];self.route_segments=[]
            for plan in value:
                route=QtGui.QPainterPath();segments=[];indices={(n['x'],n['y']):n['index'] for n in plan['nodes']}
                for segment in plan['segments']:
                    a,b=segment['a'],segment['b'];dx,dy=b['x']-a['x'],b['y']-a['y'];length=math.hypot(dx,dy);route.moveTo(a['x'],a['y']);route.lineTo(b['x'],b['y'])
                    if length:segments.append((b['x'],b['y'],dx/length,dy/length,length,indices.get((b['x'],b['y']))))
                self.route_paths.append(route);self.route_segments.append(segments)
        self.schedule();self.changed.emit()
    def cache_point_art(self,point):
        from icon_assets import normalized_image
        urls=[point.get('icon',''),*point.get('portraits',[])]
        if point.get('aiPmc',point['kind']=='AI PMC'):urls.append(AI_PMC_BADGE)
        for url in urls:
            if url not in self.images:self.images[url]=normalized_image(url)

    def draw_point_art(self,painter,point,rect):
        portraits=[self.images[url] for url in point.get('portraits',[]) if not self.images[url].isNull()]
        if portraits:
            size=rect.width() if len(portraits)==1 else rect.width()*.66
            for i,image in enumerate(portraits):
                face=QtCore.QRectF(rect.x()+i*(rect.width()-size),rect.center().y()-size/2,size,size)
                painter.save()
                clip=QtGui.QPainterPath();clip.addEllipse(face);painter.setClipPath(clip,QtCore.Qt.IntersectClip)
                painter.drawImage(face,image);painter.restore()
                painter.setBrush(QtCore.Qt.NoBrush);painter.setPen(self.pen('#ddcf9f',1));painter.drawEllipse(face)
        else:
            image=self.images.get(point['icon'])
            if image and not image.isNull():
                factor=min(rect.width()/image.width(),rect.height()/image.height())
                size=QtCore.QSizeF(image.width()*factor,image.height()*factor)
                painter.drawImage(QtCore.QRectF(rect.center()-QtCore.QPointF(size.width()/2,size.height()/2),size),image)
        if point.get('aiPmc',point['kind']=='AI PMC'):
            size=rect.width()*.5
            badge=QtCore.QRectF(rect.right()-size*.8,rect.bottom()-size*.8,size,size)
            painter.drawImage(badge,self.images[AI_PMC_BADGE])

    @staticmethod
    def path(points,closed=False):
        path=QtGui.QPainterPath()
        if points:
            path.moveTo(points[0]['x'],points[0]['y'])
            for p in points[1:]:path.lineTo(p['x'],p['y'])
            if closed:path.closeSubpath()
        return path
    def draw_selection(self,p,x,y,navigating=False):
        # Screen-space brackets: leave the icon and its semantic color intact.
        half=self.values['markerSize']/2+3
        length=max(4,min(7,self.values['markerSize']*.22))
        path=QtGui.QPainterPath()
        for sx in (-1,1):
            for sy in (-1,1):
                path.moveTo(x+sx*(half-length),y+sy*half)
                path.lineTo(x+sx*half,y+sy*half)
                path.lineTo(x+sx*half,y+sy*(half-length))
        p.setBrush(QtCore.Qt.NoBrush)
        p.setPen(self.pen('#172321',3));p.drawPath(path)
        p.setPen(self.pen('#d4c393',1.2));p.drawPath(path)
        if navigating:
            cx,cy=x,y-half-6
            diamond=QtGui.QPolygonF([QtCore.QPointF(cx,cy-3),QtCore.QPointF(cx+3,cy),QtCore.QPointF(cx,cy+3),QtCore.QPointF(cx-3,cy)])
            p.setPen(self.pen('#172321',1));p.setBrush(QtGui.QColor('#e3c579'));p.drawPolygon(diamond)

    def draw_actor(self,p,x,y,angle,color,size=15,self_actor=False,opacity=1,stale=False):
        p.save();p.translate(x,y);p.rotate(angle);p.setOpacity(opacity*(.55 if stale else 1));unit=size/15
        p.scale(unit,unit)
        if self_actor:
            path=QtGui.QPainterPath();path.moveTo(0,10);path.lineTo(-6.5,-6);path.lineTo(0,-2.5);path.lineTo(6.5,-6);path.closeSubpath()
            p.setBrush(QtGui.QColor(color));p.setPen(self.pen('#13221e',3));p.drawPath(path)
            p.setPen(self.pen('#f3f0dc',1));p.drawPath(path)
        else:
            path=QtGui.QPainterPath();path.moveTo(-3.8,6.5);path.lineTo(0,13);path.lineTo(3.8,6.5);path.closeSubpath()
            p.setBrush(QtGui.QColor(color));p.setPen(self.pen('#13221e',2));p.drawPath(path)
            p.setBrush(QtGui.QColor('#9aa9a1' if stale else color));p.setPen(self.pen('#13221e',3));p.drawEllipse(QtCore.QPointF(0,0),6,6)
            p.setPen(self.pen('#e6ece2',.9));p.drawEllipse(QtCore.QPointF(0,0),6,6)
        p.restore()

    def point_priority(self,point):
        tiers={'撤离点':900,'转移点':890,'任务':800,'剧情':790,'解谜':780,'赛季文件':760,'钥匙刷新':730,'钥匙房':720,'自定义':700,'Boss':650,'特殊AI':640,'AI PMC':630,'狙击Scav':620,'普通AI':610,'危险区':600,'出生点':550,'高资':500,'散落物资':490,'物资':480,'BTR':410,'互动设施':400}
        return (1000 if point['id']==self.values['target'].get('id') else tiers.get(point['kind'],450),point.get('relation',0)==0,point['id'])

    def draw_navigation_line(self, painter, start, end):
        line = QtCore.QLineF(QtCore.QPointF(*start), QtCore.QPointF(*end))
        if self.values['compact']:
            painter.setPen(self.pen('#b0182220', 3))
            painter.drawLine(line)
        pen = self.pen('#dacb8e', 1.5)
        pen.setStyle(QtCore.Qt.DashLine)
        painter.setPen(pen)
        painter.drawLine(line)

    def draw_edge_peer(self, painter, peer, cx, cy, radius, dx, dy, distance):
        """Two outward chevrons indicate a bearing, independent of the teammate's facing."""
        ux, uy = dx / distance, dy / distance
        x, y = cx + ux * (radius - 10), cy + uy * (radius - 10)
        color = QtGui.QColor(peer['color'])
        if peer['stale']:
            color = color.darker(125)

        painter.save()
        painter.translate(x, y)
        painter.rotate(math.degrees(math.atan2(uy, ux)))
        chevrons = QtGui.QPainterPath()
        for tip in (0, 6):
            chevrons.moveTo(tip - 4, -4)
            chevrons.lineTo(tip, 0)
            chevrons.lineTo(tip - 4, 4)
        painter.setBrush(QtCore.Qt.NoBrush)
        painter.setPen(self.pen('#14221e', 5))
        painter.drawPath(chevrons)
        painter.setPen(self.pen(color, 2.5))
        painter.drawPath(chevrons)
        painter.restore()

        # Inset the label along the bearing, then fit it to this horizontal
        # chord so north/south labels don't disappear under the circular mask.
        label_radius = max(0, radius - 28)
        _, font = self.text('', 11)
        metrics = QtGui.QFontMetricsF(font)
        half_height = metrics.height() / 2
        prefix = '圈外 · '
        floor = ''
        if not peer['sameFloor']:
            arrow = '↑' if peer['relation'] > 0 else '↓' if peer['relation'] < 0 else '↕'
            floor = f" · {arrow}{peer['floor']}"
        age = f" · {peer['age']}s前" if peer['stale'] else ''
        # Long labels can sit slightly farther inward at the poles. Only the
        # label moves; the chevrons stay on the exact bearing.
        wanted_width = min(metrics.horizontalAdvance(prefix + peer['name'] + floor + age) + 4, radius * 1.65)
        safe_radius = max(0, radius - 3)
        max_y = max(0, math.sqrt(max(0, safe_radius**2 - (wanted_width / 2)**2)) - half_height)
        ly = cy + max(-max_y, min(uy * label_radius, max_y))
        outer_y = abs(ly - cy) + half_height
        half_chord = math.sqrt(max(0, safe_radius**2 - outer_y**2))
        max_width = max(0, int(half_chord * 2) - 2)
        name_width = max(0, max_width - math.ceil(metrics.horizontalAdvance(prefix + floor + age)))
        name = metrics.elidedText(peer['name'], QtCore.Qt.ElideRight, name_width)
        label = metrics.elidedText(prefix + name + floor + age, QtCore.Qt.ElideRight, max_width)
        text, _ = self.text(label)
        width = text.size().width()
        preferred_x = cx + ux * label_radius - (ux + 1) * width / 2
        tx = max(cx - half_chord, min(preferred_x, cx + half_chord - width))
        self.draw_text(painter, tx, ly - half_height, label, color)
    @staticmethod
    def pen(color,width=1):
        pen=QtGui.QPen(QtGui.QColor(color));pen.setWidthF(width);pen.setCosmetic(True);pen.setCapStyle(QtCore.Qt.RoundCap);pen.setJoinStyle(QtCore.Qt.RoundJoin);return pen
    def text(self,value,size=11):
        key=str(value),size
        if key in self.texts:self.texts.move_to_end(key);return self.texts[key]
        font=QtGui.QFont('Microsoft YaHei UI');font.setPixelSize(size);text=QtGui.QStaticText(str(value));text.setTextFormat(QtCore.Qt.PlainText);text.prepare(QtGui.QTransform(),font);self.texts[key]=(text,font)
        while len(self.texts)>2048:self.texts.popitem(last=False)
        return self.texts[key]
    def draw_text(self,painter,x,y,value,color,size=11,outline=True):
        text,font=self.text(value,size);painter.setFont(font)
        if outline:
            painter.setPen(QtGui.QColor('#132021'))
            for dx,dy in ((-1,0),(1,0),(0,-1),(0,1)):painter.drawStaticText(QtCore.QPointF(x+dx,y+dy),text)
        painter.setPen(QtGui.QColor(color));painter.drawStaticText(QtCore.QPointF(x,y),text)
        return text.size()
    @QtCore.Slot(float,float,result='QVariantMap')
    def hit(self,x,y):
        if self.values['compact'] and math.hypot(x-self.width()/2,y-self.height()/2)>min(self.width(),self.height())/2-6:return {}
        radius=max(8,self.values['markerSize']/2+2)
        for sx,sy,point in reversed(self.hits):
            if point['relation'] and self.badge_rect(sx,sy).contains(x,y):return dict(id=point['id'],name=point['name'],sx=sx,sy=sy)
            d=(x-sx)**2+(y-sy)**2
            if d<=radius*radius:return dict(id=point['id'],name=point['name'],sx=sx,sy=sy)
        return {}
    @QtCore.Property(int,notify=changed)
    def visiblePointCount(self):return self._visible
    @QtCore.Property(float,notify=changed)
    def paintMilliseconds(self):return self._paint_ms
    def prepare_hand_cache(self,world,scale,ratio):
        self.hand_busy=True;version=self.hand_version;rect=world.adjusted(-256/scale,-256/scale,256/scale,256/scale);paths=self.paths
        values=self.hand_values
        def worker():
            try:
                from hand_worker import service
                image=service().render(self.uid,version,values,(rect.x(),rect.y(),rect.width(),rect.height()),scale,ratio);self.handReady.emit((version,rect,scale,ratio,image))
            except (RuntimeError,OSError,EOFError):
                try:self.handReady.emit((version,rect,scale,ratio,QtGui.QImage()))
                except RuntimeError:pass
        threading.Thread(target=worker,daemon=True,name='Qt hand overlay cache').start()
    @QtCore.Slot(object)
    def accept_hand_cache(self,result):
        self.hand_busy=False;version,rect,scale,ratio,image=result
        if version==self.hand_version and not image.isNull():self.hand_cache=(rect,scale,ratio,image)
        self.schedule()
    @QtCore.Property(bool,notify=imageChanged)
    def preparingHand(self):return self.hand_vertices>4096 and self.hand_busy
    def node_sprite(self,label,color,ratio):
        key=(label,color,ratio)
        if key in self.node_sprites:self.node_sprites.move_to_end(key);return self.node_sprites[key]
        text,font=self.text(label,12);width=max(24,math.ceil(text.size().width()+8));height=24;im=QtGui.QImage(math.ceil(width*ratio),math.ceil(height*ratio),QtGui.QImage.Format_ARGB32_Premultiplied);im.setDevicePixelRatio(ratio);im.fill(QtCore.Qt.transparent);p=QtGui.QPainter(im);p.setRenderHint(QtGui.QPainter.Antialiasing);p.setPen(self.pen(color,1.5));p.setBrush(QtGui.QColor('#172622'));p.drawRoundedRect(QtCore.QRectF(.75,.75,width-1.5,height-1.5),11,11);p.setFont(font);p.setPen(QtGui.QColor(color));p.drawStaticText(QtCore.QPointF((width-text.size().width())/2,(height-text.size().height())/2),text);p.end();self.node_sprites[key]=(im,width)
        while len(self.node_sprites)>4096:self.node_sprites.popitem(last=False)
        return im,width
    @QtCore.Property(int,notify=imageChanged)
    def groupedNodes(self):return self._grouped
    def badge_size(self):return max(12,min(18,round(self.values['markerSize']*.6)))
    def badge_rect(self,x,y):
        size=self.badge_size();r=self.values['markerSize']/2
        return QtCore.QRectF(x+r-size/3,y-r-size/3,size,size)
    def floor_badge(self,relation,ratio,size=18):
        key=(1 if relation>0 else -1,ratio,size)
        if key in self.floor_badges:return self.floor_badges[key]
        image=QtGui.QImage(math.ceil(size*ratio),math.ceil(size*ratio),QtGui.QImage.Format_ARGB32_Premultiplied);image.setDevicePixelRatio(ratio);image.fill(QtCore.Qt.transparent)
        p=QtGui.QPainter(image);p.setRenderHint(QtGui.QPainter.Antialiasing);p.scale(size/18,size/18)
        color=QtGui.QColor('#8bea9d' if relation>0 else '#ffb661');p.setPen(self.pen(color,1.3));p.setBrush(QtGui.QColor('#132119'));p.drawRoundedRect(QtCore.QRectF(.75,.75,16.5,16.5),3,3)
        vertices=[(9,3),(3,9),(6.5,9),(6.5,15),(11.5,15),(11.5,9),(15,9)]
        arrow=QtGui.QPolygonF([QtCore.QPointF(x,y if relation>0 else 18-y) for x,y in vertices]);p.setPen(QtCore.Qt.NoPen);p.setBrush(color);p.drawPolygon(arrow);p.end();self.floor_badges[key]=image;return image
    def paint(self,p):
        started=time.perf_counter();v=self.values;s=v['viewScale'];ox=v['offsetX'];oy=v['offsetY'];w,h=self.width(),self.height()
        if s<=0 or w<=0 or h<=0:return
        p.setRenderHint(QtGui.QPainter.Antialiasing);p.setRenderHint(QtGui.QPainter.SmoothPixmapTransform);p.setClipRect(QtCore.QRectF(0,0,w,h));world=QtCore.QRectF(-ox/s,-oy/s,w/s,h/s);transform=QtGui.QTransform(s,0,0,s,ox,oy)
        def screen(x,y):return ox+x*s,oy+y*s
        p.save();p.setWorldTransform(transform)
        if v['showMarkers']:
            for path,ident,danger in self.areas:
                if not (danger or ident==v['selectedId']) or not path.boundingRect().intersects(world):continue
                p.setPen(self.pen('#ed796d' if danger else '#baabe3',1.2));p.setBrush(QtGui.QColor('#42c44d42') if danger else QtCore.Qt.NoBrush);p.drawPath(path)
        if self.hand_vertices>4096:
            cache=self.hand_cache;ratio=p.device().devicePixelRatio()
            valid=cache and cache[0].contains(world) and .8<s/cache[1]<1.25 and cache[2]==ratio
            if not valid and not self.hand_busy:self.prepare_hand_cache(world,s,ratio)
            if cache:p.drawImage(cache[0],cache[3])
        else:
            for paths in self.paths:
                for path,color,width in paths:
                    if path.boundingRect().adjusted(-5/s,-5/s,5/s,5/s).intersects(world):p.setPen(self.pen(color,width));p.setBrush(QtCore.Qt.NoBrush);p.drawPath(path)
        for path,plan in zip(self.route_paths,v['plans']):
            p.setPen(self.pen(plan['color'],1.8));p.setBrush(QtCore.Qt.NoBrush);p.drawPath(path)
        p.setPen(self.pen('#78c9e6',2));p.setBrush(QtCore.Qt.NoBrush);p.drawPath(self.trail_path)
        target=v['target'];position=v['position']
        navigating = bool(target and position.get('valid'))
        if navigating and not v['compact']:
            self.draw_navigation_line(p, (position['mx'], position['my']), (target['mx'], target['my']))
        p.restore()
        # One screen-space icon pass: no per-icon QML layout or changing font sizes.
        visible=[];self.hits=[];r=v['markerSize']/2;occupied={}
        def cells(rect):
            return [(x,y) for x in range(math.floor(rect.left()/48),math.floor(rect.right()/48)+1) for y in range(math.floor(rect.top()/48),math.floor(rect.bottom()/48)+1)]
        def reserve(rect):
            for c in cells(rect):occupied.setdefault(c,[]).append(rect)
        if v['showMarkers']:
            for point in self.ordered_points:
                x,y=screen(point['mx'],point['my'])
                if x< -r or x>w+r or y< -r or y>h+r:continue
                visible.append((x,y,point));self.hits.append((x,y,point));rect=QtCore.QRectF(x-r,y-r,2*r,2*r)
                if point['relation']:p.setOpacity(.48)
                self.draw_point_art(p,point,rect)
                reserve(rect.adjusted(-2,-2,2,2))
                if point['relation']:
                    badge=self.badge_rect(x,y);reserve(badge.adjusted(-2,-2,2,2));p.drawImage(badge.topLeft(),self.floor_badge(point['relation'],p.device().devicePixelRatio(),int(badge.width())))
                    p.setOpacity(1)
                if point['id']==v['selectedId'] and point['id']!=v['target'].get('id'):self.draw_selection(p,x,y)
            if v['showNames']:
                visible.sort(key=lambda row:(row[2]['id']==v['target'].get('id'),row[2]['id']==v['selectedId'],self.point_priority(row[2])),reverse=True)
                for x,y,point in visible:
                    text,_=self.text(point['name']);size=text.size();rect=QtCore.QRectF(x-size.width()/2,y+r+3,size.width(),size.height())
                    if point['id']!=v['selectedId'] and any(rect.intersects(other) for c in cells(rect) for other in occupied.get(c,[])):continue
                    self.draw_text(p,rect.x(),rect.y(),point['name'],point.get('labelColor','#c8e0cf'));reserve(rect)
        if target:
            tx,ty=screen(target['mx'],target['my'])
            if navigating and v['compact']:
                self.draw_navigation_line(p, screen(position['mx'], position['my']), (tx, ty))
            self.draw_selection(p,tx,ty,True)
        # Paths are cached in world coordinates; route furniture is fixed in pixels.
        grouped=0
        for plan_index,plan in enumerate(v['plans']):
            nodes=[]
            for node in plan['nodes']:
                x,y=screen(node['x'],node['y'])
                if -20<=x<=w+20 and -30<=y<=h+30:nodes.append((x,y,node))
            groups={}
            for index,(x,y,node) in enumerate(nodes):groups.setdefault((math.floor(x/26),math.floor(y/26)) if len(nodes)>64 else (index,),[]).append((x,y,node))
            visible_indices={g[0][2]['index'] for g in groups.values()};arrows=QtGui.QPainterPath()
            for bx,by,ux,uy,length,index in self.route_segments[plan_index]:
                if index not in visible_indices or length*s<=26:continue
                ex,ey=screen(bx,by);ex-=ux*13;ey-=uy*13
                arrows.moveTo(ex-ux*6+uy*4,ey-uy*6-ux*4);arrows.lineTo(ex,ey);arrows.lineTo(ex-ux*6-uy*4,ey-uy*6+ux*4)
            p.setPen(self.pen(plan['color'],1.8));p.setBrush(QtCore.Qt.NoBrush);p.drawPath(arrows)
            for group in groups.values():
                x,y,node=group[0];label=str(node['index']) if len(group)==1 else f"{node['index']} +{len(group)-1}";grouped+=len(group)-1;image,width=self.node_sprite(label,plan['color'],p.device().devicePixelRatio());p.drawImage(QtCore.QPointF(x-width/2,y-12),image)
                if node['index']==1:text,_=self.text(plan['name'],10);self.draw_text(p,x-text.size().width()/2,y+13,plan['name'],plan['color'],10)
        position=v['position'];scene=v['scene']
        for peer in v['peers']:
            x,y=screen(peer['mx'],peer['my'])
            if v['compact']:
                radius = min(w, h) / 2
                dx, dy = x - w/2, y - h/2
                distance = math.hypot(dx, dy)
                if distance > radius:
                    self.draw_edge_peer(p, peer, w/2, h/2, radius, dx, dy, distance)
                    continue
            if x< -100 or x>w+100 or y< -30 or y>h+30:continue
            color='#9aa9a1' if peer['stale'] else peer['color']
            self.draw_actor(p,x,y,peer['angle'],peer['color'],v['playerSize'],False,1,peer['stale'])
            if not peer['sameFloor']:self.draw_text(p,x+8,y-16,'↑' if peer['relation']>0 else '↓' if peer['relation']<0 else '↕','#b4d18a' if peer['relation']>0 else '#e8b078',14)
            name=peer['name']+(' · '+peer['floor'] if not peer['sameFloor'] else '')+(f" · {peer['age']}s前" if peer['stale'] else '');text,_=self.text(name);tx=x-text.size().width()-14 if v['compact'] and x>w/2 else x+14;self.draw_text(p,tx,y-19,name,color)
        if v['showMarkers'] and (position.get('valid') or position.get('demo')):
            x,y=screen(position.get('mx',scene.get('focusX',0)+24),position.get('my',scene.get('focusY',0)+20))
            self.draw_actor(p,x,y,position.get('angle',0),'#e4d7ad',v['playerSize'],True,v['playerOpacity'])
        self._visible=len(visible);self._grouped=grouped;self._paint_ms=(time.perf_counter()-started)*1000

    target=QtCore.Property('QVariantMap',lambda self:self.get('target'),lambda self,v:self.put('target',v),notify=changed)
    trail=QtCore.Property('QVariantList',lambda self:self.get('trail'),lambda self,v:self.put('trail',v),notify=changed)
    points=QtCore.Property('QVariantList',lambda self:self.get('points'),lambda self,value:self.put('points',value),notify=changed)
    plans=QtCore.Property('QVariantList',lambda self:self.get('plans'),lambda self,value:self.put('plans',value),notify=changed)
    peers=QtCore.Property('QVariantList',lambda self:self.get('peers'),lambda self,value:self.put('peers',value),notify=changed)
    scene=QtCore.Property('QVariantMap',lambda self:self.get('scene'),lambda self,value:self.put('scene',value),notify=changed)
    position=QtCore.Property('QVariantMap',lambda self:self.get('position'),lambda self,value:self.put('position',value),notify=changed)
    viewScale=QtCore.Property(float,lambda self:self.get('viewScale'),lambda self,value:self.put('viewScale',value),notify=changed)
    offsetX=QtCore.Property(float,lambda self:self.get('offsetX'),lambda self,value:self.put('offsetX',value),notify=changed)
    offsetY=QtCore.Property(float,lambda self:self.get('offsetY'),lambda self,value:self.put('offsetY',value),notify=changed)
    markerSize=QtCore.Property(float,lambda self:self.get('markerSize'),lambda self,value:self.put('markerSize',value),notify=changed)
    playerSize=QtCore.Property(float,lambda self:self.get('playerSize'),lambda self,value:self.put('playerSize',value),notify=changed)
    playerOpacity=QtCore.Property(float,lambda self:self.get('playerOpacity'),lambda self,value:self.put('playerOpacity',value),notify=changed)
    showMarkers=QtCore.Property(bool,lambda self:self.get('showMarkers'),lambda self,value:self.put('showMarkers',value),notify=changed)
    showNames=QtCore.Property(bool,lambda self:self.get('showNames'),lambda self,value:self.put('showNames',value),notify=changed)
    compact=QtCore.Property(bool,lambda self:self.get('compact'),lambda self,value:self.put('compact',value),notify=changed)
    selectedId=QtCore.Property(str,lambda self:self.get('selectedId'),lambda self,value:self.put('selectedId',value),notify=changed)

QtQml.qmlRegisterType(MapOverlay,'Tarkov.Render',1,0,'MapOverlay')
