"""Built-in map glyphs and cached display art supplied by map packages."""

from functools import lru_cache

from PySide6 import QtCore, QtGui

from app_paths import SOURCE


CATEGORY_GLYPHS = {
    "landmark": "landmark",
    "entrance": "entrance",
    "spawn": "start",
    "spawn.pmc": "start",
    "spawn.ai_pmc": "operator",
    "spawn.scav": "scav",
    "spawn.sniper-scav": "special",
    "spawn.special": "special",
    "spawn.boss": "boss",
    "extract": "exit",
    "extract.pmc": "exit",
    "extract.scav": "scav-exit",
    "extract.shared": "shared-exit",
    "extract.transfer": "transfer",
    "quest": "objective",
    "quest.objective": "objective",
    "quest.item": "document",
    "hazard": "warning",
    "locked-room": "locked",
    "interaction": "controls",
    "loot": "container",
    "loot.container": "container",
    "loot.loose": "loose-items",
}


@lru_cache(maxsize=64)
def default_icon(kind):
    glyph = CATEGORY_GLYPHS.get(kind) or CATEGORY_GLYPHS.get(kind.partition(".")[0], "marker")
    return (SOURCE / "icons" / f"{glyph}.svg").as_uri()


@lru_cache(maxsize=128)
def normalized_image(url):
    image = QtGui.QImage(QtCore.QUrl(url).toLocalFile()).convertToFormat(QtGui.QImage.Format_RGBA8888)
    if image.isNull():
        return image
    width, height = image.width(), image.height()
    stride, data = image.bytesPerLine(), image.constBits()
    left, right, top, bottom = width, -1, height, -1
    # Crop transparent padding so glyphs are legible at the same on-screen size.
    for y in range(height):
        alpha = data[y * stride + 3:y * stride + width * 4:4]
        visible = [x for x, value in enumerate(alpha) if value >= 24]
        if visible:
            left, right = min(left, visible[0]), max(right, visible[-1])
            top, bottom = min(top, y), y
    if right >= left:
        image = image.copy(left, top, right - left + 1, bottom - top + 1)
    return image.scaled(96, 96, QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation)
