"""Create the portable release from compiled output, never from the source tree."""
from pathlib import Path, PurePosixPath
import argparse,hashlib,html,json,re,shutil,sys,zipfile,importlib.metadata

ROOT=Path(__file__).resolve().parent.parent
STAGING=ROOT/'outputs'/'release'/'TarkovLocal'
SOURCE_INDEX=ROOT/'release'/'source-files.txt'
DOCS={'使用说明.md':'使用说明.html','更新日志.md':'更新日志.html'}
TOP={'TarkovLocal.exe','_internal','licenses',*DOCS.values()}
MAP_PACKAGE_DATA={'map-package.schema.json','builtin-categories.json','builtin-modes.json','builtin-maps.json'}

def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as stream:
        while data:=stream.read(1024*1024):h.update(data)
    return h.hexdigest()

def source_files():
    """Read the exact public source inventory, also usable from a source ZIP."""
    names=SOURCE_INDEX.read_text(encoding='utf8').splitlines()
    if not names or names!=sorted(set(names)):
        raise ValueError('源代码清单为空或未按文件名去重排序')
    for name in names:
        relative=PurePosixPath(name)
        if (relative.is_absolute() or relative.as_posix()!=name or '\\' in name or ':' in name or
                any(part in {'.git','work','user_data','__pycache__','_backups','..'} for part in relative.parts)):
            raise ValueError('源代码清单包含无效路径：'+name)
        path=ROOT/name
        if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(ROOT):
            raise ValueError('源代码清单中的文件不可用：'+name)
        yield name,path


def qt_licenses_and_source(licenses,version):
    packages=['PySide6-Essentials','PySide6-Addons','shiboken6','cryptography','cffi','Pillow','pycparser',
              'jsonschema','jsonschema-specifications','referencing','rpds-py','attrs']
    versions={}
    for name in packages:
        dist=importlib.metadata.distribution(name);versions[name]=dist.version
        dest=licenses/'runtime'/name;dest.mkdir(parents=True,exist_ok=True)
        for entry in dist.files or []:
            if '.dist-info' in str(entry) and ('license' in str(entry).lower() or Path(str(entry)).name=='METADATA'):
                path=Path(dist.locate_file(entry))
                if path.is_file():
                    suffix=Path(*Path(str(entry)).parts[1:]);target=dest/suffix;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,target)
    for p in (ROOT/'release'/'third_party').glob('*'):shutil.copy2(p,licenses/p.name)
    (licenses/'runtime-versions.json').write_text(json.dumps(dict(application=version,python=sys.version.split()[0],dependencies=versions,qt_source='https://code.qt.io/cgit/qt/',pyside_source='https://code.qt.io/cgit/pyside/pyside-setup.git/'),ensure_ascii=False,indent=2),encoding='utf8')
    with zipfile.ZipFile(licenses/f'TarkovLocal-{version}-对应源代码.zip','w',zipfile.ZIP_DEFLATED,compresslevel=6) as archive:
        for name,path in source_files():
            archive.write(path,'TarkovLocal-source/'+name)

def render_document(source,target,version):
    text=source.read_text(encoding='utf8');parts=[];toc=[];listing=False;code=False;lines=[]
    def inline(value):
        value=html.escape(value)
        return re.sub(r'\[([^\]]+)\]\((https?://[^\s)]+)\)',r'<a href="\2">\1</a>',value)
    def close_list():
        nonlocal listing
        if listing:parts.append('</ul>');listing=False
    for line in text.splitlines():
        if line.startswith('```'):
            close_list()
            if code:parts.append('<pre>'+html.escape('\n'.join(lines))+'</pre>');lines=[]
            code=not code;continue
        if code:lines.append(line);continue
        if line.startswith('#'):
            close_list();level=len(line)-len(line.lstrip('#'));title=line[level:].strip();ident='s'+str(len(toc));toc.append((level,title,ident));parts.append(f'<h{level} id="{ident}">{inline(title)}</h{level}>')
        elif line.startswith('- ') or re.match(r'^\d+\. ',line):
            if not listing:parts.append('<ul>');listing=True
            parts.append('<li>'+inline(re.sub(r'^(?:- |\d+\. )','',line))+'</li>')
        elif line.strip():close_list();parts.append('<p>'+inline(line)+'</p>')
        else:close_list()
    close_list()
    title=toc[0][1];nav=''.join(f'<a href="#{i}">{html.escape(t)}</a>' for l,t,i in toc if l==2)
    other='更新日志.html' if target.name=='使用说明.html' else '使用说明.html'
    document='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'''+html.escape(title)+'''</title><style>
body{margin:0;color:#24302d;background:#f4f5f1;font:16px/1.85 "Microsoft YaHei UI",sans-serif}main{max-width:940px;margin:auto;padding:36px 40px 80px;background:white}h1{font-size:28px}h2{margin-top:42px;border-bottom:1px solid #d5dbd4;padding-bottom:9px;font-size:22px}p,li{overflow-wrap:anywhere}a{color:#3e644b}nav{padding:18px;background:#edf1e9;border-radius:8px}nav a{display:block}pre{padding:18px;overflow:auto;background:#1d2925;color:#e2e9db;border-radius:6px;font:14px/1.75 Consolas,monospace}.meta{color:#677264;font-size:14px}@media(max-width:700px){main{padding:20px}}@media print{nav{display:none}main{padding:0;max-width:none}h2{break-after:avoid}}</style><main>
<p class="meta">版本 '''+html.escape(version['version'])+' · 整理日期 '+html.escape(version['release_date'])+' · 离线文档 · 浏览器 Ctrl+F 搜索 / Ctrl+P 打印</p><p><a href="'+other+'">打开'+other[:-5]+'</a></p><nav><strong>目录</strong>'+nav+'</nav>'+''.join(parts)+'</main></html>'
    target.write_text(document,encoding='utf8')

