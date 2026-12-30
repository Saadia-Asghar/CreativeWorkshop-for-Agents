"""Tests for mazes made from pictures. They walk through the finished drawings, knowing nothing but the walls."""
import collections
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

import fitz
from PIL import Image, ImageDraw

ADAPTER = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "adapter.py")
STEPS = ((-1, 0), (1, 0), (0, -1), (0, 1))


class PictureMazeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def make(self, picture, name="picture.png", **settings):
        """The outputs, or the error message."""
        path = os.path.join(self.tmp, name)
        if isinstance(picture, Image.Image):
            picture.save(path)
        request = {"jsonrpc": "2.0", "id": 1, "method": "invoke", "params": {
            "capability": "image.convert.maze@1", "settings": settings, "inputs": {"image": {"path": path}}, "output_dir": self.tmp}}
        reply = json.loads(subprocess.run([sys.executable, "-I", "-X", "utf8", ADAPTER], input=json.dumps(request) + "\n",
                                          capture_output=True, text=True, encoding="utf-8").stdout)
        return reply["result"]["outputs"] if "result" in reply else reply["error"]["message"]

    @staticmethod
    def read(output):
        with open(output["path"], encoding="utf-8") as f:
            return f.read()

    def rooms(self, svg):
        """(wide, high, open): `open(a, b)` is true when no wall of the drawing stands between two neighbouring squares."""
        wide, high = (int(value) - 2 for value in re.search(r'viewBox="-1 -1 (\d+) (\d+)"', svg).groups())
        blocked = set()
        for x, y, to_x, to_y in (map(int, line) for line in re.findall(r"M(\d+) (\d+)L(\d+) (\d+)", svg)):
            if y == to_y:
                blocked |= {frozenset(((y - 1, column), (y, column))) for column in range(x, to_x)}
            else:
                self.assertEqual(x, to_x)
                blocked |= {frozenset(((row, x - 1), (row, x))) for row in range(y, to_y)}
        return wide, high, lambda a, b: frozenset((a, b)) not in blocked

    def flood(self, start, wide, high, is_open):
        """{square: steps} for all that can be reached, one square around the maze included."""
        far, todo = {start: 0}, collections.deque([start])
        while todo:
            row, column = todo.popleft()
            for down, right in STEPS:
                near = row + down, column + right
                if near not in far and -1 <= near[0] <= high and -1 <= near[1] <= wide and is_open((row, column), near):
                    far[near] = far[row, column] + 1
                    todo.append(near)
        return far

    def check(self, made):
        """One way through, all of the maze can be reached, and the red line is that way. Returns the squares inside."""
        svg = self.read(made["drawing"])
        wide, high, is_open = self.rooms(svg)
        everywhere = self.flood((-1, -1), wide, high, is_open)
        line = [(float(y), float(x)) for x, y in re.findall(r"([\d.-]+),([\d.-]+)", re.search(r'<polyline points="(.*?)"', self.read(made["solution"]))[1])]
        way = [(int(row), int(column)) for row, column in line[1:-1]]
        squares = made["document"]["props"]["squares"]
        self.assertEqual(len(set(way)), len(way))
        for a, b in zip(way, way[1:]):
            self.assertEqual(abs(a[0] - b[0]) + abs(a[1] - b[1]), 1)
            self.assertTrue(is_open(a, b))
        # Everything that can be entered is the maze and the paper around it. Without the two doors they part.
        doors = [frozenset((way[at], (way[at][0] + round((end[0] - way[at][0] - 0.5) / 0.6), way[at][1] + round((end[1] - way[at][1] - 0.5) / 0.6))))
                 for at, end in ((0, line[0]), (-1, line[-1]))]
        self.assertEqual(len(set(doors)), 2)
        self.assertTrue(all(is_open(*door) for door in doors))

        def closed(a, b):
            return is_open(a, b) and frozenset((a, b)) not in doors
        inside = self.flood(way[0], wide, high, closed)
        self.assertEqual(len(inside), squares)
        self.assertNotIn((-1, -1), inside)
        self.assertLessEqual(set(inside), set(everywhere))
        passages = sum(closed((row, column), (row + down, column + right)) for row, column in inside for down, right in ((1, 0), (0, 1)))
        self.assertEqual(passages, squares - 1)                 # a tree: no second way, no loose wall
        self.assertEqual(inside[way[-1]], len(way) - 1)
        self.assertEqual(made["document"]["props"]["steps"], len(way))
        return set(inside)

    @staticmethod
    def drawn(shape, size=(300, 300), mode="RGB", back="white", color="#336699"):
        picture = Image.new(mode, size, back if mode == "RGB" else (0, 0, 0, 0))
        shape(ImageDraw.Draw(picture), color)
        return picture

    def disc(self, **options):
        return self.drawn(lambda draw, color: draw.ellipse((10, 10, 290, 290), fill=color), **options)

    def test_there_is_exactly_one_way_through(self):
        for squares in (8, 30, 90):
            for difficulty in ("easy", "medium", "hard"):
                with self.subTest(squares=squares, difficulty=difficulty):
                    inside = self.check(self.make(self.disc(), squares=squares, difficulty=difficulty))
                    self.assertAlmostEqual(len(inside) / squares ** 2, 0.785, delta=0.09)

    def test_the_maze_has_the_shape_of_the_picture(self):
        def letter(draw, color):
            draw.rectangle((50, 50, 149, 349), fill=color)
            draw.rectangle((50, 250, 349, 349), fill=color)
        wanted = {(row, column) for row in range(30) for column in range(30) if row >= 20 or column < 10}
        for picture in (self.drawn(letter, (400, 400)), self.drawn(letter, (400, 400), "RGBA"), self.drawn(letter, (400, 400), back="#1040a0", color="white"),
                        self.drawn(letter, (400, 400), back="#fafafa").convert("L"), self.drawn(letter, (400, 400)).quantize(4)):
            with self.subTest(mode=picture.mode):
                self.assertEqual(self.check(self.make(picture)), wanted)

    def test_room_around_the_shape_does_not_count(self):
        picture = Image.new("RGB", (900, 700), "white")
        ImageDraw.Draw(picture).rectangle((500, 300, 799, 449), fill="navy")
        made = self.make(picture, squares=20)
        self.assertEqual(self.check(made), {(row, column) for row in range(10) for column in range(20)})
        whole = self.check(self.make(picture, squares=18, shape="whole"))
        self.assertEqual(whole, {(row, column) for row in range(14) for column in range(18)})

    def test_holes(self):
        def ring(draw, color):
            draw.rectangle((0, 0, 299, 299), fill=color)
            draw.rectangle((100, 100, 199, 199), fill="white")
        framed = Image.new("RGB", (400, 400), "white")
        framed.paste(self.drawn(ring), (50, 50))
        self.assertEqual(len(self.check(self.make(framed))), 900)
        self.assertEqual(len(self.check(self.make(framed, holes=True))), 800)
        see_through = Image.new("RGBA", (300, 300), "navy")
        see_through.paste((0, 0, 0, 0), (100, 100, 200, 200))
        self.assertEqual(len(self.check(self.make(see_through))), 800)

    def test_a_picture_without_a_plain_background_is_filled(self):
        photo = Image.effect_noise((200, 120), 120).convert("RGB")
        self.assertEqual(len(self.check(self.make(photo, squares=20))), 20 * 12)
        self.assertEqual(len(self.check(self.make(Image.new("RGB", (100, 100), "red"), squares=10))), 100)

    def test_islands_are_left_out_and_named(self):
        def two(draw, color):
            draw.rectangle((50, 50, 199, 349), fill=color)
            draw.rectangle((270, 50, 349, 349), fill=color)
        made = self.make(self.drawn(two, (400, 400)))
        self.assertEqual(len(self.check(made)), 450)
        self.assertIn("35%", made["document"]["props"]["warnings"][0])
        self.assertNotIn("warnings", self.make(self.disc())["document"]["props"])

    def test_the_doors_are_far_apart(self):
        made = self.make(self.disc())
        self.assertGreater(made["document"]["props"]["steps"], 45)

    def test_the_seed(self):
        def drawing(**settings):
            return self.read(self.make(self.disc(), **settings)["drawing"])

        def document():
            with open(self.make(self.disc())["document"]["path"], "rb") as f:
                return f.read()
        self.assertEqual(drawing(), drawing())
        self.assertNotEqual(drawing(), drawing(seed=2))
        self.assertEqual(document(), document())

    def test_the_pages(self):
        wide = self.drawn(lambda draw, color: draw.rectangle((10, 10, 389, 189), fill=color), size=(400, 200))
        for paper, size in (("a4", (842, 595)), ("a5", (595, 420)), ("letter", (792, 612))):
            with self.subTest(paper=paper):
                made = self.make(wide, paper=paper, squares=90)
                self.assertGreater(made["document"]["props"]["square_mm"], 1.9)
                with fitz.open(made["document"]["path"]) as doc:
                    self.assertEqual([tuple(round(side) for side in page.rect[2:]) for page in doc], [size] * 2)
                    first, second = (page.get_pixmap(dpi=100).pil_image().convert("RGB") for page in doc)
                red = [sum(r > 180 and g < 90 for r, g, _ in page.get_flattened_data()) for page in (first, second)]
                self.assertEqual(red[0], 0)
                self.assertGreater(red[1], 500)
                margin = first.convert("L").point(lambda value: 255 * (value < 200)).getbbox()
                self.assertGreater(min(margin[0], margin[1], first.width - margin[2], first.height - margin[3]), 30)
        self.assertEqual(self.make(wide, answer=False)["document"]["props"]["pages"], 1)

    def test_the_pdf_shows_the_drawing(self):
        made = self.make(self.disc(), squares=12)
        svg = self.read(made["drawing"])
        lines = re.findall(r"M\d+ \d+L\d+ \d+", svg)
        with fitz.open(made["document"]["path"]) as doc:
            drawn = sum(item[0] == "l" for path in doc[0].get_drawings() if path["type"] == "s" for item in path["items"])
        self.assertEqual(drawn, len(lines))

    def test_the_colours_behind_the_maze(self):
        made = self.make(self.disc(color="#cc0000"), tint=True)
        self.assertIn('fill="#eda6a6"', self.read(made["drawing"]))
        self.assertNotIn("#eda6a6", self.read(self.make(self.disc(color="#cc0000"))["drawing"]))
        self.check(made)

    def test_other_kinds_of_pictures(self):
        turned = self.drawn(lambda draw, color: draw.rectangle((0, 0, 299, 99), fill=color), size=(300, 100))
        exif = Image.Exif()
        exif[274] = 6
        turned.save(os.path.join(self.tmp, "phone.jpg"), exif=exif, quality=95)
        self.assertEqual(self.check(self.make(None, "phone.jpg", shape="whole")), {(row, column) for row in range(30) for column in range(10)})
        deep = Image.new("I;16", (100, 100), 65535)
        deep.paste(9000, (20, 20, 80, 80))
        self.assertEqual(len(self.check(self.make(deep, squares=12))), 144)
        self.check(self.make(self.disc(size=(300, 300)).resize((12, 12)), squares=40))
        self.assertIn("frames", self.make_frames())

    def make_frames(self):
        self.disc().save(os.path.join(self.tmp, "many.gif"), save_all=True, append_images=[self.disc(color="red")])
        return self.make(None, "many.gif")

    def test_clear_messages(self):
        self.assertIn("see-through", self.make(Image.new("RGBA", (50, 50))))
        thin = self.drawn(lambda draw, color: draw.rectangle((0, 140, 299, 150), fill=color))
        self.assertIn("too few", self.make(thin, squares=10))


if __name__ == "__main__":
    unittest.main()
