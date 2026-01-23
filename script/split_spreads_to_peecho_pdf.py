#!/usr/bin/env python3
import argparse
import time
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

def draw_page_number(c: canvas.Canvas,
                     pdf_page_index: int,
                     printed_number: int,
                     w_pt: float,
                     h_pt: float,
                     font_size: float,
                     margin_mm: float):
    """
    Draw number in bottom outer corner.
    - Odd PDF pages: right page -> bottom-right
    - Even PDF pages: left page -> bottom-left
    """
    margin_pt = mm_to_pt(margin_mm)

    c.saveState()
    c.setFillColor(colors.black)
    c.setFont("Helvetica", font_size)

    y = margin_pt  # distance from bottom

    text = str(printed_number)

    if pdf_page_index % 2 == 0:
        # left page -> bottom-left
        x = margin_pt
        c.drawString(x, y, text)
    else:
        # right page -> bottom-right
        x = w_pt - margin_pt
        c.drawRightString(x, y, text)

    c.restoreState()

def resolve_page_number_to(page_number_to: int, total_pages: int) -> int:
    """
    Resolve --page-number-to:
      >0  : absolute PDF page index (1-based)
       0  : last page
      <0  : count from end (0=last, -1=last-1, ...)
    Returns an absolute page index clamped to [1, total_pages].
    """
    if total_pages < 1:
        return 1

    if page_number_to > 0:
        resolved = page_number_to
    elif page_number_to == 0:
        resolved = total_pages
    else:
        resolved = total_pages + page_number_to  # -1 => total_pages-1

    return max(1, min(resolved, total_pages))

def mm_to_px(mm: float, dpi: int) -> int:
    # inches = mm / 25.4 ; pixels = inches * dpi
    return int(round((mm / 25.4) * dpi))


def resize_to_height(img: Image.Image, target_h_px: int, no_upscale: bool) -> Image.Image:
    """
    Resize keeping aspect ratio so the image height becomes target_h_px.
    Uses high-quality resampling.
    """
    w, h = img.size
    if target_h_px <= 0:
        return img

    if no_upscale and target_h_px > h:
        return img  # keep original, don't upscale

    if target_h_px == h:
        return img

    new_w = int(round(w * (target_h_px / h)))
    return img.resize((new_w, target_h_px), resample=Image.LANCZOS)


