"""Turn a picture into a maze in its shape: one way in, one way out, and exactly one way between them.

The maze is a tree over the squares of the shape. A tree has a single path between any two squares, so there is one
solution, every square can be reached, and no wall stands loose.
"""
import collections
import math
import os
import random

import fitz
from PIL import Image, ImageOps

MM = 72 / 25.4
PAPERS = {"a4": (210, 297), "a5": (148, 210), "letter": (215.9, 279.4)}
MARGIN = 12                     # millimetres
LARGEST = 12                    # millimetres for one square
# How often a new passage begins at the end of the last one. Long passages lead astray for longer.
WINDING = {"easy": 0.45, "medium": 0.85, "hard": 0.98}
SIDES = {"up": (-1, 0), "right": (0, 1), "down": (1, 0), "left": (0, -1)}
LOOK = 480                      # pixels on the long side that the outline is found in
RED = (0.85, 0.1, 0.1)


# ---------------------------------------------------------------- the shape

def _opened(path):
    with Image.open(path) as source:
        # A phone photo (MPO) may hold a preview or a depth map as a second picture.
        if source.format != "MPO" and getattr(source, "n_frames", 1) > 1:
            raise ValueError("this file has several frames or pages. Save the one for the maze as its own picture")
        picture = ImageOps.exif_transpose(source)
    if picture.mode.startswith("I;16"):         # convert() would clip 16-bit grays to white
        picture = picture.convert("I").point(lambda value: (value + 128) / 257).convert("L")
    elif picture.mode in ("I", "F"):
        raise ValueError("its pixels are measurements, not a picture. Save it as an ordinary PNG first")
    return picture.convert("RGBA")


