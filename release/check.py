"""Verify a fresh ZIP extraction, isolated from the development tree and personal data."""
from pathlib import Path
import argparse,json,os,subprocess,tempfile,zipfile,ctypes
from package import ROOT,validate,sha

def seed_legacy_map_pointer(data):
    store=data/'poi_updates'
    store.mkdir(parents=True)
    (store/'active.json').write_text('{"id":"legacy-profile","sha256":"legacy-map"}',encoding='utf8')


def check(archive):
    if os.name=='nt':ctypes.windll.kernel32.SetErrorMode(0x8003)
    report_path=ROOT/'work'/'clean-release-checks.json';results=[]
    qa_root=ROOT/'work'/'release-qa';qa_root.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='中文路径 空格-',dir=qa_root) as temp:
        temp=Path(temp)
        with zipfile.ZipFile(archive) as z:
            for name in z.namelist():
                dest=(temp/name).resolve()
                if not dest.is_relative_to(temp.resolve()):raise ValueError('压缩包路径不安全')
            z.extractall(temp)
        app=temp/'TarkovLocal';validate(app)
        manifest=json.loads((app/'_internal'/'release-manifest.json').read_text(encoding='utf8'))
        for name,digest in manifest['files'].items():
            if sha(app/name)!=digest:raise ValueError('ZIP 内容校验失败：'+name)
        env=os.environ.copy();data=temp/'isolated_user_data';shots=temp/'shots';data.mkdir();shots.mkdir()
        (data/'settings.json').write_text(json.dumps(dict(folder=str(shots),game_mode='pve')),encoding='utf8')
        env.update(TARKOV_DATA_DIR=str(data),TARKOV_GUI_TEST='1',TEMP=str(temp),TMP=str(temp))
        env.update(TARKOV_HEADLESS_TEST='1',QT_QPA_PLATFORM='offscreen')
        upgrade_data=temp/'isolated_upgrade_data'
        seed_legacy_map_pointer(upgrade_data)
        for name,profile in [('self-test',data),('legacy-map-pointer-ignored',upgrade_data)]:
            report=temp/(name+'.json')
            proc=subprocess.run([str(app/'TarkovLocal.exe'),'--self-test','--report',str(report),'--headless','--data-dir',str(profile)],cwd=app,env=dict(env,TARKOV_DATA_DIR=str(profile)),capture_output=True,timeout=180,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            result=json.loads(report.read_text(encoding='utf8')) if report.is_file() else dict(error=proc.stderr.decode('utf8',errors='replace')[:1000])
            results.append(dict(check=name,exit_code=proc.returncode,result=result))
            if proc.returncode or not result.get('ok'):raise RuntimeError(json.dumps(results,ensure_ascii=False))
            if not result.get('hidden_verification') or not result['checks'].get('all_windows_hidden'):raise ValueError('Qt 测试未保持隐藏')
            if name=='legacy-map-pointer-ignored' and not (result['checks'].get('empty_maps_startup') and result['checks'].get('old_map_pointer_untouched')):
                raise ValueError('旧快照干扰了纯净启动')
        if (app/'user_data').exists():raise ValueError('测试未正确隔离个人数据')
    report_path.write_text(json.dumps(dict(ok=True,archive=str(archive),archive_sha256=sha(archive),fresh_zip_extraction=True,isolated_personal_data=True,checks=results),ensure_ascii=False,indent=2),encoding='utf8')
    print('ZIP 解压验证通过：'+', '.join(row['check'] for row in results))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('archive',type=Path,nargs='?');args=p.parse_args()
    version=json.loads((ROOT/'release'/'version.json').read_text(encoding='utf8'))['version']
    check(args.archive or ROOT/'outputs'/f'TarkovLocal-{version}-便携版.zip')