def resize_and_crop_cover(
    img: Image.Image,
    target_w_px: int,
    target_h_px: int
) -> Image.Image:
    """
    Resize image proportionally so it covers the target size,
    then crop excess from outer borders (center crop).
    """
    src_w, src_h = img.size

    scale = max(target_w_px / src_w, target_h_px / src_h)

    new_w = int(round(src_w * scale))
    new_h = int(round(src_h * scale))

    img = img.resize((new_w, new_h), resample=Image.LANCZOS)

    # Crop center
    left = max(0, (new_w - target_w_px) // 2)
    top = max(0, (new_h - target_h_px) // 2)

    right = left + target_w_px
    bottom = top + target_h_px

    return img.crop((left, top, right, bottom))

def crop_cover_back_spine_front(
    cover_img: Image.Image,
    page_w_px: int,
    spine_w_px: int,
) -> tuple[Image.Image, Image.Image, Image.Image]:
    """
    cover_img must be exactly (2*page_w_px + spine_w_px, target_h_px)
    Returns (back_cover, spine, front_cover)
    """
    w, h = cover_img.size
    expected_w = 2 * page_w_px + spine_w_px
    if w != expected_w:
        raise ValueError(f"Cover image width {w}px != expected {expected_w}px after resizing/cropping.")

    # Back cover = leftmost page_w
    back = cover_img.crop((0, 0, page_w_px, h)).copy()

    # Spine = centered strip
    spine_left = page_w_px
    spine_right = page_w_px + spine_w_px
    spine = cover_img.crop((spine_left, 0, spine_right, h)).copy()

    # Front cover = rightmost page_w
    front_left = page_w_px + spine_w_px
    front = cover_img.crop((front_left, 0, front_left + page_w_px, h)).copy()

    return back, spine, front


def write_single_image_pdf(pil_img: Image.Image, dpi: int, pdf_path: Path, jpeg_quality: int = 90) -> None:
    """
    Write a single-page PDF containing pil_img at 1:1 physical size based on dpi.
    """
    pdf_path.parent.mkdir(parents=True, exist_ok=True)

    w_pt = px_to_pt(pil_img.size[0], dpi)
    h_pt = px_to_pt(pil_img.size[1], dpi)

    c = canvas.Canvas(str(pdf_path), pagesize=(w_pt, h_pt))
    ir = pil_to_imagereader_jpeg(pil_img, dpi=dpi, quality=jpeg_quality)
    c.drawImage(ir, 0, 0, width=w_pt, height=h_pt, preserveAspectRatio=False)
    c.showPage()
    c.save()


STANDARD_SIZES_MM = {
    # stored as (width_mm, height_mm) for PORTRAIT
    "A5": (148.0, 210.0),
    "A4": (210.0, 297.0),
    "Letter": (216.0, 280.0),  # per peecho size specifications table (note: US Letter is commonly 215.9 x 279.4)
}


def resolve_target_mm_from_size(size: str, orientation: str) -> tuple[float, float]:
    """
    Returns (target_width_mm, target_height_mm) for a SINGLE page.
    """
    w, h = STANDARD_SIZES_MM[size]
    if orientation.lower() == "landscape":
        return (h, w)
    return (w, h)

def main() -> int:
    start_time = time.perf_counter()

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

    ap.add_argument("--page-numbers", action="store_true",
                    help="Draw page numbers on selected pages in the bottom outer corner.")
    ap.add_argument("--page-number-from", type=int, default=3,
                    help="First PDF page index (1-based) that will receive a printed page number.")
    ap.add_argument("--page-number-to", type=int, default=-2,
                    help=("Last PDF page index (1-based, inclusive) that will receive a printed page number. "
                      "You can also pass 0 (meaning last page), or a negative value meaning "
                      "'count from the end' (e.g. 0=last, -1=last-1). Default: 0."))
    ap.add_argument("--page-number-start", type=int, default=1,
                    help="Printed number to use for --page-number-from.")
    ap.add_argument("--page-number-font-size", type=float, default=10.0,
                    help="Font size for page numbers.")
    ap.add_argument("--page-number-margin-mm", type=float, default=12.0,
                    help="Distance from the outer/bottom edges in mm.")

    ap.add_argument("--target-height-mm", type=float, default=None,
                    help="Target SINGLE-page height in mm. Used together with --target-width-mm.")
    ap.add_argument("--target-width-mm", type=float, default=None,
                    help="Target SINGLE-page width in mm. Used together with --target-height-mm.")
    ap.add_argument(
        "--no-upscale",
        action="store_true",
        help="If set with --target-height-mm, never upscale (only downscale).",
    )

    ap.add_argument("--size", choices=["A5", "A4", "Letter"], default=None,
                    help="Predefined page size. If set, it defines --target-width-mm/--target-height-mm.")
    ap.add_argument("--orientation", choices=["portrait", "landscape"], default="portrait",
                    help="Orientation for --size. Default: portrait.")    

    ap.add_argument("--jpeg-quality", type=int, default=90,
                    help="JPEG quality when embedding pages in PDF. Default: 90.")

    ap.add_argument(
        "--spine-from-cover-mm",
        type=float,
        default=None,
        help=("Extract spine from the first (cover) spread and write a separate PDF. "
            "Value is spine width in mm (e.g. 14.8). Requires --target-width-mm and --target-height-mm."),
    )

    args = ap.parse_args()
    

    # If --size is provided, set target width/height automatically (single page dims)
    if args.size:
        tw, th = resolve_target_mm_from_size(args.size, args.orientation)
        args.target_width_mm = tw
        args.target_height_mm = th

    # Validate that width/height are both provided or neither
    if (args.target_height_mm is None) ^ (args.target_width_mm is None):
        print("[ERROR] You must specify BOTH --target-height-mm and --target-width-mm (or use --size).",
            file=sys.stderr)
        return 2

    if args.spine_from_cover_mm is not None:
        if args.target_width_mm is None or args.target_height_mm is None:
            print("[ERROR] --spine-from-cover-mm requires --target-width-mm and --target-height-mm (or --size).",
                file=sys.stderr)
            return 2
        if args.spine_from_cover_mm <= 0:
            print("[ERROR] --spine-from-cover-mm must be > 0.", file=sys.stderr)
            return 2
    
    input_dir = Path(args.input)
    output_pdf = Path(args.output)

    if not input_dir.is_dir():
        print(f"[ERROR] Input folder not found: {input_dir}", file=sys.stderr)
        return 2

    spread_files = discover_files(input_dir, args.extensions)
    if not spread_files:
        print(f"[ERROR] No input files found in {input_dir} for extensions {args.extensions}", file=sys.stderr)
        return 2

    total_pages = 2 * len(spread_files)

    resolved_page_number_from = max(1, args.page_number_from)
    resolved_page_number_to = resolve_page_number_to(args.page_number_to, total_pages)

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

        # Optional: resample to a specific physical height in mm
        if args.target_height_mm is not None:
            target_h_px = mm_to_px(args.target_height_mm, dpi)
            pil_img = resize_to_height(pil_img, target_h_px, args.no_upscale)
    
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

        # Optional page numbers
        if args.page_numbers and (resolved_page_number_from <= page_counter <= resolved_page_number_to):
            printed = args.page_number_start + (page_counter - resolved_page_number_from)
            draw_page_number(
                c=c,
                pdf_page_index=page_counter,
                printed_number=printed,
                w_pt=w_pt,
                h_pt=h_pt,
                font_size=args.page_number_font_size,
                margin_mm=args.page_number_margin_mm,
            )

        c.showPage()

        # Optional export of page JPG
        if pages_dir:
            out = pages_dir / f"page_{page_counter:03d}.jpg"
            pil_img.save(out, quality=95, dpi=(dpi, dpi))

        print(f"[OK] Page {page_counter:03d}: {label}")

    # --- Process first spread: (L=back cover, R=cover) ---
    # --- Process first spread (cover) ---
    with Image.open(spread_files[0]) as im:
        im.load()
        im = im.convert("RGB")
        dpi = read_dpi(im, args.dpi)

        # If spine extraction enabled, treat cover as back+spine+front
        if args.spine_from_cover_mm is not None:
            page_w_px = mm_to_px(args.target_width_mm, dpi)
            target_h_px = mm_to_px(args.target_height_mm, dpi)
            spine_w_px = mm_to_px(args.spine_from_cover_mm, dpi)

            target_cover_w_px = 2 * page_w_px + spine_w_px

            # If cover already matches target pixel size (allow 1px tolerance), keep it
            w0, h0 = im.size
            if not (abs(w0 - target_cover_w_px) <= 1 and abs(h0 - target_h_px) <= 1):
                im = resize_and_crop_cover(im, target_cover_w_px, target_h_px)
            else:
                # normalize to exact size if off by 1 px due to rounding
                if (w0, h0) != (target_cover_w_px, target_h_px):
                    im = im.crop((0, 0, min(w0, target_cover_w_px), min(h0, target_h_px))).copy()
                    # If still not exact, fall back to resizing/cropping
                    if im.size != (target_cover_w_px, target_h_px):
                        im = resize_and_crop_cover(im, target_cover_w_px, target_h_px)

            back_img, spine_img, front_img = crop_cover_back_spine_front(im, page_w_px, spine_w_px)

            # Write spine PDF next to main output
            spine_pdf = output_pdf.with_name(output_pdf.stem + "-cover-spine.pdf")
            write_single_image_pdf(spine_img, dpi, spine_pdf, jpeg_quality=args.jpeg_quality)
            print(f"[OK] Spine PDF created at {spine_pdf}")

            # Main PDF: cover first, back cover last
            write_page(front_img, dpi, f"FRONT COVER from {spread_files[0].name}")
            backcover_img = back_img
            backcover_dpi = dpi

        else:
            # Old behavior: simple split into (back | front)
            left, right = split_spread(im)
            write_page(right, dpi, f"COVER (R) from {spread_files[0].name}")
            backcover_img = left
            backcover_dpi = dpi
            
    # --- Process interior spreads ---
    for idx, f in enumerate(spread_files[1:], start=2):
        with Image.open(f) as im:
            im.load()
            im = im.convert("RGB")
            dpi = read_dpi(im, args.dpi)
            # Optional: resize & crop spread to target size
            if args.target_height_mm and args.target_width_mm:
                target_h_px = mm_to_px(args.target_height_mm, dpi)
                target_w_px = mm_to_px(args.target_width_mm, dpi) * 2
                im = resize_and_crop_cover(im, target_w_px, target_h_px)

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

    elapsed = time.perf_counter() - start_time
    minutes, seconds = divmod(elapsed, 60)

    print(f"[INFO] Total execution time: {minutes:.0f}m {seconds:.2f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())