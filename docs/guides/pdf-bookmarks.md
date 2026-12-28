# Navigate a PDF by its headings

Use this on a manual or report with selectable text and no existing bookmarks.
It adds a navigation outline without inserting a table of contents into the pages.

```sh
bin/cw run document.pdf.bookmarks conformance/fixtures/document/headings.pdf -o linked.pdf
```

Open the bookmarks panel in your PDF reader. Expand **Planning** to find
**Materials** on page 1. Expand **Printing** to jump to **First proof** on page 2.
The repeated workshop name at the top of both pages is skipped.

## Keep only chapter headings

The sample uses 23-point chapters and 15-point sections. Set a 20-point cutoff
to get just the two chapters.

```sh
bin/cw run document.pdf.bookmarks conformance/fixtures/document/headings.pdf --min_size 20 -o chapters.pdf
```

By default, the most common font size by character count is treated as body
text. Lines at least 15% larger become candidates. Smaller headings nest
under larger ones. Repeated titles in the top or bottom tenth of the page,
plain numbers and lines longer than 150 characters are skipped.

Check the result on layouts with columns or large captions. Size alone cannot
distinguish every heading, and a heading split over two lines can yield two entries.
Use a minimum size for slides with little body text. Image-only scans and invisible
OCR text do not provide visible headings. Existing bookmarks are never replaced.
