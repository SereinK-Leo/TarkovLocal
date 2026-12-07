"""Portable desktop entry point; multiprocessing dispatch precedes all startup I/O."""
import argparse,ctypes,json,os,sys,traceback
from contextlib import redirect_stderr,redirect_stdout
from pathlib import Path

def launch():
    # Resolve isolation flags before any module caches its data/resource paths.
    paths=argparse.ArgumentParser(add_help=False,allow_abbrev=False)
    paths.add_argument('--data-dir')
    args,_=paths.parse_known_args()
    if args.data_dir:os.environ['TARKOV_DATA_DIR']=args.data_dir
    checking='--self-test' in sys.argv or '--headless' in sys.argv
    if checking:
        os.environ['TARKOV_HEADLESS_TEST']='1'
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    from app_paths import DEFAULT_USER,DEV_ROOT,REPORTS,FROZEN,SOURCE
    if not FROZEN:
        sys.path[:0] = [str(SOURCE), str(DEV_ROOT / 'standards/map-data/v0.1')]
    profile=Path(args.data_dir or DEFAULT_USER)
    diagnostic=checking or any(arg.partition('=')[0] in ('--benchmark','--material-preview','--help','-h') for arg in sys.argv[1:])
    instance=None
    if sys.platform=='win32' and not diagnostic:
        from desktop_instance import DesktopInstance
        instance=DesktopInstance(args.data_dir)
        if not instance.primary:return 0
    try:
        return run_desktop(instance,profile,checking,FROZEN,REPORTS,SOURCE,args.data_dir)
    finally:
        if instance:instance.close()

def run_desktop(instance,profile,checking,frozen,reports,source,custom_profile):
    log=profile/'logs'/'startup.log' if frozen or custom_profile else reports/'prototype-startup.log'
    log.parent.mkdir(parents=True,exist_ok=True)
    with log.open('w',encoding='utf8',buffering=1) as stream,redirect_stdout(stream),redirect_stderr(stream):
        try:
            from map_prototype import main
            return main(instance)
        except Exception:
            traceback.print_exc()
            if checking and '--report' in sys.argv:
                Path(sys.argv[sys.argv.index('--report')+1]).write_text(json.dumps(dict(ok=False,error=traceback.format_exc())),encoding='utf8')
            if not checking:ctypes.windll.user32.MessageBoxW(None,'启动失败。错误记录：\n'+str(log),'塔科夫本地地图',0x10)
            return 1

if __name__=='__main__':
    import multiprocessing
    multiprocessing.freeze_support()
    sys.exit(launch())
