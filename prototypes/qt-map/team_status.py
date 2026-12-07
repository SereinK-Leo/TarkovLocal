"""Connection-only presentation; planning errors must not turn a room lamp red."""
def indicator(view=None,hosting=False,address='',local_endpoint='',error='',terminal=False):
    count=max(1,len(view.get('members',[]))) if view and view.get('connected') else 0
    if not view:
        code='failed' if error else 'idle'
    elif terminal:code='failed'
    elif view.get('connected'):code='connected'
    elif any(word in view.get('status','') for word in ['重连','重新','中断','重试']):code='reconnecting'
    else:code='connecting'
    labels={'idle':'未联机','connecting':'正在连接…','connected':f'已连接 · {count}人','reconnecting':'连接中断，正在重连','failed':'连接失败，点击查看'}
    colors={'idle':'#8b9890','connecting':'#72c7ed','connected':'#78d59a','reconnecting':'#e8b76c','failed':'#f09587'}
    identity='房主' if hosting else '队员' if view else '未加入房间'
    endpoint=(address or '未填写公网地址') if hosting else address or '未填写'
    detail=identity+' · '+endpoint
    if hosting:detail+='\n本地目标：'+local_endpoint+'（本机房间连接成功不代表公网隧道已验证）'
    if error or (view and view.get('status')):detail+='\n'+(error or view['status'])
    return dict(code=code,label=labels[code],color=colors[code],pulse=code in ('connecting','reconnecting'),count=count,detail=detail)
