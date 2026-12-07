"""Keep user media separate from the imported map and attach it by stable IDs."""

from hashlib import sha256
from pathlib import Path
import time

from PySide6 import QtCore

from package_media_share import export_media, import_media, point_key
from personal_photos import PersonalPhotos
from photo_editor import bottom_crop_control


class PackagePhotos(QtCore.QObject):
    changed = QtCore.Signal()
    editorRequested = QtCore.Signal(str, str, 'QVariantList')
    editorFinished = QtCore.Signal()
    editorParked = QtCore.Signal()
    textRequested = QtCore.Signal(str, str)

    def __init__(self, bridge):
        super().__init__(bridge)
        self.bridge = bridge
        self.store = PersonalPhotos(bridge.config_path.parent, self)
        self.store.finished.connect(self.finished)
        self.message = ""
        self.jobs = {}
        self.revision = None
        self.target = None
        self.waiting = None
        self.settling = None
        self.pick_target = None
        self.text_target = None
        self.closed = False

    @property
    def package(self):
        return self.bridge._package

    @QtCore.Property('QVariantMap', notify=changed)
    def state(self):
        draft = self.store.draft(False, revision=self.revision) if self.revision else {}
        return dict(busy=bool(self.jobs or self.settling), waiting=bool(self.waiting), message=self.message,
                    screenshot=draft.get("gameScreenshot", False))

    def notify(self, text):
        self.message = text
        self.changed.emit()

    def dataset(self):
        return self.package.manifest["datasetId"]

    @staticmethod
    def base_id(dataset, image):
        return "photo:" + sha256(point_key(dataset, image).encode()).hexdigest()

    def base_rows(self, ident):
        rows = []
        for link in self.package.photos.get(ident, []):
            image = link["imageId"]
            key = self.base_id(self.dataset(), image)
            rows.append(dict(source=self.package.url(self.package.images[image]["path"]), caption=link.get("caption",""),
                             baseId=key, editId=key, personal=False))
        return rows

    def detail(self, ident, data):
        key=point_key(self.dataset(), ident)
        photos=self.store.gallery(key,self.base_rows(ident))
        drafts=self.store.draft_choices().get(key,[])
        data.update(images=photos, note=self.store.note(key,data["note"]), photoEditable=True,
                    photoDrafts=drafts, canUndoPhoto=self.store.can_undo(key))
        return data

    def point_target(self, ident):
        if self.package and ident in self.package.points:
            return dict(key=point_key(self.dataset(),ident),label=self.package.name(self.package.points[ident]))
        return None

    def start(self, job, kind, text):
        if job:self.jobs[job]=kind
        self.notify(text)

    @QtCore.Slot(str,str)
    def prepareFile(self, ident, photo_id=""):
        target=self.point_target(ident)
        self.pick_target=dict(target,photo_id=photo_id) if target else None

    @QtCore.Slot(str)
    def selectFile(self, url):
        target,self.pick_target=self.pick_target,None
        if not target or self.jobs or self.settling:return
        file=QtCore.QUrl(url)
        if not file.isLocalFile():
            self.notify("请选择本机图片")
            return
        self.start(self.store.stage_file(target["key"],file,label=target["label"],append=not target["photo_id"],
                                         photo_id=target["photo_id"]),"stage","正在读取图片")

    @QtCore.Slot(str,str)
    def editImage(self, ident, photo_id):
        target=self.point_target(ident)
        if not target or self.jobs or self.settling:return
        base_rows=self.base_rows(ident)
        base=next((row for row in base_rows if row["baseId"]==photo_id),None)
        if base:
            job=self.store.edit_base(target["key"],target["label"],photo_id,QtCore.QUrl(base["source"]),
                                     [row["baseId"] for row in base_rows])
        else:
            job=self.store.edit_cover(target["key"],target["label"],photo_id)
        self.start(job,"stage","正在打开原图")

    @QtCore.Slot(str,str,str)
    def photoAction(self, ident, photo_id, action):
        target=self.point_target(ident)
        if not target or self.jobs:return
        key=target["key"]
        base_ids=[row["baseId"] for row in self.base_rows(ident)]
        if action=="undo":job=self.store.undo(key)
        elif action=="remove":job=self.store.remove_photo(key,photo_id)
        elif action=="cover":job=self.store.mark_cover(key,photo_id,base_ids)
        elif action in ("up","down"):job=self.store.move_photo(key,photo_id,-1 if action=="up" else 1,base_ids)
        else:return
        self.start(job,"changed","正在保存图库")

    @QtCore.Slot(str,str,str)
    def editText(self, ident, photo_id, value):
        target=self.point_target(ident)
        if not target:return
        self.text_target=dict(target,photo_id=photo_id,base=self.package.points[ident].get("note",""))
        self.textRequested.emit("图片备注" if photo_id else "点位备注",value)

    @QtCore.Slot(str)
    def saveText(self, value):
        target,self.text_target=self.text_target,None
        if not target:return
        if target["photo_id"]:
            job=self.store.set_caption(target["key"],target["photo_id"],value)
        else:
            changed_from_base=value.strip()!=target["base"]
            job=self.store.set_note(target["key"],value if changed_from_base else "",target["label"],changed_from_base)
        self.start(job,"changed","正在保存备注")

    def wait_for_shot(self,target):
        if self.settling:return False
        if not self.bridge.inputs or not self.bridge.screenshotFolder:
            self.notify("请先在设置中指定游戏截图目录")
            return False
        self.waiting=dict(target,after=time.time_ns(),folder=self.bridge.screenshotFolder)
        self.notify("等待游戏截图")
        return True

    @QtCore.Slot(str)
    def arm(self, ident):
        target=self.point_target(ident)
        if target and not self.jobs:
            self.wait_for_shot(dict(target,append=True))

    @QtCore.Slot(str,str)
    def armForPhoto(self, ident, photo_id):
        target=self.point_target(ident)
        if target and not self.jobs:
            self.wait_for_shot(dict(target,append=False,photoId=photo_id))

    @QtCore.Slot()
    def cancelCapture(self):
        self.waiting=None
        self.settling=None
        self.notify("已取消等待截图")

    def consume(self, position):
        target=self.waiting
        if (not target or self.jobs or position.get("screenshotFolder")!=target["folder"]
                or position.get("screenshotStamp",0)<target["after"]):
            return
        self.waiting=None
        self.settling=target
        self.notify("正在读取游戏截图")
        QtCore.QTimer.singleShot(450,self,lambda:self.stage_capture(target,position))

    def stage_capture(self,target,position):
        if self.closed or self.settling is not target:return
        self.settling=None
        path=Path(position["screenshotFolder"])/position["screenshotName"]
        try:
            info=path.stat()
            if position.get("screenshotIdentity") and position["screenshotIdentity"]!=info.st_ino:
                raise OSError("截图已被替换")
            position=dict(position,screenshotStamp=info.st_mtime_ns,screenshotSize=info.st_size)
        except OSError as error:
            self.notify("截图未能读取："+str(error))
            return
        job=self.store.stage_file(target["key"],path,screenshot=position,label=target["label"],
                                  append=target.get("append",True),photo_id=target.get("photoId",""),
                                  replace_revision=target.get("revision"))
        self.start(job,"stage","正在读取游戏截图")

    @QtCore.Slot()
    def retake(self):
        draft=self.store.draft(False,revision=self.revision) if self.revision else {}
        if draft.get("gameScreenshot") and self.wait_for_shot(draft):
            self.editorParked.emit()

    @QtCore.Slot(str,str)
    def resume(self, ident, revision):
        target=self.point_target(ident)
        if target:
            self.open_draft(revision,target["key"])

    def open_draft(self, revision, key):
        draft=self.store.draft(revision=revision,key=key)
        if draft:
            self.revision=revision
            self.changed.emit()
            self.editorRequested.emit(draft["source"],draft["label"],draft["marks"])

    @QtCore.Slot('QVariantList',result='QVariantMap')
    def bottomCrop(self, marks):return bottom_crop_control(marks)

    @QtCore.Slot('QVariantList')
    def remember(self, marks):
        if self.revision and not self.jobs:
            self.store.update_draft(marks,self.revision)

    @QtCore.Slot('QVariantList')
    def commit(self, marks):
        if self.revision and not self.jobs:
            self.start(self.store.commit_draft(marks,self.revision),"save","正在保存实景图")

    @QtCore.Slot('QVariantList')
    def saveAndContinue(self, marks):
        if self.jobs or self.settling:return
        draft=self.store.draft(False,revision=self.revision) if self.revision else {}
        if draft.get("gameScreenshot"):
            self.target=dict(key=draft["key"],label=draft["label"],append=True)
        self.commit(marks)

    @QtCore.Slot()
    def discard(self):
        if self.revision and not self.jobs:
            self.start(self.store.discard_draft(self.revision),"discard","正在丢弃草稿")

    @QtCore.Slot(str,str,bool)
    def share(self, path, ident, importing):
        if not self.package or self.jobs:return
        url=QtCore.QUrl(path)
        if not url.isLocalFile():
            self.notify("请选择本机 ZIP 文件");return
        dataset=self.dataset()
        allowed={point:[row["baseId"] for row in self.base_rows(point)]
                 for point in self.package.points if importing or not ident or point==ident}
        work=import_media if importing else export_media
        job=self.store._submit("",work,self.store._store,dataset,allowed,Path(url.toLocalFile()))
        self.start(job,"share","正在导入分享包" if importing else "正在导出分享包")

    def finished(self,job,key,error,result):
        action=self.jobs.pop(job,None)
        if error:
            self.target=None
            self.notify("操作失败："+error);return
        if not action:return
        if action=="stage":
            self.notify("实景图草稿已就绪")
            self.bridge.images_changed()
            self.open_draft(result,key)
        elif action in ("save","discard"):
            self.revision=None
            self.editorFinished.emit()
            self.notify("实景图已保存" if action=="save" else "已丢弃草稿")
            self.bridge.images_changed()
            target,self.target=self.target,None
            if target and action=="save":self.wait_for_shot(target)
        else:
            self.notify(result if action=="share" else "已保存")
            self.bridge.images_changed()

    def close(self):
        self.closed=True
        self.store.close()
