import io
import json
import os
import struct
import sys
import tempfile
import unittest
import wave
import zlib

from mutagen.flac import FLAC, Picture
from mutagen.wave import RiffFile
from PIL import ExifTags, Image, ImageCms, PngImagePlugin

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import adapter  # noqa: E402


class TestPiexifAdapter(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.jpg = os.path.join(self.tmp.name, "photo.jpg")
        Image.new("RGB", (64, 48), (120, 80, 40)).save(self.jpg, format="JPEG")

    def tearDown(self):
        self.tmp.cleanup()

    def test_title_edits_preserve_jpeg_and_webp_pixels_and_profile(self):
        image = Image.frombytes("RGB", (16, 16), bytes(range(256)) * 3)
        profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
        exif = Image.Exif()
        exif[ExifTags.Base.DocumentName] = "Original"
        for ext in ("jpg", "webp"):
            with self.subTest(ext=ext):
                src = os.path.join(self.tmp.name, f"source.{ext}")
                image.save(src, quality=95, exif=exif, icc_profile=profile, dpi=(300, 240))
                tagged, _, _ = adapter._write_metadata(src, self.tmp.name, {"title": "Revised"})
                with Image.open(src) as original, Image.open(tagged) as result:
                    self.assertEqual(result.getexif()[ExifTags.Base.DocumentName], "Revised")
                    self.assertEqual(result.tobytes(), original.tobytes())
                    self.assertEqual(result.info.get("icc_profile"), profile)
                    if ext == "jpg":
                        self.assertEqual(result.info["dpi"], (300, 240))

    def test_strip_keeps_jpeg_quality_and_lossless_webp_pixels(self):
        image = Image.effect_noise((64, 64), 60).convert("RGB")
        jpg = os.path.join(self.tmp.name, "fine.jpg")
        webp = os.path.join(self.tmp.name, "exact.webp")
        image.save(jpg, quality=97, subsampling=0)
        image.save(webp, lossless=True)
        for src in (jpg, webp):
            with self.subTest(src=src):
                stripped, _, _ = adapter._strip_metadata(src, self.tmp.name, True, True)
                with Image.open(src) as original, Image.open(stripped) as result:
                    if src == jpg:
                        self.assertEqual(result.quantization, original.quantization)
                    else:
                        self.assertEqual(result.tobytes(), original.tobytes())

    def test_cmyk_jpeg_replaces_existing_exif(self):
        src = os.path.join(self.tmp.name, "print.jpeg")
        exif = Image.Exif()
        exif[ExifTags.Base.DocumentName] = "Original"
        Image.new("CMYK", (16, 16)).save(src, exif=exif)
        tagged, _, props = adapter._write_metadata(src, self.tmp.name, {"title": "Revised"})
        with Image.open(tagged) as result:
            self.assertEqual(result.mode, "CMYK")
            self.assertEqual(props["mode"], result.mode)
            self.assertEqual(sum(data.startswith(b"Exif\0\0") for _, data in result.applist), 1)
            self.assertEqual(result.getexif()[ExifTags.Base.DocumentName], "Revised")

    def test_read_reports_tiff_title_and_author(self):
        src = os.path.join(self.tmp.name, "scan.tiff")
        Image.new("RGB", (8, 8)).save(src)
        tagged, _, _ = adapter._write_metadata(src, self.tmp.name, {"title": "Scan", "author": "Alice"})
        tags = adapter._read_metadata(tagged)["tags"]["exif"]
        self.assertEqual((tags["0th.DocumentName"], tags["0th.Artist"]), ("Scan", "Alice"))
        self.assertNotIn("0th.StripOffsets", tags)

    def test_png_edits_keep_palette_transparency_and_unrelated_text(self):
        src = os.path.join(self.tmp.name, "indexed.png")
        im = Image.new("P", (2, 1))
        im.putpalette([255, 0, 0, 0, 255, 0])
        im.putpixel((1, 0), 1)
        tags = PngImagePlugin.PngInfo()
        tags.add_text("Author", "Alice")
        im.save(src, transparency=1, pnginfo=tags)
        tagged, _, _ = adapter._write_metadata(src, self.tmp.name, {"title": "Test"})
        with Image.open(tagged) as result:
            self.assertEqual(result.text, {"Author": "Alice", "Title": "Test"})
        for orient in (True, False):
            stripped, _, _ = adapter._strip_metadata(tagged, self.tmp.name, True, orient)
            with Image.open(stripped) as result, Image.open(src) as original:
                self.assertEqual(result.text, {})
                self.assertEqual(result.convert("RGBA").tobytes(), original.convert("RGBA").tobytes())

    @staticmethod
    def chunks(path):
        with open(path, "rb") as f:
            data = f.read()
        found, at = [], 8
        while at < len(data):
            size = int.from_bytes(data[at:at + 4], "big")
            kind, body = data[at + 4:at + 8], data[at + 8:at + 8 + size]
            assert zlib.crc32(kind + body) == int.from_bytes(data[at + 8 + size:at + 12 + size], "big"), kind
            found.append((kind, body))
            at += 12 + size
        return found

    def test_png_edits_only_change_the_text(self):
        src = os.path.join(self.tmp.name, "deep.png")
        exif = Image.Exif()
        exif[ExifTags.Base.Orientation] = 6
        text = PngImagePlugin.PngInfo()
        text.add_text("Title", "Old", zip=True)
        text.add_text("Software", "Camera")
        Image.new("RGB", (2, 1)).save(src, dpi=(300, 300), exif=exif, pnginfo=text)
        # Pillow cannot write 16-bit colour, so put such pixels in by hand.
        pixels = zlib.compress(b"\0" + struct.pack(">6H", 1, 2, 3, 40000, 50001, 60002))
        before = [(kind, struct.pack(">IIBBBBB", 2, 1, 16, 2, 0, 0, 0) if kind == b"IHDR" else
                   pixels if kind == b"IDAT" else body) for kind, body in self.chunks(src)]
        with open(src, "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n")
            for kind, body in before:
                f.write(len(body).to_bytes(4, "big") + kind + body + zlib.crc32(kind + body).to_bytes(4, "big"))
        tagged, _, props = adapter._write_metadata(src, self.tmp.name, {"title": "\u062e\u0648\u0634", "author": "Zo\u00eb"})
        added = {b"tEXt", b"zTXt", b"iTXt"}
        self.assertEqual([c for c in self.chunks(tagged) if c[0] not in added], [c for c in before if c[0] not in added])
        with Image.open(tagged) as result:
            self.assertEqual(result.text, {"Title": "\u062e\u0648\u0634", "Author": "Zo\u00eb", "Software": "Camera"})
            self.assertEqual(result.getexif()[ExifTags.Base.Orientation], 6)
            result.load()
        self.assertEqual(props, {"width": 2, "height": 1, "mode": "RGB"})

    def test_png_edits_repair_damaged_files_and_drop_broken_signatures(self):
        src = os.path.join(self.tmp.name, "damaged.png")
        text = PngImagePlugin.PngInfo()
        text.add_text("Software", "Camera")
        text.add(b"caBX", b"signed")
        Image.new("RGB", (5, 4), (9, 8, 7)).save(src, pnginfo=text)
        with open(src, "rb") as f:
            whole = f.read()
        late_header = whole[:8] + b"\0\0\0\3tEXta\0b" + zlib.crc32(b"tEXta\0b").to_bytes(4, "big") + whole[8:]
        for name, data in (("whole", whole), ("no checksum", whole[:-4]), ("half an end", whole[:-6]), ("no end", whole[:-12]),
                           ("cut in the pixels' checksum", whole[:-14]), ("late header", late_header),
                           ("bytes after the end", whole + b"more")):
            with self.subTest(name):
                with open(src, "wb") as f:
                    f.write(data)
                tagged, _, _ = adapter._write_metadata(src, self.tmp.name, {"title": "T"})
                kinds = [kind for kind, _ in self.chunks(tagged)]     # also checks every checksum
                self.assertEqual((kinds[0], kinds[-1], kinds.count(b"IHDR")), (b"IHDR", b"IEND", 1))
                self.assertNotIn(b"caBX", kinds)
                with Image.open(tagged) as result:
                    self.assertEqual((result.text["Title"], result.text["Software"]), ("T", "Camera"))
                    self.assertEqual(result.convert("RGB").getpixel((4, 3)), (9, 8, 7))

    def test_png_edits_accept_no_tags_and_misnamed_files(self):
        src = os.path.join(self.tmp.name, "plain.png")
        Image.new("L", (3, 2), 7).save(src)
        tagged, _, _ = adapter._write_metadata(src, self.tmp.name, {})
        self.assertEqual(self.chunks(tagged), self.chunks(src))
        photo = io.BytesIO()
        Image.new("RGB", (3, 2), (9, 9, 9)).save(photo, "JPEG")
        with open(src, "wb") as f:
            f.write(photo.getvalue())
        tagged, _, _ = adapter._write_metadata(src, self.tmp.name, {"title": "T"})
        with Image.open(tagged) as result:
            self.assertEqual((result.format, result.size, result.text), ("PNG", (3, 2), {"Title": "T"}))

    def test_metadata_edits_cannot_silently_drop_frames_or_pass_through(self):
        path = os.path.join(self.tmp.name, "animated.png")
        Image.new("RGB", (2, 2)).save(path, save_all=True, append_images=[Image.new("RGB", (2, 2), "red")])
        for src in (path, os.path.join(self.tmp.name, "unknown.bin")):
            if src != path:
                with open(src, "wb") as f:
                    f.write(b"private")
            with self.assertRaises(ValueError):
                adapter._strip_metadata(src, self.tmp.name, True, True)
            with self.assertRaises(ValueError):
                adapter._write_metadata(src, self.tmp.name, {"author": "Alice"})

    def test_wave_tags_round_trip(self):
        src = os.path.join(self.tmp.name, "clip.wav")
        with wave.open(src, "wb") as f:
            f.setparams((1, 2, 8000, 0, "NONE", ""))
            f.writeframes(bytes(range(256)))
        with open(src, "r+b") as f:
            riff = RiffFile(f)
            riff.insert_chunk("LIST", b"adtl")
            f.seek(0)
            original = f.read()
            riff.insert_chunk("LIST", b"INFO").insert_chunk("IART", b"Alice\0")
            riff.insert_chunk("LIST", b"INFO").insert_chunk("INAM", b"Private\0")
        tagged, _, _ = adapter._write_metadata(src, self.tmp.name, {"title": "Music", "description": "Test"})
        self.assertCountEqual(adapter._read_metadata(tagged)["tags"].values(), ["Music", "Test"])
        stripped, _, _ = adapter._strip_metadata(tagged, self.tmp.name, True, True)
        self.assertEqual(adapter._read_metadata(stripped)["tags"], {})
        with open(stripped, "rb") as f:
            self.assertEqual(f.read(), original)

    def test_strip_removes_flac_artwork(self):
        path = os.path.join(self.tmp.name, "song.flac")
        # a FLAC header alone: 44.1 kHz, stereo, 16-bit, no samples
        info = (4096).to_bytes(2, "big") * 2 + bytes(6) + (44100 << 44 | 1 << 41 | 15 << 36).to_bytes(8, "big") + bytes(16)
        with open(path, "wb") as f:
            f.write(b"fLaC\x80" + len(info).to_bytes(3, "big") + info)
        song = FLAC(path)
        song["artist"] = ["Jane Roe"]
        cover = Picture()
        cover.type, cover.mime, cover.desc, cover.data = 3, "image/jpeg", "Jane at home", b"\xff\xd8\xff\xd9"
        song.add_picture(cover)
        song.save()
        stripped, _, _ = adapter._strip_metadata(path, self.tmp.name, True, True)
        clean = FLAC(stripped)
        self.assertFalse(clean.tags)
        self.assertEqual(clean.pictures, [])
        with open(stripped, "rb") as f:
            self.assertNotIn(b"Jane", f.read())

    def test_write_read_strip(self):
        out_dir = os.path.join(self.tmp.name, "out")
        os.makedirs(out_dir)

        rw = adapter.invoke({
            "capability": "media.metadata.write@1",
            "inputs": {"file": {"path": self.jpg, "format": "jpg"}},
            "settings": {"author": "Alice", "copyright": "CC0", "description": "Test shot"},
            "output_dir": out_dir,
        })
        tagged = rw["outputs"]["file"]["path"]

        rr = adapter.invoke({
            "capability": "media.metadata.read@1",
            "inputs": {"file": {"path": tagged, "format": "jpg"}},
            "settings": {},
            "output_dir": out_dir,
        })
        with open(rr["outputs"]["metadata"]["path"], encoding="utf-8") as f:
            meta = json.load(f)
        self.assertEqual(meta["tags"]["exif"]["0th.Artist"], "Alice")

        rs = adapter.invoke({
            "capability": "media.metadata.strip@1",
            "inputs": {"file": {"path": tagged, "format": "jpg"}},
            "settings": {"keep_icc": True},
            "output_dir": out_dir,
        })
        stripped = rs["outputs"]["file"]["path"]
        rr2 = adapter.invoke({
            "capability": "media.metadata.read@1",
            "inputs": {"file": {"path": stripped, "format": "jpg"}},
            "settings": {},
            "output_dir": out_dir,
        })
        with open(rr2["outputs"]["metadata"]["path"], encoding="utf-8") as f:
            meta2 = json.load(f)
        self.assertNotIn("exif", meta2["tags"])

    def test_tiff_write_keeps_existing_text_tags(self):
        src = os.path.join(self.tmp.name, "owned.tif")
        Image.new("RGB", (8, 8)).save(src, tiffinfo={ExifTags.Base.Artist: "José".encode("utf-8"),
                                                     ExifTags.Base.Copyright: "(c) Alice",
                                                     ExifTags.Base.PageName: "Cover"})
        tagged, _, _ = adapter._write_metadata(src, self.tmp.name, {"title": "Scan"})
        with Image.open(tagged) as out:
            self.assertEqual(out.tag_v2[ExifTags.Base.PageName], "Cover")
        tags = adapter._read_metadata(tagged)["tags"]["exif"]
        self.assertEqual((tags["0th.DocumentName"], tags["0th.Artist"], tags["0th.Copyright"]),
                         ("Scan", "José", "(c) Alice"))

    def test_tiff_text_keeps_non_ascii_characters(self):
        src = os.path.join(self.tmp.name, "scan.tif")
        Image.new("RGB", (8, 8)).save(src)
        tagged, _, _ = adapter._write_metadata(src, self.tmp.name, {"title": "Café 日本", "author": "José"})
        with Image.open(tagged) as result:
            tags = result.getexif()
            for tag, expected in ((ExifTags.Base.DocumentName, "Café 日本"), (ExifTags.Base.Artist, "José")):
                self.assertEqual(tags[tag].encode("latin-1").decode("utf-8"), expected)


if __name__ == "__main__":
    unittest.main()
