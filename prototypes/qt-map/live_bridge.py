"""Qt-facing state for maps and explicitly selected, read-only game inputs."""
import json,queue,os,re,threading
from pathlib import Path
from PySide6 import QtCore,QtGui
from location_io import Inputs
from team_controller import TeamController
from runtime_services import RuntimeServices
from map_features import MapFeatures
from motion import Motion
from first_use import FirstUse
from imported_map import ImportedMap, OVERVIEW, STYLE_NAMES, install_package
from task_controller import TaskBook
from task_catalog import TASK_MODES
from map_catalog import builtin_maps, log_target
from package_filters import PackageFilters
from package_photos import PackagePhotos
from package_rules import selection_matches
from official_tasks import local_task_library, read_task_library, save_task_library

from app_paths import DEFAULT_USER as DEFAULT_DATA,INSTALL,VERSION

class Bridge(QtCore.QObject):
    sceneDataChanged=QtCore.Signal()
    positionChanged=QtCore.Signal()
    statusChanged=QtCore.Signal()
    optionsChanged=QtCore.Signal()
    uiRequest=QtCore.Signal(str)
    workChanged=QtCore.Signal()
    poiChanged=QtCore.Signal()
    detailChanged=QtCore.Signal()
    galleryChanged=QtCore.Signal()
    pointFocusRequested=QtCore.Signal(float,float)
    packageChanged=QtCore.Signal()
    packageFinished=QtCore.Signal(object,str)
    taskLibraryFinished=QtCore.Signal(object,str)
    packagePointLocated=QtCore.Signal(str,float,float)
    taskPointLocated=QtCore.Signal(str,float,float)
    taskObjectiveOpened=QtCore.Signal()
    def __init__(self,enable_inputs=True,data_dir=None):
        super().__init__();self._motion=Motion(self);self.meta=[];self.config_path=Path(data_dir or DEFAULT_DATA).resolve()/'settings.json';self.config={};self.raw=None;self.last_log_map=None;self.input_error='';self.log_status='未选择游戏日志目录';self.click_through=False
        self._package=None;self._package_busy=False;self._package_message='';self._closed=False
        self.task_library,self._task_library_message=local_task_library(self.config_path.parent)
        self._task_library_busy=False
        self._package_filters=PackageFilters(self)
        self._package_photos=PackagePhotos(self)
        self._package_photos.changed.connect(self.workChanged.emit)
        self.packageFinished.connect(self.finish_package_import)
        self.taskLibraryFinished.connect(self.finish_task_library_import)
        fresh=not self.config_path.exists()
        if enable_inputs:
            try:self.config=json.loads(self.config_path.read_text(encoding='utf8'))
            except (OSError,ValueError):pass
        for option,value in dict(auto_delete_screenshots=True,raid_sounds=True,auto_map=True).items():self.config.setdefault(option,value)
        self.config.setdefault('first_use_pending',fresh)
        self.data=dict(key='',title='',floorId='',floorName='',floors=[],width=1,height=1,
                       bounds=[[0,0],[1,1]],svgUrl='',rasterUrl='',focusX=.5,focusY=.5,points=[])
        self.position=dict(valid=False,demo=False)
        self.inputs=Inputs() if enable_inputs else None
        self.poll=QtCore.QTimer(self);self.poll.timeout.connect(self.poll_inputs)
        if self.inputs:
            if self.config.get('screenshot_folder'):self.inputs.select_shots(self.config['screenshot_folder'])
            if self.config.get('log_folder'):self.inputs.select_logs(self.config['log_folder']);self.log_status='正在监听游戏日志'
            self.poll.start(100)
        self.age_timer=QtCore.QTimer(self);self.age_timer.timeout.connect(self.statusChanged.emit);self.age_timer.start(1000)
        self._mode=self.config.get('game_mode','pve');self._mode=self._mode if self._mode in ('pve','pvp') else 'pve'
        self._query='';self._points=[];self._filters=[];self._selected='';self._gallery='';self._detail={};self._gallery_data={};self._task_focus=''
        self._task_book=TaskBook(self,enabled=enable_inputs);self._task_book.progressChanged.connect(self.task_progress_changed)
        self._team=TeamController(self)
        self._services=RuntimeServices(self,enable_inputs)
        self._features=MapFeatures(self)
        self.rebuild_points()
        self._first_use=FirstUse(self,fresh,enable_inputs)
        for service in (self._task_book,self._first_use,self._services,self._team,self._features):service.changed.connect(self.workChanged.emit)
        saved=self.config.get('active_map_package','')
        if isinstance(saved,str) and re.fullmatch(r'[a-f0-9]{64}',saved):
            try:self.activate_package(ImportedMap(self.package_store/saved))
            except (OSError,ValueError,KeyError,StopIteration,IndexError,OverflowError) as error:self._package_message='无法恢复地图包：'+str(error)
        self.save()
    @QtCore.Property(QtCore.QObject,constant=True)
    def motion(self):return self._motion
    @QtCore.Property('QVariantMap',notify=workChanged)
    def backgroundWork(self):
        book=self.taskBook;first=self.firstUse.state;runtime=self.services.state;connection=self.team.connectionIndicator
        rows=[dict(name='历史日志',busy=book.history_busy,message=book.history_progress),dict(name='目录检测',busy=first['busy'],message=first['message'] or '尚未检测'),dict(name='截图清理',busy=runtime['busy'],message=runtime['message'] or '无清理任务'),dict(name='联机',busy=connection['pulse'],message=connection['label'])]
        rows.append(dict(name='规划文件',busy=self.features.import_busy,message=self.features.message or '无导入任务'))
        rows.append(dict(name='地图包',busy=self._package_busy,message=self._package_message or '无导入任务'))
        if self._task_library_busy:
            rows.append(dict(name='任务资料包',busy=True,message=self._task_library_message))
        photos=self.packagePhotos.state
        rows.append(dict(name='实景图',busy=photos['busy'],message=photos['message'] or '无实景图任务'))
        active=[r for r in rows if r['busy']]
        return dict(busy=bool(active),count=len(active),message=(active[0]['name']+' · '+active[0]['message']) if active else '无后台任务',rows=rows)
    @QtCore.Property(QtCore.QObject,constant=True)
    def firstUse(self):return self._first_use
    @QtCore.Property(bool,constant=True)
    def headless(self):return os.environ.get('TARKOV_HEADLESS_TEST')=='1'
    @QtCore.Property('QVariantMap',constant=True)
    def upgradeInfo(self):return dict(message=self.config.get('upgrade_message',''),backup=self.config.get('upgrade_backup',''))
    @QtCore.Property(str,constant=True)
    def appVersion(self):return VERSION
    @QtCore.Slot(str)
    def openDocument(self,name):
        if name in ('使用说明','更新日志'):
            QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(INSTALL/(name+'.html'))))
    @QtCore.Property(QtCore.QObject,constant=True)
    def taskBook(self):return self._task_book
    @QtCore.Property(QtCore.QObject,constant=True)
    def team(self):return self._team
    @QtCore.Property(QtCore.QObject,constant=True)
    def services(self):return self._services
    @QtCore.Property(QtCore.QObject,constant=True)
    def features(self):return self._features
    @QtCore.Property('QVariantList',notify=packageChanged)
    def mapOptions(self):
        if self._package:return [dict(key=key,name=row['name']) for key,row in self._package.maps.items()]
        return []
    @property
    def package_store(self):return self.config_path.parent/'map-packages'
    @QtCore.Property('QVariantMap',notify=packageChanged)
    def packageState(self):
        return dict(active=self._package is not None,busy=self._package_busy,message=self._package_message)
    @QtCore.Property('QVariantMap',notify=workChanged)
    def taskLibraryState(self):
        return dict(version=self.task_library['dataVersion'] or '尚未导入',active=bool(self.task_library['dataVersion']),busy=self._task_library_busy,
                    message=self._task_library_message)
    @QtCore.Property(QtCore.QObject,constant=True)
    def packageFilters(self):return self._package_filters
    @QtCore.Property(QtCore.QObject,constant=True)
    def packagePhotos(self):return self._package_photos
    def announce_package(self):
        self.packageChanged.emit();self.workChanged.emit()
    @QtCore.Slot(str)
    def importMapPackage(self,value):
        if self._package_busy or self._task_library_busy:return
        if self._team.active:
            self._package_message='导入前请先离开联机房间';self.announce_package();return
        url=QtCore.QUrl(value)
        path=Path(url.toLocalFile() if url.isLocalFile() else value)
        store=self.package_store;style=self.config.get('map_package_style','abstract')
        self._package_busy=True;self._package_message='正在校验地图包';self.announce_package()
        def run():
            try:
                package=install_package(path,store);package.preferred_style=style
                view=package.view();result=(package,view,package.markers(''));error=''
            except Exception as exc:result,error=None,str(exc)
            if not self._closed:self.packageFinished.emit(result,error)
        threading.Thread(target=run,daemon=True,name='map-package-import').start()

    @QtCore.Slot(str)
    def importTaskLibrary(self,value):
        if self._task_library_busy or self._package_busy:
            return
        if self._team.active:
            self._task_library_message='导入前请先离开联机房间'
            self.workChanged.emit()
            return
        url=QtCore.QUrl(value)
        path=Path(url.toLocalFile() if url.isLocalFile() else value)
        self._task_library_busy=True
        self._task_library_message='正在校验任务资料包'
        self.workChanged.emit()
        def run():
            try:
                result=read_task_library(path)
                error=''
            except (OSError,ValueError,RuntimeError,NotImplementedError) as exc:
                result,error=None,str(exc)
            if not self._closed:
                self.taskLibraryFinished.emit(result,error)
        threading.Thread(target=run,daemon=True,name='task-library-import').start()

    @QtCore.Slot(object,str)
    def finish_task_library_import(self,result,error):
        if self._closed:
            return
        self._task_library_busy=False
        if self._team.active:
            error='请先离开联机房间'
        if not error:
            library,data=result
            try:
                save_task_library(self.config_path.parent,data)
            except OSError as exc:
                error=str(exc)
            else:
                self.task_library=library
                self._task_book.catalog=library
                if self._package:
                    self.index_task_progress()
                    self.rebuild_points()
                self._task_book.refresh()
        self._task_library_message='任务资料包导入失败：'+error if error else '任务资料包已导入'
        self.workChanged.emit()
    @QtCore.Slot(object,str)
    def finish_package_import(self,result,error):
        if self._closed:return
        self._package_busy=False
        if error:
            self._package_message='地图包导入失败\n'+error
        elif self._team.active:
            self._package_message='无法切换地图包：请先离开联机房间'
        else:
            try:self.activate_package(*result)
            except (OSError,ValueError,KeyError,StopIteration,IndexError,OverflowError) as exc:self._package_message='地图包导入失败：'+str(exc)
        self.announce_package()
    def activate_package(self,package,view=None,projected=None):
        if view is None:
            package.preferred_style=self.config.get('map_package_style','abstract')
            view=package.view();projected=package.markers('')
        previous=self.config.get('active_map_package')
        self.config['active_map_package']=package.folder.name
        try:self.save()
        except OSError:
            if previous is None:self.config.pop('active_map_package',None)
            else:self.config['active_map_package']=previous
            raise
        self._team.setTool('pan');self._features.clearTarget()
        self.clearDetails();self.closeGallery()
        self._package=package;self.data=view;self._query='';self.raw=None
        self.index_task_progress()
        self._package_filters.activate()
        self._package_message=package.count_summary()
        selected=self._package_filters.loot_selection()[0]
        needs_filter=self._package_filters.state['plan'] or selected is not None or self.progress_tasks()
        self.refresh_package(view,None if needs_filter else projected)
    def refresh_package(self,view=None,projected=None):
        self.data=view if view is not None else self._package.view()
        self.rebuild_points(projected);self.sceneDataChanged.emit();self.publish_position();self.statusChanged.emit()
        self._task_book.refresh_map_links()
    @QtCore.Slot(str)
    def selectPackageScene(self,ident):
        if self._package and (self._package.mode,ident) in self._package.selections:
            self._package.scene=ident;self.refresh_package()
    @QtCore.Slot(str)
    def selectPackageStyle(self,ident):
        if self._package and ident in {row['id'] for row in self.data['styleOptions']}:
            if ident in STYLE_NAMES:
                self._package.preferred_style=ident;self.config['map_package_style']=ident;self.save()
            else:self._package.legacy_base=ident
            self.refresh_package()
    @QtCore.Slot(str)
    def locatePackagePoint(self,ident):
        self.reveal_package_point(ident,self.packagePointLocated)
    def reveal_package_point(self,ident,signal):
        package=self._package
        if not package or ident not in package.points:return
        point=package.points[ident]
        if not selection_matches(point,package.mode,package.scene):
            self._package_message='当前模式或场景无法显示该关联点';self.announce_package();return
        floors=package.floor_ids(point)
        if package.floor!=OVERVIEW and package.floor not in floors:
            package.floor=floors[0] if floors else OVERVIEW
        self._task_focus=ident if ident in self.progress_tasks() else ''
        self._query='';package.hidden.discard(point.get('type',''));self.refresh_package()
        marker=next((p for p in self._points if p['id']==ident),None)
        loot,_=self._package_filters.loot_selection()
        if marker is None and loot is not None and loot.isdisjoint(point.get('candidateItemIds',())):
            self._package_filters.setEnabled(False)
            marker=next((p for p in self._points if p['id']==ident),None)
        if marker:
            self.selectPoint(ident);signal.emit(ident,marker['mx'],marker['my'])
        return marker is not None
    @QtCore.Property('QVariantMap',notify=sceneDataChanged)
    def sceneData(self):return self.data
    @QtCore.Property('QVariantMap',notify=positionChanged)
    def positionData(self):return self.position
    @QtCore.Property(str,notify=statusChanged)
    def positionStatus(self):
        return '地图包 · 离线浏览' if self._package else '未导入地图包'
    @QtCore.Property(str,notify=statusChanged)
    def logStatus(self):return self.log_status
    @QtCore.Property(str,notify=optionsChanged)
    def screenshotFolder(self):return self.config.get('screenshot_folder','')
    @QtCore.Property(str,notify=optionsChanged)
    def logFolder(self):return self.config.get('log_folder','')
    @QtCore.Property(str,notify=optionsChanged)
    def materialMode(self):return self.config.get('window_material','system')
    @QtCore.Slot(str)
    def setMaterialMode(self,value):
        if value not in ('system','glass','solid'):return
        self.config['window_material']=value;self.save();self.optionsChanged.emit()
    @QtCore.Property(bool,notify=optionsChanged)
    def autoMap(self):return self.config.get('auto_map',True)
    @QtCore.Property(bool,notify=optionsChanged)
    def autoFloor(self):return self.config.get('auto_floor',True)
    @QtCore.Property(bool,notify=optionsChanged)
    def clickThrough(self):return self.click_through
    def save(self):
        if not self.inputs:return
        self.config_path.parent.mkdir(parents=True,exist_ok=True);temp=self.config_path.with_suffix('.tmp');temp.write_text(json.dumps(self.config,ensure_ascii=False,indent=2),encoding='utf8');temp.replace(self.config_path)
    @QtCore.Slot(str)
    def selectMap(self,key):
        if self._package and key in self._package.maps:
            self._package.select_map(key)
            self.clearDetails();self.closeGallery();self.refresh_package()
    @QtCore.Slot(str)
    def selectFloor(self,ident):
        if self._package and (ident==OVERVIEW or ident in self._package.floors):
            self._package.floor=ident;self.refresh_package()
    @QtCore.Slot(bool)
    def setAutoMap(self,value):self.config['auto_map']=value;self.optionsChanged.emit();self.save()
    @QtCore.Slot(bool)
    def setAutoFloor(self,value):self.config['auto_floor']=value;self.optionsChanged.emit();self.save()
    def folder(self,value):
        url=QtCore.QUrl(value);path=Path(url.toLocalFile() if url.isLocalFile() else value)
        if not path.is_dir():raise ValueError('选择的目录不存在')
        return str(path.resolve())
    @QtCore.Slot(str)
    def setScreenshotFolder(self,value):
        try:path=self.folder(value)
        except ValueError as error:self.input_error=str(error);self.statusChanged.emit();return
        self.config['screenshot_folder']=path;self.raw=None;self.position=dict(valid=False,demo=False);self.positionChanged.emit();self.input_error=''
        if self.inputs:self.inputs.select_shots(path)
        self.optionsChanged.emit();self.statusChanged.emit();self.save()
    @QtCore.Slot(str)
    def setLogFolder(self,value):
        try:path=self.folder(value)
        except ValueError as error:self.log_status=str(error);self.statusChanged.emit();return
        self.config['log_folder']=path;self.log_status='正在监听游戏日志'
        if self.inputs:self.inputs.select_logs(path)
        self._task_book.select_logs(path)
        self.optionsChanged.emit();self.statusChanged.emit();self.save()
    def publish_position(self):
        self.position=dict(valid=False,demo=False)
        self.positionChanged.emit()
    def follow_log_map(self, identifier, mode):
        target=log_target(identifier)
        self.last_log_map=target[0] if target else None
        if not target:
            self.log_status='日志地图未识别：'+identifier
            return
        map_id,scene_id=target
        self.log_status='日志识别地图：'+builtin_maps()[map_id]['name']
        if self.autoMap and self._package and self._package.select_log_map(map_id,scene_id,mode):
            self.clearDetails()
            self.closeGallery()
            self.refresh_package()
    def poll_inputs(self):
        if not self.inputs:return
        pending=[]
        while not self.inputs.events.empty():
            try:pending.append(self.inputs.events.get_nowait())
            except queue.Empty:break
        # Use the latest log context before consuming screenshots from this cycle.
        latest_map=next((payload for kind,generation,payload in reversed(pending)
                         if kind=='map' and generation==self.inputs.log_generation),None)
        if latest_map:self.follow_log_map(*latest_map)
        for kind,generation,payload in pending:
            if kind=='position' and generation==self.inputs.shot_generation:
                if self._package:self._package_photos.consume(payload)
            elif kind=='shot_status' and generation==self.inputs.shot_generation:self.input_error=payload if '失败' in payload else ''
            elif kind=='log_status' and generation==self.inputs.log_generation:self.log_status=payload
        if pending:self.statusChanged.emit()
    @QtCore.Slot()
    def toggleHud(self):
        if self._package:self.uiRequest.emit('hud')
    @QtCore.Slot()
    def toggleClickThrough(self):self.uiRequest.emit('passthrough')
    def close(self):
        self._closed=True
        self._package_photos.close()
        self.poll.stop();self.age_timer.stop();self._motion.close();self._features.close()
        if self.inputs:self.inputs.close()
        if hasattr(self,'_task_book'):self._task_book.close()
        if hasattr(self,'_team'):self._team.close()
        if hasattr(self,'_services'):self._services.close()
        if hasattr(self,'_first_use'):self._first_use.close()

    @QtCore.Property('QVariantList',notify=poiChanged)
    def pointsData(self):return self._points
    @QtCore.Property('QVariantList',notify=poiChanged)
    def filterOptions(self):return self._filters
    @QtCore.Property('QVariantList',notify=poiChanged)
    def categoryRows(self):
        if self._package:return self._package.category_rows(self._filters)
        return []
    @QtCore.Slot('QVariantList',bool,bool)
    def setCategoryRows(self, kinds, enabled, cross):
        if not kinds or not self._package:return
        target=self._package.cross if cross else self._package.hidden
        if enabled==cross:target.update(kinds)
        else:target.difference_update(kinds)
        self.rebuild_points()
    @QtCore.Property(str,notify=poiChanged)
    def gameMode(self):
        if self._package:return self._package.mode_names.get(self._package.mode,{}).get('name',self._package.mode or '')
        return self._mode.upper()
    @QtCore.Property(str,notify=poiChanged)
    def searchText(self):return self._query
    @QtCore.Property(str,notify=detailChanged)
    def selectedPointId(self):return self._selected
    @QtCore.Property('QVariantMap',notify=detailChanged)
    def pointDetails(self):return self._detail
    @QtCore.Property('QVariantMap',notify=galleryChanged)
    def galleryData(self):return self._gallery_data
    def task_progress_changed(self):
        self._task_focus=''
        self.rebuild_points()
    def task_display_mode(self):
        return (self._package.mode or self._task_book.mode) if self._package else None
    def index_task_progress(self):
        self._progress_index={
            mode:self._package.task_progress_index(lambda task:self._task_book.objectives(task,mode))
            for mode in TASK_MODES
        }
    def progress_tasks(self):
        return self._progress_index.get(self.task_display_mode(),{}) if self._package else {}
    @QtCore.Property(bool,notify=poiChanged)
    def hasTaskProgress(self):
        return bool(self.progress_tasks())
    def task_marker_visible(self,ident):
        mode=self.task_display_mode()
        if ident==self._task_focus:return True
        tasks=self.progress_tasks().get(ident)
        return not tasks or any(self._task_book.point_visible(mode,task_id) for task_id in tasks)
    def rebuild_points(self,projected=None):
        if self._package:
            self._points,self._filters=projected if projected is not None else self._package.markers(
                self._query,*self._package_filters.loot_selection(),task_visible=self.task_marker_visible)
            visible={point['id'] for point in self._points}
            if self._selected and self._selected not in visible:self.clearDetails(False)
            elif self._selected:self._detail=self.make_detail(self._selected);self.detailChanged.emit()
            if self._gallery not in visible:self.closeGallery()
            self.poiChanged.emit();self._task_book.mapCountsChanged.emit();return
        self._points=[];self._filters=[]
        self.poiChanged.emit()
    @QtCore.Slot(str)
    def setGameMode(self,mode):
        if self._package:
            if mode in {key for key,_ in self._package.selections}:
                self._package.select_mode(mode);self.refresh_package()
            return
        self.setTaskMode(mode)
    @QtCore.Slot(str)
    def setTaskMode(self,mode):
        mode=mode.lower()
        if mode not in TASK_MODES or mode==self._task_book.mode:return
        game_mode_changed=mode!='season' and mode!=self._mode
        if game_mode_changed and self._team.active:
            self._team.error='房间内必须保持相同模式，请先离开房间';self._team.changed.emit();self.poiChanged.emit();return
        if game_mode_changed:
            self._mode=mode;self.config['game_mode']=mode;self._team.scope_changed();self._features.scope_changed()
        self.config['task_mode']=mode;self._task_book.invalidate_scope();self.rebuild_points();self.save()
    @QtCore.Slot()
    def resetFilters(self):
        self._query=''
        if self._package:
            self._task_focus=''
            self.config['task_only_active']=False
            self._package.hidden.clear()
            self._package_filters.reset_plan(clear_loot=True)
            self.save();self._task_book.changed.emit()
            self.rebuild_points()

    @QtCore.Slot(str)
    def setSearchText(self,text):
        if self._query==text:return
        self._query=text;self.rebuild_points()
    @QtCore.Slot(str,bool)
    def setKindEnabled(self,kind,enabled):
        self.setCategoryRows([kind],enabled,False)
    @QtCore.Slot(str,bool)
    def setCrossFloor(self,kind,enabled):
        self.setCategoryRows([kind],enabled,True)
    @QtCore.Slot(str)
    def setPreset(self,preset):
        if self._package:
            self._package.hidden={p.get('type','') for p in self._package.points.values()} if preset=='none' else set()
            self._package_filters.reset_plan()
            self.rebuild_points()
    def make_detail(self,ident):
        if not self._package:return {}
        marker=next((p for p in self._points if p['id']==ident),None)
        if not marker:return {}
        detail=self._package.detail(ident,marker)
        mode=self.task_display_mode()
        available=self._task_book.catalog['modes'].get(mode,{})
        objectives=[]
        for ref in self._package.points[ident].get('taskObjectives',()):
            task=available.get(ref['taskId'])
            goal=task.get('objective_ids',{}).get(ref['objectiveId']) if task else None
            if goal:
                objectives.append(dict(ref,label=' · '.join((task['name'],goal['name'])),canOpen=True))
        detail['taskObjectiveRows']=objectives
        detail['taskObjectives']=[row['label'] for row in objectives]
        return self._package_photos.detail(ident,detail)
    @QtCore.Slot(str)
    def selectPoint(self,ident):
        detail=self.make_detail(ident)
        if not detail:return
        if self._task_focus and self._task_focus!=ident:
            self._task_focus=''
            self.rebuild_points()
        self._selected=ident;self._detail=detail;self.detailChanged.emit()
    @QtCore.Slot()
    def clearDetails(self,update=True):
        focused=bool(self._selected and self._selected==self._task_focus)
        if focused:self._task_focus=''
        self._selected='';self._detail={};self.detailChanged.emit()
        if focused and update:self.rebuild_points()
    @QtCore.Slot(str)
    def openGallery(self,ident):
        detail=self.make_detail(ident)
        if not detail or not detail['images']:return
        self._gallery=ident;self._gallery_data=detail;self.galleryChanged.emit()
    @QtCore.Slot()
    def closeGallery(self):self._gallery='';self._gallery_data={};self.galleryChanged.emit()
    @QtCore.Slot()
    def images_changed(self):
        if self._selected:self._detail=self.make_detail(self._selected);self.detailChanged.emit()
        if self._gallery:self._gallery_data=self.make_detail(self._gallery);self.galleryChanged.emit()
    @QtCore.Slot(float,float,float,float,str,result='QVariantMap')
    def panelPosition(self,x,y,w,h,preferred=''):
        screen=QtGui.QGuiApplication.screenAt(QtCore.QPoint(int(x),int(y))) or QtGui.QGuiApplication.primaryScreen();rect=screen.availableGeometry()
        from panel_placement import place
        return place(x,y,w,h,(rect.left(),rect.top(),rect.left()+rect.width(),rect.top()+rect.height()),preferred)

    def task_locations(self,task_id,objective_id,mode):
        if not self._package:return []
        goals=self._task_book.objectives(task_id,mode)
        return self._package.task_locations(task_id,{objective_id} & goals.keys() if objective_id else goals,mode)

    def task_package_identity(self):
        return self._package,id(self.task_library)

    def reveal_task_categories(self,ids,mode):
        package=self._package
        if package and self.task_display_mode()==mode:
            progress=self.progress_tasks()
            kinds={p.get('type','') for ident in ids for p in package.task_points.get(ident,())
                   if ident in progress.get(p['id'],())}
            if package.hidden & kinds:
                package.hidden.difference_update(kinds)
                self._package_filters.reset_plan()
                self.rebuild_points()

    def task_ready_points(self,ready_tasks,mode):
        package=self._package
        if not package or self.task_display_mode()!=mode:return {}
        progress=self.progress_tasks()
        return {point['id']:progress[point['id']] & ready_tasks
                for ident in ready_tasks for point in package.task_points.get(ident,())
                if package.map_id(point)==package.map and
                ident in progress.get(point['id'],()) and package.marker_context(point)}

    def locate_task_point(self,location):
        package=self._package
        if not package:return False
        if package.map!=location['map']:package.select_map(location['map'])
        package.mode,package.scene,package.floor=location['mode'],location['scene'],location['floor']
        self.closeGallery()
        return self.reveal_package_point(location['id'],self.taskPointLocated)

    @QtCore.Slot(str,str)
    def openTaskObjective(self,task_id,objective_id):
        mode=self.task_display_mode() or self._task_book.mode
        if task_id not in self._task_book.tasks(mode) or objective_id not in self._task_book.objectives(task_id,mode):return
        self.setTaskMode(mode)
        if self._task_book.mode==mode and self._task_book.select_objective(task_id,objective_id):
            self.taskObjectiveOpened.emit()

    def points_catalog(self,mode):
        return {}
