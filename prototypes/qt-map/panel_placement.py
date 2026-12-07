"""Keep the detail card clear of its marker and point to it from the facing edge."""


def place(x, y, width, height, screen, preferred=""):
    left, top, right, bottom = screen
    gap = 28
    width = min(width, right - left)
    height = min(height, bottom - top)
    available = {
        "right": right - x - gap,
        "left": x - left - gap,
        "below": bottom - y - gap,
        "above": y - top - gap,
    }
    order = ([preferred] if preferred in available else []) + [
        side for side in available if side != preferred
    ]
    direction = next((side for side in order
                      if available[side] >= (width if side in ("right", "left") else height)), None)
    if direction is None:
        direction = max(("right", "left"), key=available.get)
        width = min(width, max(1, available[direction]))

    def clamp(value, minimum, maximum):
        return max(minimum, min(maximum, value))

    if direction in ("right", "left"):
        card_x = x + gap if direction == "right" else x - gap - width
        card_y = round(clamp(y - height / 2, top, bottom - height))
        edge = "left" if direction == "right" else "right"
        tip = clamp(y - card_y, 18, height - 18)
    else:
        card_x = round(clamp(x - width / 2, left, right - width))
        card_y = y + gap if direction == "below" else y - gap - height
        edge = "top" if direction == "below" else "bottom"
        tip = clamp(x - card_x, 18, width - 18)
    return dict(x=round(card_x), y=round(card_y), width=round(width), direction=direction, edge=edge, tip=tip)
