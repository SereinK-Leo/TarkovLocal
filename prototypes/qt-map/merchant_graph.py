"""Complete per-trader task graphs, derived from the current catalog and profile."""
from collections import defaultdict,deque


def status_style(state):
    return dict(state=state,complete=state=='complete',status={'complete':'已完成','active':'进行中','ready':'待交付','failed':'失败/取消','unknown':'未完成／未确认','notaccepted':'未接取'}[state],color={'complete':'#78dda6','active':'#79d4f2','ready':'#f0cb7d','failed':'#f0a399','unknown':'#a0adb7','notaccepted':'#bac5cd'}[state],cardColor={'complete':'#173a2b','active':'#153945','ready':'#3b3321','failed':'#3a272b','unknown':'#232b32','notaccepted':'#272f36'}[state])

def build(tasks,trader,states,labels,status_filter='all'):
    selected={i:t for i,t in tasks.items() if t['trader']==trader}
    complete=sum(states.get(i,'unknown')=='complete' for i in selected)
    unknown=sum(states.get(i,'unknown')=='unknown' for i in selected)
    parents={i:{r['task'] for r in t.get('requirements',[]) if r['task'] in selected and r['task']!=i} for i,t in selected.items()}
    children=defaultdict(set)
    for i,ps in parents.items():
        for p in ps:children[p].add(i)
    remaining={i:len(ps) for i,ps in parents.items()};levels={i:0 for i in selected}
    pending=deque(sorted(i for i,n in remaining.items() if not n));visited=set()
    while pending:
        i=pending.popleft();visited.add(i)
        for child in sorted(children[i]):
            levels[child]=max(levels[child],levels[i]+1);remaining[child]-=1
            if remaining[child]==0:pending.append(child)
    # Inconsistent/cyclic source data stays visible; never loop or drop tasks.
    unresolved=len(selected)-len(visited)
    displayed={i:t for i,t in selected.items() if status_filter=='all' or (states.get(i,'unknown')=='complete')==(status_filter=='complete')}
    columns=defaultdict(int);nodes=[];positions={}
    for i in sorted(displayed,key=lambda i:(levels[i],selected[i].get('min_level',0),selected[i]['name'],i)):
        t=selected[i];state=states.get(i,'unknown');level=levels[i];x=24+level*320;y=24+columns[level]*100;columns[level]+=1;positions[i]=(x,y)
        external=sum(r['task'] not in selected for r in t.get('requirements',[]))
        nodes.append(dict(id=i,name=t['name'],trader=t['trader'],**status_style(state),x=x,y=y,centre=False,external=external))
    # Pack independent chains and standalone tasks into shelves, instead of a
    # single very tall column when the source has many tasks without links.
    by_id={n['id']:n for n in nodes};unplaced=set(by_id);groups=[]
    while unplaced:
        seed=min(unplaced);group=[];stack=[seed];unplaced.remove(seed)
        while stack:
            i=stack.pop();group.append(i)
            for other in sorted(parents[i] | children[i]):
                if other in unplaced:unplaced.remove(other);stack.append(other)
        base=min(levels[i] for i in group);rows=defaultdict(int)
        for i in sorted(group,key=lambda i:(levels[i],selected[i]['name'],i)):
            n=by_id[i];column=levels[i]-base;n['x']=rows[column]*280;n['y']=column*150;rows[column]+=1
        gw=max(by_id[i]['x']+264 for i in group);gh=max(by_id[i]['y']+100 for i in group)
        groups.append((gw,gh,group))
    groups.sort(key=lambda g:(-len(g[2]),-g[0],g[2][0]));limit=max([1800]+[g[0] for g in groups]);sx=sy=24;shelf_height=0
    for gw,gh,group in groups:
        if sx>24 and sx+gw>limit+24:sy+=shelf_height+36;sx=24;shelf_height=0
        for i in group:
            n=by_id[i];n['x']+=sx;n['y']+=sy;positions[i]=(n['x'],n['y'])
        sx+=gw+32;shelf_height=max(shelf_height,gh)
    edges=[];seen=set()
    for i,t in displayed.items():
        for failure,key in [(False,'requirements'),(True,'fail_links')]:
            for req in t.get(key,[]):
                parent=req['task'];signature=(parent,i,failure)
                if parent not in positions or signature in seen:continue
                seen.add(signature);a,b=positions[parent],positions[i]
                edges.append(dict(x1=a[0]+120,y1=a[1]+76,x2=b[0]+120,y2=b[1],vertical=True,label=' / '.join(labels.get(v,v) for v in req.get('states',[])),failure=failure))
    return dict(nodes=nodes,edges=edges,width=max((n['x']+264 for n in nodes),default=800),height=max((n['y']+100 for n in nodes),default=400),trader=trader,total=len(selected),shown=len(nodes),complete=complete,unfinished=len(selected)-complete,unknown=unknown,filter=status_filter,unresolved=unresolved,truncated=False)
