"""Bounded, portable drawing/route data. Coordinates are world X/Z, never pixels."""
import json,math,re
MAX_STROKES=64
MAX_VERTICES=2048
MAX_ROUTE=256

def floor_id(value):
    if not isinstance(value,str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,64}',value):raise ValueError('楼层格式不正确')
    return value
def number(value):
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or abs(value)>1e6:raise ValueError('画线坐标不正确')
    return round(float(value),2)
def strokes_data(strokes):
    if not isinstance(strokes,list) or len(strokes)>MAX_STROKES:raise ValueError('每张地图最多64条画线，请清屏后继续')
    result=[];count=0
    for stroke in strokes:
        if not isinstance(stroke,dict):raise ValueError('画线格式不正确')
        ident=stroke.get('id');color=stroke.get('color');width=stroke.get('width');points=stroke.get('points')
        if not isinstance(ident,str) or not re.fullmatch(r'[a-f0-9]{32}',ident):raise ValueError('画线编号不正确')
        if not isinstance(color,str) or not re.fullmatch(r'#[a-fA-F0-9]{6}',color):raise ValueError('画线颜色不正确')
        if not isinstance(width,int) or isinstance(width,bool) or not 1<=width<=8:raise ValueError('画笔粗细不正确')
        if not isinstance(points,list) or not 2<=len(points)<=256:raise ValueError('每条画线应有2至256个位置点')
        clean=[]
        for point in points:
            if not isinstance(point,list) or len(point)!=2:raise ValueError('画线点格式不正确')
            clean.append([number(point[0]),number(point[1])])
        count+=len(clean)
        if count>MAX_VERTICES:raise ValueError('当前地图画线过多，请清屏后继续')
        result.append(dict(id=ident,color=color.lower(),width=width,floor=floor_id(stroke.get('floor')),points=clean))
    return result
def board_data(value):
    if value is None:return None
    if not isinstance(value,dict):raise ValueError('共享规划格式不正确')
    key=value.get('map')
    if not isinstance(key,str) or not re.fullmatch(r'[a-z0-9-]{1,48}',key):raise ValueError('共享规划地图不正确')
    route=value.get('route',[])
    if not isinstance(route,list) or len(route)>MAX_ROUTE:raise ValueError('共享路线最多256个节点')
    clean=[]
    for point in route:
        if not isinstance(point,list) or len(point)!=3:raise ValueError('路线点格式不正确')
        clean.append([number(point[0]),number(point[1]),floor_id(point[2])])
    result=dict(map=key,route=clean,strokes=strokes_data(value.get('strokes',[])))
    if len(json.dumps(result,separators=(',',':')).encode())>65536:raise ValueError('共享规划数据过大，请简化画线')
    return result
