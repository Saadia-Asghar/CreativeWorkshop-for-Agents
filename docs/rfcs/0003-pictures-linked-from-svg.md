# RFC 0003: Keep the pictures an SVG links to

- **Status:** proposed
- **Affects:** `pipeline@1` (how an SVG enters the store), every utility that takes a `Vector`, [issue #339](https://github.com/imagine-art/CreativeWorkshop-for-Agents/issues/339)

## Problem

Design tools can save an SVG that links to a picture next to it, as `<image href="photo.png">`. The engine copies the SVG into the store under another name, so the link leads nowhere when a tool opens it. `vector.render.raster`, `vector.svg.normalize`, `vector.text.to-path` and the web recipes finish without the picture and without a warning.

A tool cannot fix this, because it never sees the original folder.

## Proposal

When a run takes a `Vector`, the pipeline embeds the pictures that the SVG links to before it stores the file:

- It replaces the `href` or `xlink:href` of `<image>` and `<feImage>` with a `data:` URI. The rest of the file stays as written, byte for byte.
- It embeds only PNG, JPEG, GIF, WebP and SVG files, reached by a relative link, in the SVG's own folder or below it. Web addresses, absolute paths and links that lead out of the folder, also through a symlink, stay as they are.
- Links are read much as a browser reads them: `photo%201.png` finds `photo 1.png` and `photo.png?v=2` finds `photo.png`.
- A picture over 7 MB stays a link, because as text a larger one soon passes the 10 million characters that the XML parser behind `vector.convert.pdf` accepts in one value. All embedded copies together stay within 40 MB (before encoding), where each use of a picture counts.
- A picture that cannot be read stays a link. The run goes on without it, as today.
- Utilities that take `Any`, such as `media.hash.checksum`, still get the original file. Inside a recipe that takes a `Vector`, every step gets the file with the pictures.

The stored hash then covers the pictures too, so editing `photo.png` no longer returns an old cached result.

## Compatibility

- An SVG without such links is stored byte for byte as today, with the same hash.
- An SVG with such links gives a new result: the picture is there.
- Tools that return an SVG, such as `vector.svg.optimize`, now return one with the pictures inside. It is larger, it no longer breaks when it is moved to another folder, and whoever gets it also gets the full pictures.
- A picture is about a third larger as text and is read into memory. Runs with large pictures use more of both memory and store space.
- An SVG in UTF-16 or another multi-byte encoding than UTF-8 is stored as today, without its pictures. An `<image>` that is written inside an entity in the DOCTYPE also keeps its link.
- `vector.convert.pdf` draws PNG and JPEG pictures only. GIF, WebP and SVG pictures, and `<feImage>`, are still missing from a PDF. That is a limit of the tool, also for pictures that were embedded before.

## Alternatives

- **Pass the original folder to the tools.** Every SVG tool would need its own handling, tools could read outside the store, and the cache would miss edits to a picture.
- **Embed only for tools that ask for it in their contract.** `vector.svg.optimize` would keep small files, but a chain such as optimize, then render, would lose the picture again.
- **Stop when a linked picture cannot be loaded.** This is honest, but it stops runs that finish today and does not help when the picture is right there.

## Open questions

- Should a relative link to a missing file stop the run, give a warning, or stay silent as today? This proposal leaves it silent.
- Are 7 MB for one picture and 40 MB for all of them the right limits?

## Acceptance checks

- A PNG or JPEG picture next to the SVG, or in a folder below it, shows up in the PNG, the PDF and the normalized SVG, and in the web recipes.
- Links to missing files, other file types, other folders and web addresses leave the SVG unchanged. So do links inside comments and CDATA, and pictures over the size limit or without read permission.
- `media.hash.checksum` reports the hash of the original file.
- Editing the picture gives a new result, and running again without an edit uses the cache.

A working version with these tests is on the branch [`feat/embed-linked-pictures`](https://github.com/Saadia-Asghar/CreativeWorkshop-for-Agents/tree/feat/embed-linked-pictures).
