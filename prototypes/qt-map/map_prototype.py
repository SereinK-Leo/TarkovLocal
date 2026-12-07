"""Desktop map UI with hidden verification and benchmark entry points."""
if __name__=='__main__':
    from launch import launch
    raise SystemExit(launch())

import argparse,json,os,statistics,sys,time
from pathlib import Path
os.environ.setdefault('QT_QUICK_CONTROLS_STYLE','Basic')
from PySide6 import QtCore,QtGui,QtQml,QtQuick,QtWidgets
from app_paths import UI_ROOT as ROOT,REPORTS

from live_bridge import Bridge
import scene_overlay

def main(instance=None):
    parser=argparse.ArgumentParser();parser.add_argument('--benchmark',action='store_true');parser.add_argument('--data-dir');parser.add_argument('--self-test',action='store_true');parser.add_argument('--headless',action='store_true');parser.add_argument('--report');parser.add_argument('--material-preview',choices=['system','glass','solid']);args=parser.parse_args()
    # D3D composition is required for translucent client pixels over DWM Mica.
    # Do not enable this on offscreen, OpenGL, Vulkan, or software backends.
    if sys.platform=='win32' and os.environ.get('QT_QPA_PLATFORM','windows')=='windows' and os.environ.get('QT_QUICK_BACKEND')!='software' and os.environ.get('QSG_RHI_BACKEND','d3d11') in ('d3d11','d3d12'):
        os.environ.setdefault('QSG_RHI_BACKEND','d3d11')
        os.environ['QT_QPA_DISABLE_REDIRECTION_SURFACE']='1'
    app=QtWidgets.QApplication(sys.argv)
    from native_theme import configure
    configure(app,ROOT/'app_icon.ico')
    app.setFont(QtGui.QFont('Microsoft YaHei UI',10));bridge=Bridge(enable_inputs=not (args.benchmark or args.self_test),data_dir=args.data_dir);bridge.preview_material=args.material_preview;app._native_theme.bind(bridge);app.aboutToQuit.connect(bridge.close);engine=QtQml.QQmlApplicationEngine();warnings=[]
    engine.rootContext().setContextProperty('appMotion',bridge.motion)
    engine.warnings.connect(lambda items:warnings.extend(i.toString() for i in items if i.toString() not in warnings and len(warnings)<40));engine.setInitialProperties({'backend':bridge})
    engine.load(QtCore.QUrl.fromLocalFile(str(ROOT/'MapPrototype.qml')))
    if not engine.rootObjects():print(warnings);return 1
    window=engine.rootObjects()[0];hud=window.findChild(QtQuick.QQuickWindow,'prototypeHud');frames=[];recording=False;started=0;results=[];deadline=time.perf_counter()+60
    if instance:
        from desktop_tray import DesktopTray
        tray=DesktopTray(app,window,hud,bridge)
        window.setProperty('desktopTray',tray)
        app.setQuitOnLastWindowClosed(False)
        instance.bind(tray)
    def ui_request(action):
        if not hud:return
        if action=='hud':hud.setVisible(not hud.isVisible())
        elif action=='passthrough':
            visible=hud.isVisible();bridge.click_through=not bridge.click_through
            hud.setFlag(QtCore.Qt.WindowTransparentForInput,bridge.click_through)
            if visible:hud.show()
            bridge.optionsChanged.emit()
    bridge.uiRequest.connect(ui_request)
    if sys.platform=='win32' and not args.benchmark:
        import ctypes
        pressed={i:False for i in range(112,124)}
        def hotkeys():
            for option,action,default in [('overlay_key','hud','F8'),('passthrough_key','passthrough','F9'),('marker_key','marker','F10')]:
                key=111+int(bridge.config.get(option,default)[1:])
                down=bool(ctypes.windll.user32.GetAsyncKeyState(key)&0x8000)
                if down and not pressed[key]:
                    if action=='marker':bridge.features.markHere()
                    else:ui_request(action)
                pressed[key]=down
        hotkey_timer=QtCore.QTimer(app);hotkey_timer.timeout.connect(hotkeys);hotkey_timer.start(50)
    window.frameSwapped.connect(lambda:frames.append(time.perf_counter()) if recording else None)
    def wait_ready():
        nonlocal recording,started
        if window.property('sceneReady'):
            QtCore.QTimer.singleShot(800,start_benchmark)
        elif time.perf_counter()>deadline:
            REPORTS.mkdir(parents=True,exist_ok=True);(REPORTS/'qt-prototype-failure.json').write_text(json.dumps(dict(warnings=warnings,error='地图加载超时'),ensure_ascii=False),encoding='utf8');app.exit(1)
        else:QtCore.QTimer.singleShot(100,wait_ready)
    def start_benchmark():
        nonlocal recording,started
        frames.clear();recording=True;started=time.perf_counter();window.setProperty('benchmarking',True);QtCore.QTimer.singleShot(4100,finish_case)
    def finish_case():
        nonlocal recording,deadline
        recording=False;window.setProperty('benchmarking',False);intervals=[(b-a)*1000 for a,b in zip(frames,frames[1:])];ordered=sorted(intervals)
        result=dict(map=bridge.data['key'],points=len(bridge.pointsData),frames=len(frames),seconds=round(time.perf_counter()-started,3),mean_frame_ms=round(statistics.mean(intervals),3) if intervals else None,p95_frame_ms=round(ordered[int((len(ordered)-1)*.95)],3) if ordered else None,p99_frame_ms=round(ordered[int((len(ordered)-1)*.99)],3) if ordered else None,max_frame_ms=round(max(intervals),3) if intervals else None,graphics_api=window.rendererInterface().graphicsApi().name)
        results.append(result);REPORTS.mkdir(parents=True,exist_ok=True);window.grabWindow().save(str(REPORTS/(bridge.data['key']+'-qt-main.png')))
        if hud:hud.grabWindow().save(str(REPORTS/(bridge.data['key']+'-qt-hud.png')))
        if len(results)==1:
            bridge.selectMap('streets-of-tarkov');window.setProperty('benchmarkPhase',0);deadline=time.perf_counter()+60;QtCore.QTimer.singleShot(100,wait_ready)
        else:
            report=dict(results=results,qml_warnings=warnings,game_tested=False,production_installation_changed=False)
            (REPORTS/'qt-map-benchmark.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8');print(json.dumps(report,ensure_ascii=False));app.quit()
    if args.self_test:
        from release_check import schedule
        schedule(app,engine,bridge,window,args.report,warnings)
    elif args.benchmark:QtCore.QTimer.singleShot(100,wait_ready)
    return app.exec()
