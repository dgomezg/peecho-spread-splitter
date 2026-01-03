# Peecho Magazine Spread Splitter

This project demonstrates how to automatically split **landscape magazine spreads**
(left + right pages in one file) into **single portrait pages** and generate a
**Peecho-compliant PDF**.

## Folder structure

```
peecheo_spread_splitter/
├── script/
│   └── split_spreads_to_peecho_pdf.py
├── sample_input/
│   └── spread_01.jpg ...
├── sample_output/
│   └── magazine.pdf
```

## Rules implemented

- Each input image is a full spread (landscape).
- The **first spread** contains:
  - Left = back cover
  - Right = front cover
- PDF order:
  1. Cover (right side of first spread)
  2. Interior pages (left then right)
  3. Back cover (left side of first spread)
- RGB images
- 300 DPI layout
- One single PDF, ready for Peecho magazine upload.

## Requirements

```bash
pip install pillow reportlab
```

## How to run

From the project root:

```bash
python script/split_spreads_to_peecho_pdf.py
```

The generated PDF will appear in:

```
sample_output/magazine.pdf
```

## How to run it

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install pillow reportlab

python3 split_spreads_to_peecho_pdf.py \
  --input ./spreads \
  --output ./out/magazine.pdf \
  --dpi 300 \
  --export-pages
```

This will also generate exported_pages/page_001.jpg, page_002.jpg, etc., so you can quickly verify ordering before upload.

## How to use it

### Normal (production)

```bash
python3 script/split_spreads_to_peecho_pdf.py \
  --input ./input \
  --output ./output/peecho_magazine.pdf \
  --dpi 300
```

### Adding page numbers

#### Default case

Default case: skip cover + inside cover, start numbering at first “real” content page.

```bash
python3 script/split_spreads_to_peecho_pdf.py \
  --input ./input \
  --output ./output/peecho_magazine.pdf \
  --dpi 300 \
  --page-numbers 
```

this is equivalent to:

```bash
python3 script/split_spreads_to_peecho_pdf.py \
  --input ./input \
  --output ./output/peecho_magazine.pdf \
  --dpi 300 \
  --page-numbers \
  --page-number-from 3 \
  --page-number-to -2 \
  --page-number-start 1
```

### Resizing to target page dimensions (cover resize)

#### Reszing to standard page dimensions

##### A4 portrait pages

```bash
python3 script/split_spreads_to_peecho_pdf.py \
  --input ./input \
  --output ./output/peecho_magazine.pdf \
  --dpi 300 \
  --size A4 --orientation portrait
```

##### US Letter landscape pages

```bash
... --size Letter --orientation landscape
```

##### A5 landscape pages

```bash
... --size A5 --orientation landscape
```



#### Resizing to specific dimensions

To adapt the page height to a specific one, you can use `--target-height-mm`  and `--target-width-mm`.

Example: Make every page exactly 297mmx210mm (A4 size), at 300 DPI

```bash
python3 script/split_spreads_to_peecho_pdf.py \
  --input ./input \
  --output ./output/peecho_magazine_PREVIEW.pdf \
  --dpi 300 \
  --target-height-mm 297 \
  --target-width-mm 210 \
  --preview-safe-margins \
  --page-numbers \
  --page-number-to -2
```



If you only want to downscale, not upscale, you can use 

```bash
... --target-height-mm 297 --target-width-mm 210 --no-upscale
```

### Preview with safe margins (10mm)

```bash
python3 script/split_spreads_to_peecho_pdf.py \
  --input ./input \
  --output ./output/peecho_magazine_PREVIEW.pdf \
  --dpi 300 \
  --preview-safe-margins
```

### Preview with a different margin (example 12mm)

```bash
python3 script/split_spreads_to_peecho_pdf.py \
  --input ./input \
  --output ./output/peecho_magazine_PREVIEW.pdf \
  --dpi 300 \
  --preview-safe-margins
```



## Notes about Peecho compliance (what the script does and doesn’t do)


What it does:

- 	Produces one single PDF with cover + content + back cover as single pages.  ￼
- 	Keeps pages in portrait by splitting spreads.
- 	Keeps RGB pixels (converts if necessary).  ￼
- 	Uses 300 DPI by default (or image DPI if embedded).  ￼
- 	Warns if page count ends up odd (Peecho wants even pages).  ￼
- 	Does not add bleed/crop marks.  ￼

What it can’t automatically guarantee (because it’s design-dependent):
-	That you respected the minimum 10mm margin inside your artwork.  ￼
(The script won’t modify your composition — it assumes your PSDs are already correctly designed.)

## License

MIT
