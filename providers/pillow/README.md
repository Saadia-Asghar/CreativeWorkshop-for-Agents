# Unpack a sprite sheet

Run this example from the repository root.

```sh
bin/cw run animation.sprite.unpack conformance/fixtures/image/sprites.png \
  --atlas conformance/fixtures/data/sprites.json -o frames.zip
```

On Windows, use `bin\cw.cmd` and put the command on one line.

The sample has three frames of different sizes. The ZIP contains `walk/1.png`,
`walk/2.png` and `walk/3.png` in that order. The padding and empty fourth cell
are skipped. `manifest.json` records the original names, output filenames and
rectangles in atlas order.

Use a JSON list or save the properties returned by `animation.sprite.pack`
as a JSON object with an `atlas` field. Each entry describes one rectangle.

```json
[
  {"name": "walk/1.png", "x": 0, "y": 0, "w": 12, "h": 16},
  {"name": "walk/2.png", "x": 16, "y": 0, "w": 14, "h": 15}
]
```

Measure from the top left of the displayed sheet. The four coordinates must be
integers in pixels. A rectangle may touch the edge of the sheet. If you trimmed
the sprites when packing them, the extracted frames keep those trimmed sizes.

Use unique relative names with forward slashes. Names without a PNG extension
get `.png` appended. Invalid rectangles, unsafe paths and conflicting filenames
stop the export before a ZIP is written.
