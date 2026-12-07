"""Validate and render an edit history in coordinates of the full, oriented photo."""
import math
import re
from functools import lru_cache

from PIL import ImageDraw, ImageFont


MAX_MARKS = 256
MAX_POINTS = 4096
DRAW_TOOLS = ('pen', 'arrow', 'ellipse', 'rect', 'text')
COLOR = re.compile(r'#[0-9a-fA-F]{6}')
BOTTOM_CUTOFF = .975
MAX_TEXT_LENGTH = 160


def _points(value, tool):
    if (not isinstance(value, (list, tuple)) or not 1 <= len(value) <= MAX_POINTS
            or (tool != 'pen' and len(value) != (1 if tool == 'text' else 2))):
        raise ValueError('标记的点数无效')
    for point in value:
        if (not isinstance(point, (list, tuple)) or len(point) != 2
                or not all(type(v) in (int, float) and 0 <= v <= 1 for v in point)):
            raise ValueError('标记坐标超出图片范围')
    return value


def _style(op):
    color = op.get('color')
    width = op.get('width', 3)
    if not isinstance(color, str) or not COLOR.fullmatch(color):
        raise ValueError('标记颜色无效')
    if type(width) is not int or not 1 <= width <= 8:
        raise ValueError('标记线宽无效')
    return color, width


def _text_style(stroke):
    text, size = stroke.get('text'), stroke.get('fontSize')
    if (not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT_LENGTH
            or any(ord(c)<32 and c!='\n' for c in text)
            or any(0xD800 <= ord(c) <= 0xDFFF for c in text)):
        raise ValueError('文字标注应为 1 至 160 字')
    if type(size) is not int or not 12 <= size <= 96:
        raise ValueError('文字字号应为 12 至 96')
    return {'text': text, 'fontSize': size}


def _scene(marks):
    if not isinstance(marks, (list, tuple)) or len(marks) > MAX_MARKS:
        raise ValueError('标记操作过多或格式无效')
    strokes = {}
    crop = (0, 0, 1, 1)
    previous_bottom = None
    for index, op in enumerate(marks):
        if not isinstance(op, dict):
            raise ValueError('标记格式无效')
        tool = op.get('tool')
        if tool in ('crop', 'restoreBottom'):
            (left, top), (right, bottom) = _points(op.get('points'), 'crop')
            if tool == 'restoreBottom':
                if previous_bottom is None or (left, top, right, bottom) != (*crop[:3], previous_bottom):
                    raise ValueError('此步不能恢复已手动裁去的画面')
                previous_bottom = None
            elif not crop[0] <= left < right <= crop[2] or not crop[1] <= top < bottom <= crop[3]:
                raise ValueError('裁剪区域超出当前图片')
            else:
                # Early drafts recorded this exact preset geometry without a tag.
                is_bottom_preset = (left, top, right) == crop[:3] and bottom == BOTTOM_CUTOFF < crop[3]
                preset = op.get('preset')
                if preset == 'bottom' and not is_bottom_preset:
                    raise ValueError('底部信息裁剪范围无效')
                previous_bottom = crop[3] if is_bottom_preset and preset != 'manual' else None
            crop = (left, top, right, bottom)
        elif tool == 'edit':
            target = op.get('target')
            if type(target) is not int or target not in strokes:
                raise ValueError('找不到要调整的标记')
            original = strokes[target]
            keys = ('points', 'color', 'width', 'text', 'fontSize') if original['tool']=='text' else ('points', 'color', 'width')
            updated = {**original, **{k: op[k] for k in keys if k in op}}
            _points(updated['points'], original['tool'])
            _style(updated)
            if original['tool'] == 'text':
                _text_style(updated)
            strokes[target] = updated
        elif tool in DRAW_TOOLS:
            points = _points(op.get('points'), tool)
            color, width = _style(op)
            strokes[index] = dict(tool=tool, points=points, color=color, width=width)
            if tool == 'text':
                strokes[index].update(_text_style(op))
        else:
            raise ValueError('无法识别标记工具')
    return strokes.values(), crop, previous_bottom


def validate_annotations(marks):
    """Raise ValueError for an invalid edit history without opening an image."""
    _scene(marks)


def has_visible_edits(marks):
    strokes, crop, _ = _scene(marks)
    return bool(strokes) or crop != (0, 0, 1, 1)


