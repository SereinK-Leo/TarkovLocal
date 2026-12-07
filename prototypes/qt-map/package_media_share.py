"""Share personal notes and finished images using package and point IDs."""

from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile, TemporaryDirectory
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image, ImageOps

from personal_photos import BASE_ID, MAX_BYTES, _base_photo_id, note_text, validated_format

FORMAT = "TarkovLocal.point-media"
IMAGE_PATH = re.compile(r"images/([0-9a-f]{64})\.png")
MAX_TOTAL_BYTES = 512 * 1024 * 1024
MAX_MANIFEST_BYTES = 8 * 1024 * 1024


def point_key(dataset, point):
    return json.dumps([dataset, point], ensure_ascii=False, separators=(",", ":"))


def clean_png(payload):
    validated_format(payload)
    with Image.open(BytesIO(payload)) as source:
        result = ImageOps.exif_transpose(source).convert("RGBA")
        result.info.clear()
        output = BytesIO()
        result.save(output, format="PNG")
        return output.getvalue()


def export_media(store, dataset, allowed, destination):
    destination = Path(destination)
    if destination.suffix.lower() != ".zip":
        raise ValueError("请选择 ZIP 文件")
    if destination.resolve().is_relative_to(store.root.resolve()):
        raise ValueError("请选择与个人图库不同的保存目录")
    index = store.read()
    rows, written = [], set()
    total_bytes = 0
    temp = NamedTemporaryFile(dir=destination.parent, prefix=".point-media-", delete=False)
    temp.close()
    try:
        with ZipFile(temp.name, "w", ZIP_DEFLATED) as archive:
            for point, base_ids in allowed.items():
                key = point_key(dataset, point)
                captions = index["captions"].get(key, {})
                photos = []
                bases = {_base_photo_id(base):base for base in base_ids}
                for photo in index["covers"].get(key, {}).get("current", []):
                    visible = clean_png((store.images / photo["asset"]).read_bytes())
                    path = f"images/{sha256(visible).hexdigest()}.png"
                    if path not in written:
                        total_bytes += len(visible)
                        if len(visible)>MAX_BYTES or total_bytes>MAX_TOTAL_BYTES:
                            raise ValueError("分享图片过大，请按点位分批导出")
                        archive.writestr(path, visible)
                        written.add(path)
                    base = bases.get(photo["id"])
                    row = dict(file=path, caption=captions.get(photo["id"], captions.get(base)))
                    if base:row["baseImageId"]=base
                    photos.append(row)
                note = index["notes"].get(key)
                base_captions = {base: captions[base] for base in base_ids if base in captions}
                if photos or note is not None or base_captions:
                    rows.append(dict(id=point, note=note, photos=photos, captions=base_captions))
            if not rows:
                raise ValueError("没有可分享的个人备注或实景图")
            manifest = json.dumps(dict(format=FORMAT, version=1, datasetId=dataset,
                                       points=rows), ensure_ascii=False).encode("utf-8")
            if len(manifest)>MAX_MANIFEST_BYTES or total_bytes+len(manifest)>MAX_TOTAL_BYTES:
                raise ValueError("分享包过大，请按点位分批导出")
            archive.writestr("manifest.json",manifest)
        Path(temp.name).replace(destination)
    finally:
        Path(temp.name).unlink(missing_ok=True)
    return f"已导出 {len(rows)} 个点位的个人资料"


def import_media(store, dataset, allowed, source):
    rows, skipped, staged, checked = [], 0, {}, {}
    with ZipFile(source) as archive, TemporaryDirectory() as folder:
        names = archive.namelist()
        if len(names)!=len(set(names)) or "manifest.json" not in names:
            raise ValueError("分享包清单或文件名无效")
        if any(name!="manifest.json" and not IMAGE_PATH.fullmatch(name) for name in names):
            raise ValueError("分享包包含未知文件")
        if sum(entry.file_size for entry in archive.infolist()) > MAX_TOTAL_BYTES:
            raise ValueError("分享包解压后超过 512 MB")
        if archive.getinfo("manifest.json").file_size > MAX_MANIFEST_BYTES:
            raise ValueError("分享包清单过大")
        data = json.loads(archive.read("manifest.json"))
        if (not isinstance(data, dict) or data.get("format")!=FORMAT
                or type(data.get("version")) is not int or data["version"]!=1):
            raise ValueError("不支持的实景图分享格式")
        if data.get("datasetId")!=dataset:
            raise ValueError("分享包对应另一套地图资料。请切换到该数据包后再导入")
        if not isinstance(data.get("points"),list):
            raise ValueError("分享包的点位格式无效")
        seen = set()
        for row in data["points"]:
            if not isinstance(row,dict) or not isinstance(row.get("id"),str) or row["id"] in seen:
                raise ValueError("分享包点位编号无效或重复")
            point=row["id"];seen.add(point)
            if point not in allowed:
                skipped+=1
                continue
            captions=row.get("captions",{})
            photos=row.get("photos",[])
            if not isinstance(captions,dict) or not isinstance(photos,list):
                raise ValueError("分享包图片格式无效")
            caption_values={}
            for base,value in captions.items():
                if not BASE_ID.fullmatch(base):
                    raise ValueError("分享包基础图编号无效")
                if base in allowed[point]:
                    caption_values[base]=note_text(value)
            ready=[]
            for photo in photos:
                filename=photo.get("file") if isinstance(photo,dict) else None
                match=IMAGE_PATH.fullmatch(filename) if isinstance(filename,str) else None
                if not match or filename not in names:
                    raise ValueError("分享包缺少已渲染的图片")
                if filename not in checked:
                    if archive.getinfo(filename).file_size > MAX_BYTES:
                        raise ValueError("分享图超过图片大小上限")
                    raw=archive.read(filename)
                    if sha256(raw).hexdigest()!=match[1] or validated_format(raw)!="png":
                        raise ValueError("分享图格式或校验值不匹配")
                    png=clean_png(raw)
                    asset=sha256(png).hexdigest()+".png"
                    if asset not in staged:
                        staged[asset]=Path(folder)/asset
                        staged[asset].write_bytes(png)
                    checked[filename]=asset
                base=photo.get("baseImageId")
                if base is not None and (not isinstance(base,str) or not BASE_ID.fullmatch(base)):
                    raise ValueError("分享包图片关联编号无效")
                known_base=_base_photo_id(base) if base in allowed[point] else None
                caption=photo.get("caption")
                ready.append((checked[filename],note_text(caption) if caption is not None else None,known_base))
            note=row.get("note")
            rows.append((point_key(dataset,point),note_text(note) if note is not None else None,caption_values,ready))

        def apply(index):
            for key,note,captions,photos in rows:
                if note is not None and key not in index["notes"]:
                    index["notes"][key]=note
                current=dict(captions,**index["captions"].get(key,{}))
                old=index["covers"].get(key,{}).get("current",[])
                updated=list(old)
                by_asset={photo["asset"]:photo["id"] for photo in old}
                existing={photo["id"] for photo in old}
                for asset,caption,base in photos:
                    ident=base or by_asset.get(asset)
                    if ident not in existing:
                        ident=ident or uuid4().hex
                        existing.add(ident)
                        by_asset[asset]=ident
                        updated.append(dict(id=ident,asset=asset,original=asset,marks=[],gameScreenshot=False))
                    if caption is not None:
                        current.setdefault(ident,caption)
                if current:index["captions"][key]=current
                if updated!=old:index["covers"][key]=dict(current=updated,previous=old)
        store._change(apply,staged=staged)
    return f"已导入 {len(rows)} 个点位"+(f"，跳过 {skipped} 个本包没有的点位" if skipped else "")
