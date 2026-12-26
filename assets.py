#!/usr/bin/env python
"""
  assets.py guide source.pdf
      Generate a coordinate grid and list of fillable fields.

  assets.py build output.pdf source.pdf data.csv
      Replace marked pages in output.pdf with edited pages from source.pdf.

In Writer, use a marker such as [[PDF:3]] to insert page 3 of source.pdf.
For multiple instances of the same source page, use distinct suffixes:
[[PDF:3a]], [[PDF:3b]], [[PDF:3c]].

CSV columns:
    sheet,field,x,y,width,size,text,height

Coordinates are in millimetres from the top-left of the displayed
landscape page.

Use 'field' to populate a fillable PDF field.
Use x, y, width and size to insert ordinary text.
Use ERASE with x, y, width and height to redact an area.
"""

import argparse
import ast
import csv
import re
import sys

import pymupdf

MM = 72 / 25.4


def parse_args():
    parser = argparse.ArgumentParser(
        description="Generate and assemble asset documentation PDFs."
    )

    subparsers = parser.add_subparsers(
        dest="action",
        required=True,
    )

    # Common arguments.
    for action in ("guide", "build"):
        subparser = subparsers.add_parser(action)
        subparser.add_argument(
            "--source",
            required=True,
            help="Input PDF document.",
        )
        subparser.add_argument(
            "--output",
            required=True,
            help="Output PDF document.",
        )

        if action == "build":
            subparser.add_argument(
                "--template",
                required=True,
                help="PDF containing the pages to extract and edit.",
            )
            subparser.add_argument(
                "--data-file",
                required=True,
                help="CSV file containing page and field data.",
            )

    return parser.parse_args()


def get_colour(value):
    if not value.strip():
        return (1, 1, 1)

    try:
        colour = ast.literal_eval(value)
    except (ValueError, SyntaxError):
        sys.exit(f"Invalid colour: {value}")

    if (
        not isinstance(colour, (tuple, list))
        or len(colour) != 3
        or any(not isinstance(c, (int, float)) or not 0 <= c <= 1 for c in colour)
    ):
        sys.exit(f"Invalid RGB colour: {value}")

    return tuple(colour)


def guide(source, output):
    doc = pymupdf.open(source)
    for page in doc:
        page.remove_rotation()
        names = [(w.rect, w.field_name) for w in page.widgets()]
        W, H = page.rect.width, page.rect.height
        for axis, limit in (("x", W), ("y", H)):
            for mm in range(0, int(limit / MM) + 1, 10):
                p = mm * MM
                a, b = ((p, 0), (p, H)) if axis == "x" else ((0, p), (W, p))
                page.draw_line(a, b, color=(0.4, 0.6, 1), width=0.3)
                page.insert_text(
                    (p + 1, 8) if axis == "x" else (1, p - 1),
                    str(mm),
                    fontsize=6,
                    color=(0, 0, 1),
                )
        for r, n in names:
            page.draw_rect(r, color=(1, 0, 0), width=0.3)
            page.insert_text((r.x0 + 1, r.y0 + 5), n, fontsize=5, color=(1, 0, 0))
        print(f"page {page.number + 1}: {len(names)} fillable fields")
    doc.bake()
    doc.save(output)


def substitute_text(doc, page, row):
    original = row["find"]
    replacement = row["text"]

    rects = page.search_for(original)
    if not rects:
        sys.exit(f"Cannot find {original!r}")

    rect = rects[0]
    for r in rects[1:]:
        rect |= r

    # Find the span containing the first character.
    spans = [
        (line, span)
        for block in page.get_text("dict")["blocks"]
        for line in block.get("lines", [])
        for span in line["spans"]
        if span["text"].startswith(original[0])
        and pymupdf.Rect(span["bbox"]).intersects(rect)
    ]

    if not spans:
        sys.exit(f"Cannot find formatting for {original!r}")

    span = min(spans, key=lambda item: item[1]["bbox"][0])[1]
    fontsize = span["size"]
    origin = span["origin"]
    colour = span["color"]
    colour = (
        ((colour >> 16) & 255) / 255,
        ((colour >> 8) & 255) / 255,
        (colour & 255) / 255,
    )

    ### Remove the original text.
    page.add_redact_annot(rect, fill=(1, 1, 1))
    page.apply_redactions()
    page = doc.reload_page(page)

    ### Register the extracted font for insertion.
    ##page.insert_font(fontname="subfont", fontbuffer=font_data)

    # Insert the replacement at the original baseline.
    page.insert_text(
        origin,
        replacement,
        fontname="hebo",
        fontsize=fontsize,
        color=colour,
        rotate=90,
    )

    return page