def validate(folder):
    actual={p.name for p in folder.iterdir()}
    if actual!=TOP:raise ValueError('发行根目录不符合标准：'+repr(actual^TOP))
    for p in folder.rglob('*'):
        if not p.is_file():continue
        rel=p.relative_to(folder)
        if p.is_symlink():raise ValueError('发行包不允许符号链接')
        if any(x in {'user_data','__pycache__','_backups','分发'} for x in rel.parts):raise ValueError('开发/个人文件混入发行包：'+str(rel))
        if 'vendor' in rel.parts and rel.parts[0]!='licenses':raise ValueError('开发依赖混入发行包：'+str(rel))
        if p.name.startswith('test_') or p.suffix.lower() in {'.py','.pyc','.spec','.log'}:raise ValueError('测试/源码/日志混入发行包：'+str(rel))
        if len(rel.parts)==1 and p.suffix in {'.md','.json','.png','.txt'}:raise ValueError('根目录出现额外文档或数据')
    internal=folder/'_internal'
    for p in internal.iterdir():
        if p.is_file() and p.name not in MAP_PACKAGE_DATA|{'release-manifest.json','base_library.zip'} and p.suffix.lower() not in {'.dll','.pyd'}:
            raise ValueError('运行目录根部出现未审核文件：'+p.name)
    for name in MAP_PACKAGE_DATA:
        if not (internal/name).is_file():raise ValueError('缺少运行资料：'+name)
    for name in ['MapPrototype.qml','MapViewport.qml','SettingsWindow.qml','personal_pin.svg']:
        if not (internal/'qt_app'/name).is_file():raise ValueError('缺少 Qt 界面资源：'+name)
    if not (internal/'PySide6').is_dir():raise ValueError('缺少 Qt 运行依赖')
    if any((internal/name).exists() for name in ('maps','map-packages','task-library','traders')):
        raise ValueError('运行包包含地图、任务资料或商人头像目录')
    icons=list((internal/'icons').glob('*'))
    if not icons or any(not path.is_file() or path.suffix!='.svg' for path in icons):
        raise ValueError('运行包的内置图标须为独立 SVG 文件')
    if not (folder/'licenses'/'LICENSE').is_file():raise ValueError('缺少主许可证')
    for name in DOCS.values():
        if '<html' not in (folder/name).read_text(encoding='utf8'):raise ValueError('文档格式错误')

def package(dist):
    version=json.loads((ROOT/'release'/'version.json').read_text(encoding='utf8'))
    if not (dist/'TarkovLocal.exe').is_file() or not (dist/'_internal').is_dir():raise ValueError('请先完成 PyInstaller 编译')
    # Recreate only this explicitly bounded, disposable staging directory.
    assert STAGING.resolve().is_relative_to((ROOT/'outputs'/'release').resolve())
    if STAGING.exists():shutil.rmtree(STAGING)
    STAGING.mkdir(parents=True)
    shutil.copy2(dist/'TarkovLocal.exe',STAGING/'TarkovLocal.exe')
    shutil.copytree(dist/'_internal',STAGING/'_internal')
    internal=STAGING/'_internal'
    for src,name in DOCS.items():render_document(ROOT/'release'/'docs'/src,STAGING/name,version)
    licenses=STAGING/'licenses';licenses.mkdir()
    shutil.copy2(ROOT/'LICENSE',licenses/'LICENSE')
    qt_licenses_and_source(licenses,version['version'])
    python_license=Path(sys.base_prefix)/'LICENSE.txt'
    if python_license.exists():(licenses/'Python').mkdir();shutil.copy2(python_license,licenses/'Python'/'LICENSE.txt')
    (licenses/'目录说明.txt').write_text('LICENSE 是本项目的许可证。通用点位图标由本项目制作，随对应源代码提供。\n运行依赖的许可证和版本记录见本目录。独立资料包的来源与使用许可随各自资料包提供。\n',encoding='utf8')
    validate(STAGING)
    files={p.relative_to(STAGING).as_posix():sha(p) for p in STAGING.rglob('*') if p.is_file()}
    manifest=dict(schema=version['package_schema'],version=version['version'],release_date=version['release_date'],files=files)
    (internal/'release-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf8')
    out=ROOT/'outputs'/f'TarkovLocal-{version["version"]}-便携版.zip'
    temp=out.with_suffix('.zip.tmp')
    with zipfile.ZipFile(temp,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in sorted(STAGING.rglob('*')):
            if p.is_file():z.write(p,Path('TarkovLocal')/p.relative_to(STAGING))
    temp.replace(out)
    with zipfile.ZipFile(out) as z:
        if z.testzip() is not None:raise ValueError('压缩包校验失败')
        assert len(z.namelist())==len(files)+1
    checksum=out.with_suffix('.sha256');checksum.write_text(sha(out)+'  '+out.name+'\n',encoding='utf8')
    report=dict(version=version['version'],root_entries=sorted(TOP),files=len(files)+1,bytes=out.stat().st_size,archive=str(out),staging=str(STAGING),sha256=sha(out))
    (ROOT/'work'/'release-package-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({k:v for k,v in report.items() if k!='removed_unreferenced_assets'},ensure_ascii=False))
    return out

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--dist',type=Path,default=ROOT/'work'/'dist'/'TarkovLocal');parser.add_argument('--validate',type=Path)
    args=parser.parse_args()
    if args.validate:validate(args.validate);print('发行目录检查通过')
    else:package(args.dist)
