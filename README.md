# Asset Documentation

A Python utility for generating PDF asset documentation by inserting completed pages from a source PDF into a master document produced with LibreOffice Writer.

The utility supports:
- Generating a coordinate guide showing page dimensions and fillable PDF fields.
- Populating fillable PDF form fields.
- Inserting additional text at specified positions.
- Erasing existing content in specified areas.
- Replacing existing PDF text.
- Inserting the edited pages into a larger PDF document.

## Requirements

- Python 3
- [PyMuPDF](https://pymupdf.readthedocs.io/)

Install the Python dependency with:

```bash
pip install -r requirements.txt
```

## Usage

### Generate a coordinate guide

```bash
python assets.py guide source.pdf
```

This generates a coordinate grid and the names and positions of fillable fields on each page.

This grid may help in working out coordinates of text on a given page.

### Build the final document

```bash
python assets.py build output.pdf source.pdf data.csv
```

The output document must contain page markers identifying where pages from the source PDF should be inserted.

The current implementation writes the result to `final.pdf`.

## Page markers

In the Writer document, insert a marker where a source PDF page should appear:

```text
[[PDF:3]]
```

This inserts page 3 of the source PDF.

A source page can be inserted more than once by giving each occurrence a distinct suffix:

```text
[[PDF:3a]]
[[PDF:3b]]
[[PDF:3c]]
```

Each distinct marker suffix identifies a separate set of CSV data, while referring to the same source PDF page.

Pages without markers are left unchanged.

## CSV configuration

The CSV file specifies the changes to apply to each source page.

The columns are:

| Column | Description |
|---|---|
| `sheet` | Page marker identifier, including any suffix. |
| `field` | Name of a fillable PDF field to populate. |
| `x` | Horizontal position in millimetres. |
| `y` | Vertical position in millimetres. |
| `width` | Width of the text area or erase area, in millimetres. |
| `size` | Text size, in points. |
| `text` | Text to insert or value to assign to a field. |
| `height` | Height of an erase area, in millimetres. |
| `colour` | RGB fill colour for an erase operation, as a tuple of values from 0 to 1. |
| `action` | Special operation to perform, such as `SUBSTITUTE`. |
| `find` | Existing text to locate when using `SUBSTITUTE`. |

Not all columns are required for every operation.

### Populate a form field

Specify the field name in `field` and its new value in `text`.

### Insert text

Specify `x`, `y`, `width`, `size` and `text`.

Coordinates are measured in millimetres from the top-left corner of the displayed landscape page. Text size is specified in points.

### Erase an area

Set `text` to `ERASE` and provide `x`, `y`, `width` and `height`.

The optional `colour` column specifies the fill colour. It defaults to white if omitted.

### Substitute existing text

Set `action` to `SUBSTITUTE`, specify the original text in `find`, and provide the replacement in `text`.

The replacement is inserted using the original text's position, size and colour. The replacement font is Helvetica Bold.

## Output

The build process produces `final.pdf`. It retains the pages of the original document and replaces each page marker with the corresponding edited source PDF page.

The inserted pages are scaled and centred on the destination page.
