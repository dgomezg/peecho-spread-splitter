#!/usr/bin/env python3
"""
Split landscape spreads (left+right pages in one file) into single portrait pages
and generate a Peecho-ready PDF.

Special cover rule:
- The first file contains [back cover | cover] in a single spread.
- PDF page 1 (cover) = right half of the first file
- PDF last page (back cover) = left half of the first file

Example:
  python3 script/split_spreads_to_peecho_pdf.py \
    --input ./input \
    --output ./output/peecho_magazine.pdf \
    --dpi 300 \
    --export-pages
"""

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import List, Tuple

from PIL import Image
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader


@dataclass(frozen=True)
class PageImage:
    img: Image.Image
    dpi: int
    source_name: str
    side: str  # "L" or "R"


def discover_files(input_dir: Path, extensions: List[str]) -> List[Path]:
    exts = {("." + e.lower().lstrip(".")) for e in extensions}
    files = [p for p in input_dir.iterdir() if p.is_file() and p.suffix.lower() in exts]
    files.sort(key=lambda p: p.name.lower())
    return files


def read_dpi(img: Image.Image, fallback_dpi: int) -> int:
    info = getattr(img, "info", {}) or {}
    if "dpi" in info:
        try:
            xdpi, ydpi = info["dpi"]
            if isinstance(xdpi, (int, float)) and xdpi > 0:
                return int(round(xdpi))
        except Exception:
            pass
    return fallback_dpi


def ensure_rgb(img: Image.Image) -> Image.Image:
    return img if img.mode == "RGB" else img.convert("RGB")


def split_spread(spread_path: Path, fallback_dpi: int) -> Tuple[PageImage, PageImage]:
    with Image.open(spread_path) as im:
        im.load()
        im = ensure_rgb(im)
        dpi = read_dpi(im, fallback_dpi)

        w, h = im.size
        if w < 2:
            raise ValueError(f"Image too small to split: {spread_path.name} ({w}x{h})")

        mid = w // 2  # if odd width, right page gets the extra pixel
        left = im.crop((0, 0, mid, h))
        right = im.crop((mid, 0, w, h))

        return (
            PageImage(left, dpi, spread_path.name, "L"),
            PageImage(right, dpi, spread_path.name, "R"),
        )


def page_size_points(img: Image.Image, dpi: int) -> Tuple[float, float]:
    # PDF points = inches * 72 ; inches = px / dpi
    w_px, h_px = img.size
    return (w_px / dpi * 72.0, h_px / dpi * 72.0)


def build_pdf(pages: List[PageImage], output_pdf: Path) -> None:
    if not pages:
        raise ValueError("No pages to write.")

    first_w_pt, first_h_pt = page_size_points(pages[0].img, pages[0].dpi)
    c = canvas.Canvas(str(output_pdf), pagesize=(first_w_pt, first_h_pt))

    for page in pages:
        w_pt, h_pt = page_size_points(page.img, page.dpi)
        c.setPageSize((w_pt, h_pt))
        c.drawImage(ImageReader(page.img), 0, 0, width=w_pt, height=h_pt, preserveAspectRatio=False)
        c.showPage()

    c.save()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, help="Folder containing spread image files (landscape).")
    ap.add_argument("--output", required=True, help="Output PDF file path.")
    ap.add_argument("--dpi", type=int, default=300, help="Fallback DPI if missing in image metadata. Default: 300.")
    ap.add_argument(
        "--extensions",
        nargs="+",
        default=["jpg", "jpeg", "png", "tif", "tiff"],
        help="Allowed input extensions. Default: jpg jpeg png tif tiff",
    )
    ap.add_argument(
        "--export-pages",
        action="store_true",
        help="Also export individual page images next to the PDF (for inspection).",
    )
    ap.add_argument(
        "--pages-dir",
        default=None,
        help="Where to export pages (default: alongside output PDF as '<outputname>_pages').",
    )
    args = ap.parse_args()

    input_dir = Path(args.input)
    output_pdf = Path(args.output)

    if not input_dir.exists() or not input_dir.is_dir():
        print(f"[ERROR] Input folder not found: {input_dir}", file=sys.stderr)
        return 2

    spread_paths = discover_files(input_dir, args.extensions)
    if not spread_paths:
        print(f"[ERROR] No input files found in {input_dir} (extensions: {args.extensions})", file=sys.stderr)
        return 2

    # Split all spreads
    spreads: List[Tuple[PageImage, PageImage]] = [split_spread(p, args.dpi) for p in spread_paths]

    # Apply special cover rule
    first_left, first_right = spreads[0]
    cover_page = first_right
    backcover_page = first_left

    pages: List[PageImage] = [cover_page]
    for left, right in spreads[1:]:
        pages.extend([left, right])
    pages.append(backcover_page)

    if len(pages) % 2 != 0:
        print(f"[WARN] Output has odd number of pages ({len(pages)}). Peecho magazines typically require even pages.",
              file=sys.stderr)

    # Ensure output dir exists
    output_pdf.parent.mkdir(parents=True, exist_ok=True)

    # Optional export pages
    if args.export_pages:
        if args.pages_dir:
            pages_dir = Path(args.pages_dir)
        else:
            pages_dir = output_pdf.parent / (output_pdf.stem + "_pages")
        pages_dir.mkdir(parents=True, exist_ok=True)

        for i, page in enumerate(pages, start=1):
            out = pages_dir / f"page_{i:03d}.jpg"
            page.img.save(out, quality=95, dpi=(page.dpi, page.dpi))

        print(f"[OK] Exported page images to: {pages_dir}")

    # Build PDF
    build_pdf(pages, output_pdf)

    print(f"[OK] PDF created at {output_pdf}")
    print(f"[INFO] Total pages: {len(pages)} (cover first, back cover last)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())