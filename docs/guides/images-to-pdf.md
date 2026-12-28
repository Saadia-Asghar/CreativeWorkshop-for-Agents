# Put photos into one PDF

Receipts, homework, a signed contract or pages you photographed can go in one
file. Give the first picture, then the others in page order.

```sh
bin/cw run image.convert.pdf page1.jpg --extra_images "page2.jpg,page3.png" -o homework.pdf
```

On Windows, use `bin\cw.cmd` instead of `bin/cw`.

Every picture gets its own page and is shown whole, in the middle, as large as
the margins allow. A small picture is enlarged to fill the page. A TIFF from a
scanner adds all its pages.

| Setting | Default | What it changes |
| --- | --- | --- |
| `paper` | `a4` | `a3`, `a4`, `a5`, `us-letter` or `us-legal`. With `picture`, each page takes the shape of its picture and its longer side matches A4. |
| `orientation` | `auto` | Wide pictures get a landscape page. Choose `portrait` or `landscape` to keep every page the same way. |
| `margin_mm` | `10` | Empty space around each picture, from 0 to 50 mm. |

For an album without borders, run

```sh
bin/cw run image.convert.pdf photo1.jpg --extra_images "photo2.jpg" --paper picture --margin_mm 0 -o album.pdf
```

## What happens to the photos

- Photos taken sideways are turned upright.
- Ordinary JPEG photos keep their exact quality, because they are not
  compressed again. The PDF is about as large as the photos together. To send
  it by email, run `document.pdf.compress` on it.
- Camera notes, such as the place where a photo was taken, are left out.
- Transparent areas become white.

Animated GIF, WebP and PNG files are refused, because one page can't show them.
If a picture can't be read, the message says which one it is and no PDF is made.
To search or copy the words in the finished PDF, run
`document.ocr.searchable-pdf` on it.
