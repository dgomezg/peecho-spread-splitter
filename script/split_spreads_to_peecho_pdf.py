#!/usr/bin/env python3
import argparse
import io
import sys
from pathlib import Path
from typing import List, Optional

from PIL import Image
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader
from reportlab.lib import colors


def mm_to_pt(mm: float) -> float:
    return (mm / 25.4) * 72.0


def read_dpi(img: Image.Image, fallback_dpi: int) -> int:
    info = getattr(img, "info", {}) or {}
    if "dpi" in info:
        try:
            xdpi, _ = info["dpi"]
            if isinstance(xdpi, (int, float)) and xdpi > 0:
                return int(round(xdpi))
        except Exception:
            pass
    return fallback_dpi


def discover_files(input_dir: Path, extensions: List[str]) -> List[Path]:
    exts = {("." + e.lower().lstrip(".")) for e in extensions}
    files = [p for p in input_dir.iterdir() if p.is_file() and p.suffix.lower() in exts]
    files.sort(key=lambda p: p.name.lower())
    return files


def split_spread(im: Image.Image):
    w, h = im.size
    mid = w // 2
    # .copy() so we can safely close the original image file right away
    left = im.crop((0, 0, mid, h)).copy()
    right = im.crop((mid, 0, w, h)).copy()
    return left, right


def px_to_pt(px: int, dpi: int) -> float:
    return (px / dpi) * 72.0


def pil_to_imagereader_jpeg(img: Image.Image, dpi: int, quality: int = 90) -> ImageReader:
    """
    Convert the cropped PIL image to a JPEG in-memory stream.
    This usually speeds up ReportLab embedding and reduces PDF size.
    """
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality, dpi=(dpi, dpi), optimize=True)
    buf.seek(0)
    return ImageReader(buf)


def draw_safe_margin(c: canvas.Canvas, w_pt: float, h_pt: float, margin_mm: float):
    margin_pt = mm_to_pt(margin_mm)
    c.saveState()
    c.setStrokeColor(colors.black)
    c.setLineWidth(0.75)
    c.setDash(6, 4)
    c.rect(margin_pt, margin_pt, w_pt - 2 * margin_pt, h_pt - 2 * margin_pt, stroke=1, fill=0)
    c.restoreState()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, help="Folder containing spread image files (landscape).")
    ap.add_argument("--output", required=True, help="Output PDF file path.")
    ap.add_argument("--dpi", type=int, default=300, help="Fallback DPI if missing in metadata. Default: 300.")
    ap.add_argument("--extensions", nargs="+", default=["jpg", "jpeg", "png", "tif", "tiff"])
    ap.add_argument("--export-pages", action="store_true", help="Export individual pages as JPG for inspection.")
    ap.add_argument("--pages-dir", default=None, help="Export folder for pages (default: <output>_pages).")

    ap.add_argument("--preview-safe-margins", action="store_true",
                    help="Draw dashed safe margin rectangle on each page.")
    ap.add_argument("--safe-margin-mm", type=float, default=10.0,
                    help="Safe margin in mm for preview mode. Default: 10.")

    ap.add_argument("--jpeg-quality", type=int, default=90,
                    help="JPEG quality when embedding pages in PDF. Default: 90.")

    args = ap.parse_args()

    input_dir = Path(args.input)
    output_pdf = Path(args.output)

    if not input_dir.is_dir():
        print(f"[ERROR] Input folder not found: {input_dir}", file=sys.stderr)
        return 2

    spread_files = discover_files(input_dir, args.extensions)
    if not spread_files:
        print(f"[ERROR] No input files found in {input_dir} for extensions {args.extensions}", file=sys.stderr)
        return 2

    output_pdf.parent.mkdir(parents=True, exist_ok=True)

    pages_dir: Optional[Path] = None
    if args.export_pages:
        pages_dir = Path(args.pages_dir) if args.pages_dir else (output_pdf.parent / f"{output_pdf.stem}_pages")
        pages_dir.mkdir(parents=True, exist_ok=True)

    # We need to know the first page size to create the PDF canvas
    # Cover = RIGHT HALF of first spread
    # Back cover = LEFT HALF of first spread (written last)
    backcover_img: Optional[Image.Image] = None
    backcover_dpi: Optional[int] = None

    c: Optional[canvas.Canvas] = None
    page_counter = 0

    def write_page(pil_img: Image.Image, dpi: int, label: str):
        nonlocal c, page_counter
        page_counter += 1

        w_pt = px_to_pt(pil_img.size[0], dpi)
        h_pt = px_to_pt(pil_img.size[1], dpi)

        if c is None:
            c = canvas.Canvas(str(output_pdf), pagesize=(w_pt, h_pt))
        else:
            c.setPageSize((w_pt, h_pt))

        # Embed image
        ir = pil_to_imagereader_jpeg(pil_img, dpi=dpi, quality=args.jpeg_quality)
        c.drawImage(ir, 0, 0, width=w_pt, height=h_pt, preserveAspectRatio=False)

        # Optional preview overlay
        if args.preview_safe_margins:
            draw_safe_margin(c, w_pt, h_pt, args.safe_margin_mm)

        c.showPage()

        # Optional export of page JPG
        if pages_dir:
            out = pages_dir / f"page_{page_counter:03d}.jpg"
            pil_img.save(out, quality=95, dpi=(dpi, dpi))

        print(f"[OK] Page {page_counter:03d}: {label}")

    # --- Process first spread: (L=back cover, R=cover) ---
    with Image.open(spread_files[0]) as im:
        im.load()
        im = im.convert("RGB")
        dpi = read_dpi(im, args.dpi)

        left, right = split_spread(im)
        # Write cover first (right)
        write_page(right, dpi, f"COVER (R) from {spread_files[0].name}")

        # Keep back cover for the end
        backcover_img = left
        backcover_dpi = dpi

    # --- Process interior spreads ---
    for idx, f in enumerate(spread_files[1:], start=2):
        with Image.open(f) as im:
            im.load()
            im = im.convert("RGB")
            dpi = read_dpi(im, args.dpi)
            left, right = split_spread(im)

            write_page(left, dpi, f"L from {f.name}")
            write_page(right, dpi, f"R from {f.name}")

    # --- Write back cover last ---
    if backcover_img is not None and backcover_dpi is not None:
        write_page(backcover_img, backcover_dpi, f"BACK COVER (L) from {spread_files[0].name}")

    if c is None:
        print("[ERROR] PDF canvas was not created.", file=sys.stderr)
        return 2

    c.save()
    print(f"[OK] PDF created at {output_pdf}")
    print(f"[INFO] Total pages: {page_counter}")
    if page_counter % 2 != 0:
        print(f"[WARN] Odd number of pages ({page_counter}). Many magazine workflows require even pages.",
              file=sys.stderr)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())