"""Layout and atlas helpers for video.frames.to-sprite-sheet."""
import json
import math
import os
import zipfile
from bisect import bisect_left


def even(n):
    n = int(n)
    if n < 2:
        return 2
    return n if n % 2 == 0 else n - 1


def auto_columns(count):
    count = max(1, int(count))
    return max(1, min(12, math.ceil(math.sqrt(count))))


def choose_columns(columns, count):
    if columns in (None, 0):
        return auto_columns(count)
    columns = int(columns)
    if columns < 1:
        return auto_columns(count)
    return min(columns, max(1, count), 12)


def tile_height(source_width, source_height, tile_width):
    source_width = max(1, int(source_width))
    source_height = max(1, int(source_height))
    height = round(int(tile_width) * source_height / source_width)
    return even(height)


def sheet_size(columns, rows, tile_width, tile_height, padding):
    width = columns * tile_width + (columns + 1) * padding
    height = rows * tile_height + (rows + 1) * padding
    return width, height


def plan_sheets(count, columns, max_rows):
    """Split frames into sheets of at most columns * max_rows tiles."""
    per_sheet = max(1, columns * max_rows)
    sheets = []
    start = 0
    index = 1
    while start < count:
        take = min(per_sheet, count - start)
        rows = max(1, math.ceil(take / columns))
        sheets.append({
            "index": index,
            "name": f"sprite-{index:03d}.png",
            "start": start,
            "count": take,
            "columns": columns,
            "rows": rows,
        })
        start += take
        index += 1
    return sheets


def frame_box(local_index, columns, tile_width, tile_height, padding):
    col = local_index % columns
    row = local_index // columns
    x = padding + col * (tile_width + padding)
    y = padding + row * (tile_height + padding)
    return x, y, tile_width, tile_height


def sample_indices(times, duration, count):
    """Choose the frame nearest each interval's midpoint without choosing a frame twice."""
    start = 0
    chosen = []
    for i in range(count):
        target = duration * (i + 0.5) / count
        end = len(times) - (count - i) + 1
        right = bisect_left(times, target, start, end)
        candidates = range(max(start, right - 1), min(end, right + 1))
        index = min(candidates, key=lambda index: abs(times[index] - target))
        chosen.append(index)
        start = index + 1
    return chosen


def build_atlas(sheets, times, tile_width, tile_height, padding, source_width, source_height, duration):
    frames = []
    for sheet in sheets:
        for local in range(sheet["count"]):
            index = sheet["start"] + local
            x, y, w, h = frame_box(local, sheet["columns"], tile_width, tile_height, padding)
            frames.append({
                "name": f"frame-{index + 1:03d}.png",
                "index": index,
                "sheet": sheet["name"],
                "x": x,
                "y": y,
                "w": w,
                "h": h,
                "time": round(times[index], 6),
            })
    return {
        "frames": frames,
        "sheets": [
            {
                "name": sheet["name"],
                "columns": sheet["columns"],
                "rows": sheet["rows"],
                "count": sheet["count"],
                "width": sheet["width"],
                "height": sheet["height"],
            }
            for sheet in sheets
        ],
        "tile_width": tile_width,
        "tile_height": tile_height,
        "padding": padding,
        "source_width": source_width,
        "source_height": source_height,
        "duration": round(duration, 6),
        "count": len(frames),
    }


def write_zip(stage, archive, atlas):
    names = [sheet["name"] for sheet in atlas["sheets"]] + ["atlas.json"]
    with zipfile.ZipFile(archive, "w") as zf:
        for name in names:
            info = zipfile.ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0))
            info.create_system = 3
            if name == "atlas.json":
                data = (json.dumps(atlas, indent=2) + "\n").encode("utf-8")
            else:
                with open(os.path.join(stage, name), "rb") as source:
                    data = source.read()
            zf.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
    return names
