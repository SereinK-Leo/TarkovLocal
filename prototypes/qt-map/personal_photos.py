"""Keep point-linked photo drafts, galleries and their local edit history."""

import copy
import hashlib
import io
import itertools
import json
import os
from pathlib import Path
import re
import stat
import threading
import uuid
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from functools import lru_cache

from PIL import Image, ImageOps
from PySide6.QtCore import QIODevice, QLockFile, QObject, QSaveFile, Qt, QUrl, Signal, Slot


MAX_BYTES = 128 * 1024 * 1024
MAX_PIXELS = 48_000_000
FORMATS = {'JPEG': 'jpg', 'PNG': 'png', 'WEBP': 'webp'}
ASSET = re.compile(r'[0-9a-f]{64}\.(?:jpg|png|webp)')
MAX_NOTE = 4000
BASE_ID = re.compile(r'photo:[a-f0-9]{64}')


def _write(path, data):
    out = QSaveFile(str(path))
    if not out.open(QIODevice.OpenModeFlag.WriteOnly):
        raise OSError(out.errorString())
    if out.write(data) != len(data):
        out.cancelWriting()
        raise OSError(out.errorString())
    if not out.commit():
        raise OSError(out.errorString())


def _key(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 2048:
        raise ValueError('找不到要保存实景图的点位')
    return value


def note_text(value):
    if not isinstance(value, str):
        raise ValueError('备注需要使用纯文本')
    text = value.replace('\r\n', '\n').replace('\r', '\n').strip()
    if len(text) > MAX_NOTE or any(ord(char) < 32 and char not in '\n\t' for char in text):
        raise ValueError('备注限 4000 个字符，且只能使用纯文本')
    return text


def _source_path(value):
    if isinstance(value, QUrl):
        if not value.isLocalFile():
            raise ValueError('请选择本机图片文件')
        return Path(value.toLocalFile())
    return Path(value)


def _file_signature(info):
    return (info.st_size, info.st_mtime_ns, info.st_dev, info.st_ino)


def _read_source(path, screenshot):
    if screenshot is not None:
        name = screenshot.get('screenshotName')
        folder = screenshot.get('screenshotFolder')
        if (not folder or not name or Path(name).name != name or path.is_symlink()
                or path.absolute() != (Path(folder) / name).absolute()):
            raise ValueError('截图文件与游戏定位记录不一致')
    with path.open('rb') as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= MAX_BYTES:
            raise ValueError('请选择大小在 128 MB 以内的图片')
        if screenshot is not None:
            identity = screenshot.get('screenshotIdentity')
            if (screenshot.get('screenshotStamp') != before.st_mtime_ns
                    or screenshot.get('screenshotSize') != before.st_size
                    or identity and identity != before.st_ino):
                raise ValueError('截图已发生变化，请重新截图')
        data = stream.read(before.st_size + 1)
        if (len(data) != before.st_size or _file_signature(before) != _file_signature(os.fstat(stream.fileno()))
                or _file_signature(before) != _file_signature(path.stat())):
            raise ValueError('图片仍在写入或已被替换，请重试')
    return data, validated_format(data)


def validated_format(data):
    if not 0 < len(data) <= MAX_BYTES:
        raise ValueError('请选择大小在 128 MB 以内的图片')
    try:
        with Image.open(io.BytesIO(data)) as image:
            extension = FORMATS.get(image.format)
            if not extension:
                raise ValueError('请选择 PNG、JPEG 或 WebP 图片')
            if image.width * image.height > MAX_PIXELS:
                raise ValueError('图片超过 4800 万像素，请先缩小尺寸')
            if getattr(image, 'is_animated', False):
                raise ValueError('请使用静态图片')
            image.verify()
        with Image.open(io.BytesIO(data)) as image:
            image.load()
    except (OSError, SyntaxError, Image.DecompressionBombError) as error:
        raise ValueError('无法完整读取图片，请检查图片文件') from error
    return extension


def _asset_name(data, extension):
    return f'{hashlib.sha256(data).hexdigest()}.{extension}'


def _referenced(index):
    assets = {photo[field] for cover in index['covers'].values() for gallery in cover.values()
              for photo in gallery for field in ('asset', 'original')}
    assets.update(draft['asset'] for draft in index['drafts'].values())
    return assets


def _valid_asset(value):
    return isinstance(value, str) and ASSET.fullmatch(value) is not None


@lru_cache(maxsize=2048)
def _base_photo_id(base_id):
    return uuid.uuid5(uuid.NAMESPACE_URL, 'TarkovLocal/base-photo/' + base_id).hex


def _gallery_order(gallery, base_ids):
    """Fit ordered personal photos around the untouched pictures in this installation."""
    base_slots = {base: index for index, base in enumerate(base_ids, 1)}
    base_for_photo = {_base_photo_id(base): base for base in base_slots}
    replaced = set()
    groups = defaultdict(list)
    slot = 0
    for photo in gallery:
        ident = photo['id']
        base = base_for_photo.get(ident)
        if base:
            replaced.add(base)
        place = photo.get('beforeBase', base)
        preferred = len(base_slots) + 1 if place == 'end' else base_slots.get(place, 0)
        # The player or an incoming sharing package owns the relative personal order.
        slot = max(slot, preferred)
        groups[slot].append(ident)
    order = groups[0]
    for base, i in base_slots.items():
        order.extend(groups[i])
        if base not in replaced:
            order.append(base)
    return order + groups[len(base_slots) + 1]


def _valid_index(index):
    if not isinstance(index, dict) or index.get('schema') not in (2, 3, 4, 5) or not isinstance(index.get('covers'), dict):
        return False
    if index['schema'] >= 3:
        for name in ('notes', 'labels'):
            table = index.get(name)
            if not isinstance(table, dict) or not all(isinstance(v, str) for v in table.values()):
                return False
    captions = index.get('captions', {})
    if not isinstance(captions, dict) or not all(
            isinstance(row, dict) and all(isinstance(value, str) for value in row.values())
            for row in captions.values()):
        return False
    for key, cover in index['covers'].items():
        if (not isinstance(key, str) or not isinstance(cover, dict) or 'current' not in cover
                or cover.keys() - {'current', 'previous'}):
            return False
        for version in cover.values():
            if index['schema'] >= 4:
                if not isinstance(version, list):
                    return False
                photos = version
            else:
                photos = [] if version is None else [version]
            seen = set()
            for photo in photos:
                if not (isinstance(photo, dict) and _valid_asset(photo.get('asset'))
                        and _valid_asset(photo.get('original')) and isinstance(photo.get('marks'), list)):
                    return False
                if index['schema'] >= 4:
                    ident = photo.get('id')
                    if not isinstance(ident, str) or not re.fullmatch('[0-9a-f]{32}', ident) or ident in seen:
                        return False
                    place = photo.get('beforeBase', 'end')
                    if not isinstance(place, str) or (place != 'end' and not BASE_ID.fullmatch(place)):
                        return False
                    seen.add(ident)
    if index['schema'] < 5:
        return 'draft' in index and (index['draft'] is None or _valid_draft(index['draft']))
    drafts = index.get('drafts')
    return isinstance(drafts, dict) and all(_valid_draft(d) and rev == d['revision'] for rev, d in drafts.items())


def _valid_draft(draft):
    if not isinstance(draft, dict):
        return False
    if 'expectedPhoto' in draft:
        expected = draft['expectedPhoto']
        if (not isinstance(expected, dict) or not _valid_asset(expected.get('original'))
                or not _valid_asset(expected.get('asset')) or not isinstance(expected.get('marks'), list)):
            return False
    if 'baseId' in draft:
        order = draft.get('baseOrder')
        if (not isinstance(order, list) or not all(isinstance(b, str) and BASE_ID.fullmatch(b) for b in order)
                or draft['baseId'] not in order or len(set(order)) != len(order)):
            return False
    return (_valid_asset(draft.get('asset')) and isinstance(draft.get('key'), str)
            and isinstance(draft.get('revision'), str) and isinstance(draft.get('label'), str)
            and isinstance(draft.get('marks'), list))


class _Store:
    def __init__(self, user_dir):
        self.root = Path(user_dir).resolve() / 'personal_point_photos'
        self.images = self.root / 'images'
        self.index = self.root / 'index.json'
        self._cache_lock = threading.Lock()
        self._cache_signature = None
        self._cache = None
        self._swept = False

    def read(self):
        # Cache the immutable snapshot so hovering a marker doesn't repeatedly parse its index.
        with self._cache_lock:
            try:
                signature = _file_signature(self.index.stat())
            except FileNotFoundError:
                return {'schema': 5, 'covers': {}, 'drafts': {}, 'notes': {}, 'labels': {}, 'captions': {}}
            if signature == self._cache_signature:
                return self._cache
            try:
                index = json.loads(self.index.read_text(encoding='utf-8'))
            except (UnicodeError, json.JSONDecodeError) as error:
                raise ValueError('个人实景图索引损坏，已保留原文件') from error
            if not _valid_index(index):
                raise ValueError('无法读取此版本的个人实景图索引，已保留原文件')
            if index['schema'] == 2:
                index.update(schema=3, notes={}, labels={})
            if index['schema'] == 3:
                for key, cover in index['covers'].items():
                    ident = uuid.uuid5(uuid.NAMESPACE_URL, 'TarkovLocal/point-photo/' + key).hex
                    for field, photo in list(cover.items()):
                        cover[field] = [] if photo is None else [dict(photo, id=ident, gameScreenshot=False)]
                if index['draft']:
                    draft = index['draft']
                    gallery = index['covers'].get(draft['key'], {}).get('current', [])
                    draft.update(photoId=gallery[0]['id'] if gallery else '', append=False, gameScreenshot=False)
                index['schema'] = 4
            if index['schema'] == 4:
                previous = index.pop('draft')
                index.update(schema=5, drafts={previous['revision']:previous} if previous else {})
            index.setdefault('captions', {})
            self._cache_signature, self._cache = signature, index
            return index

    @contextmanager
    def _writer(self):
        self.images.mkdir(parents=True, exist_ok=True)
        lock = QLockFile(str(self.root / 'index.lock'))
        lock.setStaleLockTime(0)  # A large photo on a slow portable drive can take over 30 seconds.
        if not lock.tryLock(5000):
            raise OSError('个人实景图正由另一个程序使用，请稍后重试')
        try:
            yield
        finally:
            lock.unlock()

    def _change(self, change, blob=None, staged=None):
        with self._writer():
            old = self.read()
            index = dict(old, covers=dict(old['covers']), notes=dict(old['notes']), labels=dict(old['labels']),
                         drafts=dict(old['drafts']), captions=dict(old['captions']))
            result = change(index)
            if index == old:
                return result
            added = []
            try:
                if blob is not None:
                    asset, data = blob
                    if not (self.images / asset).is_file():
                        _write(self.images / asset, data)
                        added.append(asset)
                if staged:
                    for asset in _referenced(index).intersection(staged):
                        if not (self.images / asset).is_file():
                            with staged[asset].open('rb') as stream:
                                data = stream.read(MAX_BYTES + 1)
                            if len(data) > MAX_BYTES or hashlib.sha256(data).hexdigest() != asset.split('.')[0]:
                                raise ValueError('预览图片已变更，请重新打开分享包')
                            _write(self.images / asset, data)
                            added.append(asset)
                _write(self.index, json.dumps(index, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode('utf-8'))
            except Exception:
                for asset in set(added) - _referenced(old):
                    self._remove_asset(asset)
                raise
            # Keep the freshly published snapshot available to gallery/state reads on the GUI thread.
            try:
                signature = _file_signature(self.index.stat())
            except OSError:
                signature = None
            with self._cache_lock:
                self._cache_signature, self._cache = signature, index
            active = _referenced(index)
            # On first change collect orphans left by a crash between image and index writes.
            if not self._swept:
                try:
                    candidates = {p.name for p in self.images.iterdir() if _valid_asset(p.name)}
                    self._swept = True
                except OSError:
                    candidates = _referenced(old)
            else:
                candidates = _referenced(old)
            for unused in candidates - active:
                self._remove_asset(unused)
            return result

    def _remove_asset(self, asset):
        try:
            (self.images / asset).unlink(missing_ok=True)
        except OSError:
            self._swept = False

    def url(self, asset):
        path = self.images / asset
        return path.as_uri() if path.is_file() else ''

    def stage(self, key, path, screenshot, label, append, photo_id, replace_revision):
        _key(key)
        data, extension = _read_source(_source_path(path), screenshot)
        asset = _asset_name(data, extension)

        def change(index):
            marks = []
            if screenshot is not None:
                from photo_editor import bottom_crop_operation
                marks = [bottom_crop_operation()]
            if replace_revision is not None:
                old = self._draft(index, replace_revision)
                if old['key'] != key:
                    raise ValueError('重拍的点位与当前草稿不一致')
                del index['drafts'][replace_revision]
                draft = self._new_draft(index, key, label or old['label'], asset, marks,
                                        old['append'], old['photoId'], screenshot is not None)
                if 'expectedPhoto' in old:
                    draft['expectedPhoto'] = old['expectedPhoto']
            else:
                draft = self._new_draft(index, key, label, asset, marks, append, photo_id, screenshot is not None)
            return draft['revision']

        return self._change(change, (asset, data))

    @staticmethod
    def _new_draft(index, key, label, original, marks, append, photo_id, screenshot):
        gallery = index['covers'].get(key, {}).get('current', [])
        target = '' if append else photo_id or (gallery[0]['id'] if gallery else '')
        existing = next((photo for photo in gallery if photo['id'] == target), None)
        if target and not existing:
            raise ValueError('这张个人实景图已变更，请重新选择')
        if target and any(d['key']==key and d['photoId']==target for d in index['drafts'].values()):
            raise ValueError('这张实景图已有草稿，请继续编辑')
        revision = uuid.uuid4().hex
        draft = index['drafts'][revision] = {'key': key, 'asset': original, 'label': label,
                          'revision': revision, 'marks': marks, 'append': append,
                          'photoId': target, 'gameScreenshot': screenshot}
        if existing:
            draft['expectedPhoto'] = {field: existing[field] for field in ('original', 'asset', 'marks')}
        return draft

    def edit_cover(self, key, label, photo_id):
        def change(index):
            gallery = index['covers'].get(_key(key), {}).get('current', [])
            photo = next((p for p in gallery if not photo_id or p['id'] == photo_id), None)
            if not photo or not (self.images / photo['original']).is_file():
                raise ValueError('未找到这张实景图的个人原图')
            draft = self._new_draft(index, key, label, photo['original'], photo['marks'], False,
                                    photo['id'], photo.get('gameScreenshot', False))
            return draft['revision']

        return self._change(change)

    def edit_base(self, key, label, base_id, path, base_ids):
        _key(key)
        if (not isinstance(base_id, str) or not BASE_ID.fullmatch(base_id) or base_id not in base_ids
                or not all(isinstance(b, str) and BASE_ID.fullmatch(b) for b in base_ids)):
            raise ValueError('基础图编号无效，请重新打开点位')
        data, extension = _read_source(_source_path(path), None)
        asset = _asset_name(data, extension)

        def change(index):
            photo_id = _base_photo_id(base_id)
            gallery = index['covers'].get(key, {}).get('current', [])
            if any(p['id'] == photo_id for p in gallery):
                raise ValueError('这张实景图已有个人版本，请重新打开')
            if any(d['key']==key and d.get('baseId')==base_id for d in index['drafts'].values()):
                raise ValueError('这张实景图已有草稿，请继续编辑')
            draft = self._new_draft(index, key, label, asset, [], True, '', False)
            draft.update(baseId=base_id, baseOrder=list(dict.fromkeys(base_ids)))
            return draft['revision']

        return self._change(change, (asset, data))

    @staticmethod
    def _draft(index, revision):
        draft = index['drafts'].get(revision)
        if not draft:
            raise ValueError('实景图草稿已变更，请重新打开编辑器')
        return draft

    def update(self, revision, marks):
        from photo_editor import validate_annotations
        validate_annotations(marks)

        def change(index):
            draft = self._draft(index, revision)
            index['drafts'][revision] = dict(draft, marks=marks)

        self._change(change)

    def discard(self, revision):
        def change(index):
            self._draft(index, revision)
            del index['drafts'][revision]

        self._change(change)

    def commit(self, revision, marks):
        draft = self._draft(self.read(), revision)
        asset = draft['asset']
        blob = None
        if marks is None:
            marks = draft['marks']
        if draft.get('baseId'):
            from photo_editor import has_visible_edits
            if not has_visible_edits(marks):
                self.discard(revision)
                return
        if marks:
            from photo_editor import render_annotations
            with Image.open(self.images / asset) as original:
                ImageOps.exif_transpose(original, in_place=True)
                with render_annotations(original, marks) as result:
                    buf = io.BytesIO()
                    result.save(buf, format='PNG', compress_level=3)
                    data = buf.getvalue()
            asset = _asset_name(data, 'png')
            blob = (asset, data)

        def change(index):
            current = self._draft(index, revision)
            if not (self.images / current['asset']).is_file():
                raise ValueError('未找到草稿原图，请重新选择图片')
            key = current['key']
            previous = index['covers'].get(key, {}).get('current', [])
            target = current['photoId']
            updated = list(previous)
            base = current.get('baseId')
            ident = _base_photo_id(base) if base else target or uuid.uuid4().hex
            photo = {'id': ident, 'asset': asset, 'original': current['asset'],
                     'marks': marks, 'gameScreenshot': current['gameScreenshot']}
            if target:
                slot = next((i for i, p in enumerate(previous) if p['id'] == target), None)
                expected = current.get('expectedPhoto', {})
                if slot is None or any(previous[slot].get(k) != v for k, v in expected.items()):
                    raise ValueError('这张个人实景图已变更，请重新选择')
                updated[slot] = dict(previous[slot], **photo)
            elif base:
                if any(p['id'] == ident for p in previous):
                    raise ValueError('这张实景图已有个人版本，请重新打开')
                order = _gallery_order(previous, current['baseOrder'])
                order[order.index(base)] = ident
                by_id = {p['id']: p for p in [*updated, photo]}
                updated = [by_id[i] for i in order if i in by_id]
            else:
                updated.append(photo)
            if previous != updated:
                index['covers'][key] = {'current': updated, 'previous': previous}
            if current['label']:
                index['labels'][key] = current['label']
            del index['drafts'][revision]

        self._change(change, blob)

    def undo(self, key):
        def change(index):
            cover = index['covers'].get(_key(key), {})
            if 'previous' not in cover:
                raise ValueError('没有可以撤销的首图更换')
            if not cover['previous']:
                index['covers'].pop(key)
            else:
                previous = cover['previous']
                if not all((self.images / p[field]).is_file() for p in previous for field in ('asset','original')):
                    raise ValueError('未找到上一次保存的图片')
                index['covers'][key] = {'current': previous}

        self._change(change)

    def restore(self, key):
        def change(index):
            gallery = index['covers'].get(_key(key), {}).get('current', [])
            if gallery:
                index['covers'][key] = {'current': [], 'previous': gallery}

        self._change(change)

    def position_photo(self, key, photo_id, action, base_ids=()):
        def change(index):
            gallery = index['covers'].get(_key(key), {}).get('current', [])
            selected = next((p for p in gallery if p['id'] == photo_id), None)
            if selected is None:
                raise ValueError('这张个人实景图已变更，请重新选择')
            if base_ids and action in ('cover', -1, 1):
                order = _gallery_order(gallery, base_ids)
                position = order.index(photo_id)
                destination = 0 if action == 'cover' else max(0, min(len(order)-1, position + action))
                if position == destination:
                    return
                order.insert(destination, order.pop(position))
                by_id = {p['id']: p for p in gallery}
                updated = []
                next_base = 'end'
                for ident in reversed(order):
                    if ident in by_id:
                        updated.append(dict(by_id[ident], beforeBase=next_base))
                    else:
                        next_base = ident
                index['covers'][key] = {'current': updated[::-1], 'previous': gallery}
                return
            updated = list(gallery)
            position = updated.index(selected)
            updated.pop(position)
            if action == 'cover':
                updated.insert(0, selected)
            elif action in (-1, 1):
                updated.insert(max(0, min(len(updated), position + action)), selected)
            elif action != 'remove':
                raise ValueError('只能向前或向后移动一张')
            if updated != gallery:
                index['covers'][key] = {'current': updated, 'previous': gallery}

        self._change(change)

    def set_note(self, key, value, label, keep_empty=False):
        key, text = _key(key), note_text(value)

        def change(index):
            if text or keep_empty:
                index['notes'][key] = text
                if label:
                    index['labels'][key] = label
            else:
                index['notes'].pop(key, None)
                if key not in index['covers']:
                    index['labels'].pop(key, None)

        self._change(change)

    def set_caption(self, key, image, value):
        text = note_text(value)

        def change(index):
            captions = dict(index['captions'].get(key, {}))
            captions[image] = text
            index['captions'][key] = captions

        self._change(change)


class PersonalPhotos(QObject):
    finished = Signal(int, str, str, str)
    _completed = Signal(int, str, str, str)

    def __init__(self, user_dir, parent=None):
        super().__init__(parent)
        self._store = _Store(user_dir)
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='personal-photos')
        self._jobs = itertools.count(1)
        self._closed = False
        self._completed.connect(self._deliver, Qt.ConnectionType.QueuedConnection)

    @Slot(int, str, str, str)
    def _deliver(self, job, key, error, revision):
        if not self._closed:
            self.finished.emit(job, key, error, revision)

    def _index(self):
        try:
            return self._store.read()
        except (ValueError, OSError):
            return {'covers': {}, 'drafts': {}, 'captions': {}}

    def _records(self, gallery):
        rows = []
        for i, photo in enumerate(gallery):
            source = self._store.url(photo['asset'])
            if source:
                rows.append({'source': source, 'url': '', 'personal': True, 'photoId': photo['id'], 'editId': photo['id'],
                             'isCover': i == 0, 'status': '我的首图' if i == 0 else '我的实景图',
                             'busy': False, 'error': ''})
        return rows

    def records(self, key):
        return self._records(self._index()['covers'].get(key, {}).get('current', []))

    def record(self, key):
        return next(iter(self.records(key)), None)

    def gallery(self, key, base_rows):
        """Compose the point's personal pictures with the matching offline sources."""
        index = self._index()
        custom = index.get('captions', {}).get(key, {})
        base_rows = [dict(row, caption=custom.get(row['baseId'], row.get('caption', ''))) for row in base_rows]
        current = index['covers'].get(key, {}).get('current', [])
        records = self._records(current)
        if not records:
            return base_rows
        personal = {row['photoId']: row for row in records}
        gallery = [p for p in current if p['id'] in personal]
        bases = {row['baseId']:row for row in base_rows}
        for base in bases:
            override = personal.get(_base_photo_id(base))
            if override:
                override['baseId'] = base
        order = _gallery_order(gallery, bases)
        result = []
        for i, ident in enumerate(order):
            if ident in personal:
                row = personal[ident]
                base = bases.get(row.get('baseId'), {})
                result.append(dict(row, caption=custom.get(ident, base.get('caption', '')),
                                     isCover=i == 0, canMoveEarlier=i > 0,
                                   canMoveLater=i < len(order)-1, status='我的首图' if i == 0 else '我的实景图'))
            else:
                result.append(bases[ident])
        return result

    def can_undo(self, key):
        return 'previous' in self._index()['covers'].get(key, {})

    def note(self, key, default=''):
        return self._index().get('notes', {}).get(key, default)

    def set_note(self, key, text, label='', keep_empty=False):
        return self._submit(key, self._store.set_note, key, text, str(label), keep_empty)

    def set_caption(self, key, image, text):
        return self._submit(key, self._store.set_caption, key, image, text)

    def draft_choices(self):
        choices = defaultdict(list)
        for draft in self._index()['drafts'].values():
            choices[draft['key']].append(dict(revision=draft['revision'], source=self._store.url(draft['asset']),
                                              editId=draft.get('baseId') or draft['photoId']))
        return dict(choices)

    def draft(self, include_marks=True, revision=None, key=None):
        drafts = self._index()['drafts']
        if revision is None:
            draft = next((d for d in reversed(drafts.values()) if key is None or d['key']==key), None)
        else:
            draft = drafts.get(revision)
        if draft is None or (key is not None and key != draft['key']):
            return {}
        info = {'key': draft['key'], 'source': self._store.url(draft['asset']), 'label': draft['label'],
                'revision': draft['revision'], 'append': draft['append'], 'photoId': draft['photoId'],
                'gameScreenshot': draft['gameScreenshot']}
        if include_marks:
            info['marks'] = copy.deepcopy(draft['marks'])
        return info

    def _submit(self, key, work, *args):
        if self._closed:
            return 0
        job = next(self._jobs)

        def run():
            revision = ''
            try:
                revision = work(*args) or ''
                error = ''
            except Exception as exc:
                error = str(exc) or '实景图保存失败'
            if not self._closed:
                self._completed.emit(job, key, error, revision)

        self._pool.submit(run)
        return job

    def stage_file(self, key, path, screenshot=None, label='', append=False, photo_id='', replace_revision=None):
        return self._submit(key, self._store.stage, key, path, copy.copy(screenshot), str(label),
                            bool(append), photo_id, replace_revision)

    def edit_cover(self, key, label='', photo_id=''):
        return self._submit(key, self._store.edit_cover, key, str(label), photo_id)

    def edit_base(self, key, label, base_id, path, base_ids=()):
        return self._submit(key, self._store.edit_base, key, str(label), base_id, path, tuple(base_ids) or (base_id,))

    def mark_cover(self, key, photo_id, base_ids=()):
        return self._submit(key, self._store.position_photo, key, photo_id, 'cover', tuple(base_ids))

    def remove_photo(self, key, photo_id):
        return self._submit(key, self._store.position_photo, key, photo_id, 'remove')

    def move_photo(self, key, photo_id, delta, base_ids=()):
        return self._submit(key, self._store.position_photo, key, photo_id, delta, tuple(base_ids))

    def _draft_job(self, method, revision, *args):
        draft = self.draft(False, revision)
        return self._submit(draft.get('key', ''), method, revision or draft.get('revision'), *args)

    def update_draft(self, marks, revision=None):
        return self._draft_job(self._store.update, revision, copy.deepcopy(marks))

    def commit_draft(self, marks=None, revision=None):
        return self._draft_job(self._store.commit, revision, copy.deepcopy(marks))

    def discard_draft(self, revision=None):
        return self._draft_job(self._store.discard, revision)

    def undo(self, key):
        return self._submit(key, self._store.undo, key)

    def restore_default(self, key):
        return self._submit(key, self._store.restore, key)

    def close(self):
        self._closed = True
        self._pool.shutdown(wait=True)
