"""Bounded freehand geometry. Stored/shared points stay in world coordinates."""
import math

def smooth_points(points,iterations=2):
    points=list(points)
    if len(points)<3:return points
    for _ in range(iterations):
        out=[points[0]]
        for a,b in zip(points,points[1:]):
            out.extend([(a[0]*.75+b[0]*.25,a[1]*.75+b[1]*.25),(a[0]*.25+b[0]*.75,a[1]*.25+b[1]*.75)])
        points=out+[points[-1]]
    return points

def simplify_indices(points,tolerance):
    keep={0,len(points)-1};stack=[(0,len(points)-1)]
    while stack:
        start,end=stack.pop();a=points[start];b=points[end];dx=b[0]-a[0];dy=b[1]-a[1];den=dx*dx+dy*dy
        far=-1;distance=0
        for i in range(start+1,end):
            p=points[i];t=max(0,min(1,((p[0]-a[0])*dx+(p[1]-a[1])*dy)/den)) if den else 0
            d=math.hypot(p[0]-a[0]-t*dx,p[1]-a[1]-t*dy)
            if d>distance:distance=d;far=i
        if distance>tolerance:
            keep.add(far);stack.extend([(start,far),(far,end)])
    return sorted(keep)

def compact_points(world,screen,limit=256):
    if len(world)<=2:return world
    tolerance=.65
    indices=simplify_indices(screen,tolerance)
    while len(indices)>limit:
        tolerance*=1.5;indices=simplify_indices(screen,tolerance)
    return [world[i] for i in indices]
