"""pypdfium2 provider: speaks provider-protocol@1 for PDF text extraction and page rendering."""
import json
import os
import re
import sys

from PIL import Image
import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c

PROVIDER = "pypdfium2"
NONSPACE = re.compile(r"\S")


def _parse_pages(spec, total):
    if not str(spec).strip():
        return list(range(total))
    indices = []
    for part in str(spec).split(","):
        start, dash, end = part.strip().partition("-")
        lo = int(start.strip() or 1)
        hi = int(end.strip() or total) if dash else lo
        if not (start or end) or not 1 <= lo <= hi <= total:
            raise ValueError(f"invalid page selection {part!r} (PDF has {total} pages)")
        indices.extend(range(lo - 1, hi))
    return indices


def _open(path):
    try:
        return pdfium.PdfDocument(path)
    except pdfium.PdfiumError as exc:
        if "password" in str(exc).lower():
            raise ValueError("this PDF is password-protected. Run document.pdf.decrypt on it first") from exc
        raise


def _clean(text):
    """PDFium ends lines with CRLF, and puts a control character where a hyphen ends a line."""
    return text.replace("\r\n", "\n").replace("\x02", "-\n").strip()


def _page_text(textpage):
    """The text on a page, with a space between table cells. PDFium leaves it out when text is read by area.

    Read as a whole the text has a break there, but also inside words with a raised or lowered letter, so the gap decides.
    """
    text = textpage.get_text_bounded()
    if not text:
        return ""
    full = textpage.get_text_range().replace("\ufffe", "\x02")
    if full == text:
        return _clean(text)
    # The index API refers to UTF-16 code units.
    if not full.isascii() and len(full.encode("utf-16-le")) != 2 * len(full):
        return _clean(text)

    visible = "".join(text.split())
    drawn = list(NONSPACE.finditer(full))
    if visible != "".join(full.split()):
        # Bounded extraction omits glyphs entirely outside the page or crop box.
        left, bottom, right, top = textpage.page.get_bbox()
        visible_glyphs = []
        for match in drawn:
            index = pdfium_c.FPDFText_GetCharIndexFromTextIndex(textpage, match.start())
            if index >= 0:
                x0, y0, x1, y1 = textpage.get_charbox(index)
                if x1 >= left and x0 <= right and y1 >= bottom and y0 <= top:
                    visible_glyphs.append(match)
        drawn = visible_glyphs
        if visible != "".join(match.group() for match in drawn):
            return _clean(text)

    places = [match.start() for match in NONSPACE.finditer(text)]
    parts, start = [], 0
    for n in range(1, len(places)):
        before, after = drawn[n - 1].start(), drawn[n].start()
        if places[n] == places[n - 1] + 1 and after > before + 1 and full[before + 1:after].isspace():
            before = pdfium_c.FPDFText_GetCharIndexFromTextIndex(textpage, before)
            after = pdfium_c.FPDFText_GetCharIndexFromTextIndex(textpage, after)
            if before < 0 or after < 0:
                continue
            _, low, right, high = textpage.get_charbox(before, loose=True)
            if textpage.get_charbox(after, loose=True)[0] - right > (high - low) / 2:
                parts.append(text[start:places[n]])
                start = places[n]
    return _clean(" ".join([*parts, text[start:]]))


def extract_text(inp, s, out_dir):
    pdf = _open(inp)
    try:
        total = len(pdf)
        indices = _parse_pages(s.get("pages", ""), total)
        chunks = []
        for idx in indices:
            page = pdf[idx]
            tp = page.get_textpage()
            try:
                chunks.append(_page_text(tp))
            finally:
                tp.close()
                page.close()
    finally:
        pdf.close()
    text = "\n\n".join(chunks) + "\n"
    out = os.path.join(out_dir, "extracted.txt")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return {"text": {"path": out, "format": "txt", "props": {"pages": len(indices), "characters": len(text)}}}


def render_pages(inp, s, out_dir):
    page_num = int(s.get("page", 1))
    dpi = int(s.get("dpi", 150))
    fmt = s.get("format", "png")
    scale = dpi / 72.0

    pdf = _open(inp)
    try:
        pdf.init_forms()  # without this PDFium leaves filled form fields blank
        total = len(pdf)
        if total == 0:
            raise ValueError("PDF has no pages")
        if page_num == 0:
            indices = list(range(total))
        else:
            if page_num < 1 or page_num > total:
                raise ValueError(f"page {page_num} out of range (PDF has {total} pages)")
            indices = [page_num - 1]
        imgs = []
        for idx in indices:
            page = pdf[idx]
            try:
                bitmap = page.render(scale=scale)
                imgs.append(bitmap.to_pil().convert("RGB"))
            finally:
                page.close()
    finally:
        pdf.close()

    if len(imgs) == 1:
        final = imgs[0]
    else:
        w = max(im.width for im in imgs)
        h = sum(im.height for im in imgs)
        final = Image.new("RGB", (w, h), (255, 255, 255))
        y = 0
        for im in imgs:
            final.paste(im, (0, y))
            y += im.height

    ext = "jpg" if fmt == "jpeg" else fmt
    out = os.path.join(out_dir, f"page.{ext}")
    if fmt == "jpeg" and max(final.size) > 65500:
        raise ValueError(f"{final.width}x{final.height} is over JPEG's 65500 pixel limit; "
                         "use format png, a lower dpi or a single page")
    final.save(out, fmt.upper(), dpi=(dpi, dpi))  # so it prints at the size of the page
    return {"image": {"path": out, "format": fmt,
                      "props": {"width": final.width, "height": final.height, "dpi": dpi,
                                "pages_rendered": len(imgs), "format": fmt}}}


HANDLERS = {
    "document.extract.text": extract_text,
    "document.render.pages": render_pages,
}


def invoke(params):
    cap = params["capability"].split("@")[0]
    if cap not in HANDLERS:
        raise LookupError(cap)
    return {"outputs": HANDLERS[cap](params["inputs"]["document"]["path"],
                                     params.get("settings") or {}, params["output_dir"])}


def describe(_params):
    return {"provider": PROVIDER, "upstream_version": getattr(pdfium, "__version__", "5.15.2"),
            "bindings": [f"{k}@1" for k in HANDLERS]}


METHODS = {"describe": describe, "invoke": invoke}


def _error(request_id, code, message, fix):
    return {"jsonrpc": "2.0", "id": request_id,
            "error": {"code": -32000, "message": message,
                      "data": {"code": code, "message": message, "fix": fix}}}


def main():
    for line in sys.stdin:
        if not line.strip():
            continue
        req = json.loads(line)
        rid = req.get("id")
        method = METHODS.get(req.get("method"))
        try:
            if method is None:
                resp = _error(rid, "protocol.unknown-method", f"unknown method {req.get('method')!r}", "use describe or invoke")
            else:
                resp = {"jsonrpc": "2.0", "id": rid, "result": method(req.get("params") or {})}
        except LookupError as exc:
            resp = _error(rid, "provider.unsupported", f"pypdfium2 does not implement {exc}", "check machine.yaml bindings")
        except Exception as exc:
            resp = _error(rid, "provider.failed", f"{type(exc).__name__}: {exc}", "check that the input is a valid PDF")
        sys.stdout.write(json.dumps(resp) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
