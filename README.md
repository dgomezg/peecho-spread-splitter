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

## Notes

- Sample images are **synthetic** and generated only for demonstration.
- No real photos are included.
- You can safely upload this repository publicly.

## License

MIT