def filled_page(form, number, rows):
    doc = pymupdf.open(form)
    page = doc[number]
    # page.remove_rotation()
    wanted = {r["field"]: r for r in rows if r.get("field")}
    for w in page.widgets():
        if w.field_name in wanted:
            row = wanted.pop(w.field_name)
            value = row["text"]
            if row.get("size"):
                w.text_fontsize = float(row["size"])
            if w.field_type == pymupdf.PDF_WIDGET_TYPE_CHECKBOX:
                w.field_value = bool(value)
            else:
                w.field_value = value
            w.update()
    if wanted:
        sys.exit(f"Page {number + 1} has no field(s): {', '.join(wanted)}")
    doc.bake()  # flatten the form fields
    page = doc.reload_page(page)
    page.set_rotation(0)
    page = doc[number]

    # Substitute existing text.
    for r in rows:
        if r.get("action") == "SUBSTITUTE":
            page = substitute_text(doc, page, r)

    erase = [r for r in rows if not r.get("field") and r["text"] == "ERASE"]
    for r in erase:
        x = float(r["x"]) * MM
        y = float(r["y"]) * MM
        width = float(r["width"]) * MM
        height = float(r["height"]) * MM

        # Convert landscape coordinates to the portrait source page.
        rect = pymupdf.Rect(
            y,
            page.rect.height - x - width,
            y + height,
            page.rect.height - x,
        )

        page.add_redact_annot(rect, fill=get_colour(r["colour"]))
    if erase:
        page.apply_redactions()
        page = doc.reload_page(page)
    for r in rows:
        if r.get("field") or r in erase or r.get("action") == "SUBSTITUTE":
            continue
        x, y = float(r["x"]) * MM, float(r["y"]) * MM
        width = float(r.get("width") or 60) * MM
        size = float(r.get("size") or 9)
        box = pymupdf.Rect(x, y, x + width, page.rect.height)
        if page.insert_textbox(box, r["text"], fontsize=size, fontname="helv") < 0:
            sys.exit(f"Text does not fit: {r['text']}")
    return doc


def build(source, template, data_file, output):
    with open(data_file, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))

    out = pymupdf.open(source)
    used = set()

    for page in out:
        m = re.search(r"\[\[PDF:(\d+)([a-z]?)\]\]", page.get_text())
        if not m:
            continue

        sheet = m[1] + m[2]
        src = filled_page(
            template,
            int(m[1]) - 1,
            [r for r in rows if r["sheet"] == sheet],
        )

        marker_rects = page.search_for(m[0])
        if len(marker_rects) != 1:
            sys.exit(f"Expected one marker {m[0]}, found {len(marker_rects)}")

        page.add_redact_annot(marker_rects[0], fill=(1, 1, 1))
        page.apply_redactions()

        scale = 0.70
        width = page.rect.width * scale
        height = page.rect.height * scale

        rect = pymupdf.Rect(
            (page.rect.width - width) / 2,
            (page.rect.height - height) / 2,
            (page.rect.width + width) / 2,
            (page.rect.height + height) / 2,
        )

        page.show_pdf_page(
            rect,
            src,
            int(m[1]) - 1,
            rotate=270,
        )
        used.add(sheet)

    missing = {r["sheet"] for r in rows} - used
    if missing:
        sys.exit(
            f"CSV has data for sheets with no marker: {', '.join(sorted(missing))}"
        )

    total = out.page_count

    out.save(output, garbage=3, deflate=True)
    print(f"{output}: {total} pages, {len(used)} form pages")


def main():
    args = parse_args()

    if args.action == "guide":
        guide(args.source, args.output)
    elif args.action == "build":
        build(args.source, args.template, args.data_file, args.output)


if __name__ == "__main__":
    main()