def bottom_crop_operation(marks=()):
    """Trim the same bottom strip of the *original* once, retaining any narrower crop."""
    _, crop, _ = _scene(marks)
    return _trim_bottom(crop)


def _trim_bottom(crop):
    left, top, right, bottom = crop
    if bottom <= BOTTOM_CUTOFF or top >= BOTTOM_CUTOFF:
        return None
    return {'tool': 'crop', 'preset': 'bottom', 'points': [[left, top], [right, BOTTOM_CUTOFF]]}


def bottom_crop_control(marks):
    """Report the actual visible crop and a reversible action for the checkbox."""
    _, crop, previous_bottom = _scene(marks)
    left, top, right, bottom = crop
    checked = bottom <= BOTTOM_CUTOFF
    if previous_bottom is not None:
        action = {'tool': 'restoreBottom', 'points': [[left, top], [right, previous_bottom]]}
    else:
        action = _trim_bottom(crop)
    note = ''
    if not action:
        note = '底部已由手动裁剪移除，可撤销手动裁剪调整范围。' if checked else '当前选框只保留底部区域，可撤销手动裁剪重新框选。'
    return dict(checked=checked, operation=action or {}, note=note)


@lru_cache(maxsize=16)
def _label_font(pixels):
    for name in ('msyh.ttc', 'simhei.ttf', 'NotoSansCJK-Regular.ttc', 'WenQuanYiZenHei.ttf'):
        try:
            return ImageFont.truetype(name, pixels)
        except OSError:
            pass
    raise ValueError('未找到可绘制中文的系统字体')


def _draw_label(painter, stroke, anchor, shorter_side):
    pixels = max(1, round(shorter_side * stroke['fontSize'] / 1080))
    font = _label_font(pixels)
    color = stroke['color']
    red, green, blue = (int(color[i:i+2],16) for i in (1,3,5))
    outline = '#15201c' if .299*red+.587*green+.114*blue > 115 else '#f4efdf'
    for row, line in enumerate(stroke['text'].split('\n')):
        baseline = anchor[1] + pixels + round(row * pixels * 1.25)
        painter.text((anchor[0], baseline), line, font=font, anchor='ls', fill=color,
                     stroke_width=max(1,round(pixels*.074)), stroke_fill=outline)


def render_annotations(image, marks):
    """Return a new Pillow image. The caller supplies the EXIF-oriented original."""
    strokes, crop, _ = _scene(marks)
    result = image.copy() if image.mode in ('RGB', 'RGBA') else image.convert('RGBA')
    painter = ImageDraw.Draw(result)
    w, h = image.size
    for stroke in strokes:
        width = max(1, round(min(w, h) * stroke['width'] * .002))
        radius = (width - 1) / 2
        color = stroke['color']
        points = [(round(x * (w - 1)), round(y * (h - 1))) for x, y in stroke['points']]
        tool = stroke['tool']

        def rounded_line(path):
            if len(path) > 1:
                painter.line(path, fill=color, width=width, joint='curve')
            for x, y in (path[0], path[-1]):
                if width == 1:
                    painter.point((x, y), fill=color)
                else:
                    painter.ellipse((x-radius, y-radius, x+radius, y+radius), fill=color)

        if tool == 'text':
            _draw_label(painter, stroke, points[0], min(w,h))
        elif tool in ('pen', 'arrow'):
            rounded_line(points)
            if tool == 'arrow':
                (ax, ay), (bx, by) = points
                angle = math.atan2(by-ay, bx-ax)
                head = min(math.hypot(bx-ax, by-ay) * .45, width * 5)
                ends = [(bx-head*math.cos(a), by-head*math.sin(a))
                        for a in (angle-math.pi/6, angle+math.pi/6)]
                rounded_line([ends[0], (bx, by), ends[1]])
        else:
            (ax, ay), (bx, by) = points
            box = (min(ax,bx)-radius, min(ay,by)-radius,
                   max(ax,bx)+radius, max(ay,by)+radius)
            shape = painter.rectangle if tool == 'rect' else painter.ellipse
            shape(box, outline=color, width=width)
    if crop == (0, 0, 1, 1):
        return result
    left, top = min(w - 1, round(crop[0]*w)), min(h - 1, round(crop[1]*h))
    return result.crop((left, top, max(left+1, round(crop[2]*w)), max(top+1, round(crop[3]*h))))
