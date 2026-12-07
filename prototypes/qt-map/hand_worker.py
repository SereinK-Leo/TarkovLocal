"""Owned offscreen hand-cache worker, isolated from the GUI's Python GIL."""
import atexit,math,multiprocessing,threading

def render_loop(connection):
    from PySide6 import QtCore,QtGui
    paths={}
    while True:
        try:job=connection.recv()
        except EOFError:return
        if job is None:return
        kind,uid,version,*args=job
        try:
            if kind=='paths':
                result=[]
                for layer in args[0]:
                    for stroke in layer:
                        points=stroke['points'];path=QtGui.QPainterPath()
                        if points:
                            path.moveTo(points[0]['x'],points[0]['y'])
                            for point in points[1:]:path.lineTo(point['x'],point['y'])
                        result.append((path,stroke['color'],stroke['width']))
                paths[uid]=(version,result);connection.send(('ready',));continue
            rect_tuple,scale,ratio=args;rect=QtCore.QRectF(*rect_tuple);image=QtGui.QImage(math.ceil(rect.width()*scale*ratio),math.ceil(rect.height()*scale*ratio),QtGui.QImage.Format_ARGB32_Premultiplied);image.setDevicePixelRatio(ratio);image.fill(QtCore.Qt.transparent);p=QtGui.QPainter(image);p.setRenderHint(QtGui.QPainter.Antialiasing);p.setWorldTransform(QtGui.QTransform(scale,0,0,scale,-rect.x()*scale,-rect.y()*scale));p.setBrush(QtCore.Qt.NoBrush)
            for path,color,width in paths[uid][1]:
                if path.boundingRect().intersects(rect):
                    pen=QtGui.QPen(QtGui.QColor(color));pen.setWidthF(width);pen.setCosmetic(True);pen.setCapStyle(QtCore.Qt.RoundCap);pen.setJoinStyle(QtCore.Qt.RoundJoin);p.setPen(pen);p.drawPath(path)
            p.end();connection.send(('image',image.width(),image.height(),image.bytesPerLine(),bytes(image.constBits())))
        except Exception as e:connection.send(('error',str(e)))

class HandWorker:
    def __init__(self):
        context=multiprocessing.get_context('spawn');self.connection,child=context.Pipe();self.process=context.Process(target=render_loop,args=(child,),daemon=True,name='Tarkov Qt hand cache');self.process.start();child.close();self.lock=threading.Lock();self.loaded={};atexit.register(self.close)
    def render(self,uid,version,paths,rect,scale,ratio):
        from PySide6 import QtGui
        with self.lock:
            if self.loaded.get(uid)!=version:
                self.connection.send(('paths',uid,version,paths));answer=self.connection.recv()
                if answer[0]!='ready':raise RuntimeError(str(answer))
                self.loaded[uid]=version
            self.connection.send(('render',uid,version,rect,scale,ratio));answer=self.connection.recv()
            if answer[0]!='image':raise RuntimeError(str(answer))
            _,width,height,stride,data=answer;image=QtGui.QImage(data,width,height,stride,QtGui.QImage.Format_ARGB32_Premultiplied).copy();image.setDevicePixelRatio(ratio);return image
    def close(self):
        if self.process.is_alive():self.process.terminate();self.process.join(timeout=1)
        try:self.connection.close()
        except OSError:pass
_service=None
_lock=threading.Lock()
def service():
    global _service
    with _lock:
        if _service is None:_service=HandWorker()
        return _service