def _outside(picture, holes):
    """The pixels of an even background as a set of places, or None if the edges of the picture have no even colour."""
    wide, high = picture.size
    pixels = list(picture.convert("RGB").get_flattened_data())
    border = [*range(wide), *range(wide * (high - 1), wide * high), *range(0, wide * high, wide), *range(wide - 1, wide * high, wide)]
    main = collections.Counter(tuple(value // 16 for value in pixels[at]) for at in border).most_common(1)[0][0]
    like = [pixels[at] for at in border if tuple(value // 16 for value in pixels[at]) == main]
    color = tuple(sum(values) / len(like) for values in zip(*like))
    alike = [math.dist(pixel, color) <= 40 for pixel in pixels]
    if sum(alike[at] for at in border) < 0.6 * len(border):
        return None
    if holes:
        return {at for at, same in enumerate(alike) if same}
    found, todo = set(), [at for at in border if alike[at]]
    while todo:
        at = todo.pop()
        if at in found or not alike[at]:
            continue
        found.add(at)
        column = at % wide
        todo += [near for near, there in ((at - wide, at >= wide), (at + wide, at + wide < wide * high),
                                          (at - 1, column), (at + 1, column < wide - 1)) if there]
    return found


def _shape(picture, s):
    """The squares of the shape as a set of (row, column), and the colour of each square."""
    picture.thumbnail((LOOK, LOOK), Image.Resampling.BOX, reducing_gap=None)
    alpha = picture.getchannel("A")
    kind = str(s.get("shape", "auto"))
    inside = Image.new("L", picture.size, 255)
    if kind == "auto" and alpha.getextrema()[0] < 128:
        inside = alpha.point(lambda value: 255 if value >= 128 else 0)
        if not inside.getbbox():
            raise ValueError("the whole picture is see-through, so it has no shape for a maze")
    elif kind == "auto":
        outside = _outside(picture, bool(s.get("holes", False)))
        if outside is not None and len(outside) < inside.width * inside.height:
            inside.putdata([0 if at in outside else 255 for at in range(inside.width * inside.height)])
    box = inside.getbbox()
    inside, picture = inside.crop(box), picture.crop(box)
    across = int(s.get("squares", 30))
    longest = max(inside.size)
    wide, high = (max(1, round(side * across / longest)) for side in inside.size)
    # Every square is measured over the same number of whole pixels.
    enlarged = inside.resize((wide * 8, high * 8), Image.Resampling.BOX)
    share = list(enlarged.resize((wide, high), Image.Resampling.BOX).get_flattened_data())
    colors = list(Image.alpha_composite(Image.new("RGBA", picture.size, "white"), picture).convert("RGB")
                  .resize((wide, high), Image.Resampling.BOX).get_flattened_data())
    squares = {divmod(at, wide) for at, value in enumerate(share) if value >= 128}
    return squares, {divmod(at, wide): color for at, color in enumerate(colors)}


def _near(square):
    return [(square[0] + down, square[1] + right) for down, right in SIDES.values()]


def _largest(squares):
    """The largest part that hangs together: nobody can walk from one island to another."""
    best, left = set(), set(squares)
    while left:
        todo, part = [min(left)], set()
        while todo:
            square = todo.pop()
            if square in left:
                left.remove(square)
                part.add(square)
                todo += _near(square)
        if len(part) > len(best):
            best = part
    return best


# ---------------------------------------------------------------- the maze

def _carved(squares, chance, winding):
    """{square: the squares it is open to}. Each new square is joined to the maze once, which makes a tree."""
    start = min(squares)
    links, open_ends = {start: []}, [start]
    while open_ends:
        at = len(open_ends) - 1 if chance.random() < winding else chance.randrange(len(open_ends))
        square = open_ends[at]
        free = [near for near in _near(square) if near in squares and near not in links]
        if not free:
            open_ends.pop(at)
            continue
        new = chance.choice(free)
        links[square].append(new)
        links[new] = [square]
        open_ends.append(new)
    return links


def _way(links, start):
    """How far every square is from `start`, and the square before it on the way."""
    far, before, todo = {start: 0}, {start: None}, collections.deque([start])
    while todo:
        square = todo.popleft()
        for near in links[square]:
            if near not in far:
                far[near], before[near] = far[square] + 1, square
                todo.append(near)
    return far, before


def _doors(squares):
    """{square: a side of it that can be seen from outside}, for a way in or out."""
    rows, columns = collections.defaultdict(list), collections.defaultdict(list)
    for row, column in squares:
        rows[row].append(column)
        columns[column].append(row)
    doors = {}
    for row, found in rows.items():
        doors.setdefault((row, min(found)), "left")
        doors.setdefault((row, max(found)), "right")
    for column, found in columns.items():
        doors.setdefault((min(found), column), "up")
        doors.setdefault((max(found), column), "down")
    return doors


def maze(squares, seed, difficulty):
    """(links, way in, way out, solution): the doors are as far apart as they can be."""
    links = _carved(squares, random.Random(f"{seed}/{difficulty}"), WINDING[difficulty])
    doors = _doors(squares)
    first = min(doors)
    for _ in range(2):          # in a tree, the farthest from anywhere is one end of the longest way
        far, before = _way(links, first)
        last = max(sorted(doors), key=far.get)
        first, start = last, first
    path = [last]
    while before[path[-1]] is not None:
        path.append(before[path[-1]])
    if path[-1] > path[0]:      # begin at the top
        path.reverse()
    path.reverse()
    return links, (path[0], doors[path[0]]), (path[-1], doors[path[-1]]), path


def walls(squares, links, openings):
    """The walls as long lines ((x, y), (x, y)) in squares, without the two openings."""
    level, upright = set(), set()
    gone = {(square, side) for square, side in openings}
    for row, column in squares:
        for side, (down, right) in SIDES.items():
            if ((row, column), side) in gone or (row + down, column + right) in links[row, column]:
                continue
            if down:
                level.add((row + (down > 0), column))
            else:
                upright.add((column + (right > 0), row))
    lines = []
    for found, turned in ((level, False), (upright, True)):
        for line, at in sorted(found):
            if (line, at - 1) in found:
                continue
            end = at
            while (line, end) in found:
                end += 1
            lines.append(((line, at), (line, end)) if turned else ((at, line), (end, line)))
    return lines


# ---------------------------------------------------------------- drawing

def _arrow(door, entering, large):
    """A small triangle outside an opening that points the way to walk."""
    (row, column), side = door
    down, right = SIDES[side]
    reach = 0.36 if large else 0.24
    x, y = column + 0.5 + right * (0.7 + reach), row + 0.5 + down * (0.7 + reach)       # the middle of the arrow
    ahead = -reach if entering else reach
    tip = (x + right * ahead, y + down * ahead)
    back = (x - right * ahead, y - down * ahead)
    return tip, (back[0] + down * reach, back[1] + right * reach), (back[0] - down * reach, back[1] - right * reach)


def _path_ends(path, start, end):
    """The solution from outside one opening to outside the other."""
    outside = [(square[1] + 0.5 + SIDES[side][1] * 0.6, square[0] + 0.5 + SIDES[side][0] * 0.6) for square, side in (start, end)]
    return [outside[0], *((column + 0.5, row + 0.5) for row, column in path), outside[1]]


def _pale(color):
    return tuple(round(255 - (255 - value) * 0.35) for value in color)


def _svg(size, lines, arrows, tint, solution, out):
    wide, high = size[0] + 2, size[1] + 2
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-1 -1 {wide} {high}" width="{wide * 24}" height="{high * 24}">',
             f'<rect x="-1" y="-1" width="{wide}" height="{high}" fill="#fff"/>']
    parts += [f'<rect x="{column}" y="{row}" width="1.02" height="1.02" fill="#{color[0]:02x}{color[1]:02x}{color[2]:02x}"/>'
              for (row, column), color in sorted(tint.items())]
    if solution:
        points = " ".join(f"{x:g},{y:g}" for x, y in solution)
        parts.append(f'<polyline points="{points}" fill="none" stroke="#d91a1a" stroke-width="0.22" stroke-linecap="round" stroke-linejoin="round"/>')
    data = "".join(f"M{x} {y}L{to_x} {to_y}" for (x, y), (to_x, to_y) in lines)
    parts.append(f'<path d="{data}" fill="none" stroke="#000" stroke-width="0.1" stroke-linecap="round"/>')
    parts += [f'<polygon points="{" ".join(f"{x:.2f},{y:.2f}" for x, y in arrow)}" fill="#000"/>' for arrow in arrows]
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(parts) + "\n</svg>\n")


def _page(doc, paper, size, lines, arrows, tint, solution):
    """One page with the maze in the middle, turned the way that gives the largest squares."""
    def fit(page):
        return min(LARGEST, (page[0] - 2 * MARGIN) / (size[0] + 2), (page[1] - 2 * MARGIN) / (size[1] + 2))
    paper = max(paper, paper[::-1], key=fit)
    unit = fit(paper) * MM
    page = doc.new_page(width=paper[0] * MM, height=paper[1] * MM)
    left, top = (page.rect.width - size[0] * unit) / 2, (page.rect.height - size[1] * unit) / 2

    def at(point):
        return fitz.Point(left + point[0] * unit, top + point[1] * unit)
    drawing = page.new_shape()
    for (row, column), color in sorted(tint.items()):
        drawing.draw_rect(fitz.Rect(at((column, row)), at((column + 1.02, row + 1.02))))
        drawing.finish(color=None, fill=tuple(value / 255 for value in color))
    if solution:
        drawing.draw_polyline([at(point) for point in solution])
        drawing.finish(color=RED, width=0.22 * unit, lineCap=1, lineJoin=1, closePath=False)
    for start, end in lines:
        drawing.draw_line(at(start), at(end))
    drawing.finish(color=(0, 0, 0), width=max(0.6, 0.1 * unit), lineCap=1, closePath=False)
    for arrow in arrows:
        drawing.draw_polyline([at(point) for point in arrow])
        drawing.finish(color=None, fill=(0, 0, 0), closePath=True)
    drawing.commit()
    return unit / MM


def write(path, s, out_dir):
    found, colors = _shape(_opened(path), s)
    squares = _largest(found)
    if len(squares) < 20:
        raise ValueError(f"the shape covers only {len(squares)} squares, too few for a maze. Use more squares, or a picture with a wider shape")
    top, left = min(row for row, _ in squares), min(column for _, column in squares)
    tint = {(row - top, column - left): _pale(colors[row, column]) for row, column in squares} if s.get("tint", False) else {}
    squares = {(row - top, column - left) for row, column in squares}
    size = max(column for _, column in squares) + 1, max(row for row, _ in squares) + 1
    links, start, end, path_ = maze(squares, int(s.get("seed", 1)), str(s.get("difficulty", "medium")))
    lines = walls(squares, links, (start, end))
    arrows = [_arrow(start, True, max(size) > 34), _arrow(end, False, max(size) > 34)]
    solution = _path_ends(path_, start, end)
    files = {name: os.path.join(out_dir, name + ending) for name, ending in (("document", ".pdf"), ("drawing", ".svg"), ("solution", ".svg"))}
    _svg(size, lines, arrows, tint, None, files["drawing"])
    _svg(size, lines, arrows, tint, solution, files["solution"])
    doc = fitz.open()
    paper = PAPERS[str(s.get("paper", "a4"))]
    millimetres = _page(doc, paper, size, lines, arrows, tint, None)
    if s.get("answer", True):
        _page(doc, paper, size, lines, arrows, tint, solution)
    pages = doc.page_count
    doc.save(files["document"], garbage=4, deflate=True, no_new_id=True)
    doc.close()
    props = {"pages": pages, "squares": len(squares), "steps": len(path_), "square_mm": round(millimetres, 1)}
    lost = len(found) - len(squares)
    if lost > 0.03 * len(found):
        props["warnings"] = [f"{100 * lost / len(found):.0f}% of the shape is not joined to the largest part and was left out"]
    view = {"width": (size[0] + 2) * 24, "height": (size[1] + 2) * 24}
    return {"document": {"path": files["document"], "format": "pdf", "props": props},
            "drawing": {"path": files["drawing"], "format": "svg", "props": view},
            "solution": {"path": files["solution"], "format": "svg", "props": view}}
