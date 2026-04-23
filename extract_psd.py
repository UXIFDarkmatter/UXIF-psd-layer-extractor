"""
Extract top-level PSD layers/groups into per-layer PNGs/JPGs + a layers.json manifest.

Convention:
  - Each top-level node in the PSD (layer OR group) = one exported plane.
  - Groups are flattened to a single trimmed transparent PNG (or JPEG if opaque).
  - Layer panel order is preserved; bottom-of-panel = back of z-order (index 0).
  - Name prefix "_" or "hidden_" skips the node (reference/scratch material).
  - Hidden nodes are skipped unless --include-hidden is passed.
  - Optional hints encoded in the layer name (pass-through into the manifest):
      "fg_dino@parallax=0.6@opaque@blend=screen"
      -> {"parallax": 0.6, "opaque": True, "blend": "screen"}
    Flag-style hints (no =value) become {"key": True}.

Output:
  out/
    00_<name>.png (or .jpg)
    01_<name>.png
    ...
    composite.jpg       — flat render of the whole PSD
    layers.json         — manifest with canvas size, per-plane bounds, opacity,
                          blend mode, hints, and file references

Install:
  pip install -r requirements.txt

Usage:
  python extract_psd.py input.psd --out ./out
  python extract_psd.py input.psd --max-width 3200         # larger downsample target
  python extract_psd.py input.psd --max-width 0            # full PSD resolution
  python extract_psd.py input.psd --include-hidden
  python extract_psd.py input.psd --clean                  # wipe existing outputs first
  python extract_psd.py input.psd --zip                    # also produce <name>.figma.zip for the Figma plugin
"""

import argparse
import json
import re
import sys
import zipfile
from pathlib import Path

from PIL import Image
from psd_tools import PSDImage


SKIP_PREFIXES = ("_", "hidden_", "hidden-")


def parse_node_name(raw_name: str):
    """'fg_dino@parallax=0.6@opaque' -> ('fg_dino', {'parallax': 0.6, 'opaque': True})"""
    parts = [p.strip() for p in raw_name.split("@")]
    name = parts[0]
    hints = {}
    for part in parts[1:]:
        if "=" not in part:
            key = part.strip()
            if key:
                hints[key] = True
            continue
        key, value = part.split("=", 1)
        key = key.strip()
        value = value.strip()
        try:
            hints[key] = int(value)
            continue
        except ValueError:
            pass
        try:
            hints[key] = float(value)
            continue
        except ValueError:
            pass
        hints[key] = value
    return name, hints


def sanitize_filename(name: str) -> str:
    safe = re.sub(r"[^a-z0-9_\-]+", "_", name.lower())
    safe = re.sub(r"_+", "_", safe).strip("_")
    return safe or "layer"


def blend_mode_name(mode) -> str:
    if mode is None:
        return "normal"
    name = getattr(mode, "name", None)
    return (name or str(mode)).lower()


def extract(
    psd_path,
    out_dir="./out",
    max_width=2400,
    clean=False,
    make_zip=False,
    jpeg_quality=88,
    include_hidden=False,
    progress=None,
):
    """Core extraction. progress is an optional callback:
        progress(message: str, pct: float | None) -> None
    pct is a 0.0–1.0 fraction for a progress bar, or None for indeterminate.
    Returns a dict with manifest_path, zip_path (or None), out_dir, layer_count.
    """
    def _log(msg, pct=None):
        if progress:
            progress(msg, pct)
        elif sys.stdout is not None:  # sys.stdout can be None in PyInstaller --windowed builds
            print(msg)

    psd_path = Path(psd_path)
    out_dir = Path(out_dir)

    if not psd_path.exists():
        raise FileNotFoundError(f"PSD not found at {psd_path}")

    out_dir.mkdir(parents=True, exist_ok=True)

    if clean:
        removed = 0
        for pattern in ("*.png", "*.jpg", "*.json"):
            for f in out_dir.glob(pattern):
                f.unlink()
                removed += 1
        _log(f"Cleaned {removed} existing file(s) from {out_dir}", 0.02)

    _log(f"Reading {psd_path.name}...", 0.05)
    psd = PSDImage.open(psd_path)
    src_canvas_w, src_canvas_h = psd.size

    if max_width > 0 and src_canvas_w > max_width:
        scale = max_width / src_canvas_w
    else:
        scale = 1.0
    out_canvas_w = round(src_canvas_w * scale)
    out_canvas_h = round(src_canvas_h * scale)

    layers_out = []
    used_filenames = set()

    top_level_nodes = list(psd)
    n_total = len(top_level_nodes) or 1

    for pos, node in enumerate(top_level_nodes):
        raw_name = node.name or f"layer_{pos}"
        base_pct = 0.1 + 0.7 * (pos / n_total)

        if raw_name.lower().startswith(SKIP_PREFIXES):
            _log(f"  [skip prefix]  {raw_name!r}", base_pct)
            continue
        if not node.visible and not include_hidden:
            _log(f"  [skip hidden] {raw_name!r}", base_pct)
            continue

        name, hints = parse_node_name(raw_name)

        bbox = node.bbox
        if bbox is None:
            _log(f"  [skip empty]  {name!r}", base_pct)
            continue
        left, top, right, bottom = bbox
        width = right - left
        height = bottom - top
        if width <= 0 or height <= 0:
            _log(f"  [skip 0-size] {name!r}", base_pct)
            continue

        _log(f"Extracting {name} ({pos + 1}/{n_total})...", base_pct)
        image = node.composite()
        if image is None:
            _log(f"  [skip null]   {name!r}", base_pct)
            continue

        if image.size != (width, height):
            image = image.crop((left, top, right, bottom))
        if image.mode != "RGBA":
            image = image.convert("RGBA")

        if scale != 1.0:
            sx = round(left * scale)
            sy = round(top * scale)
            sw = max(1, round(width * scale))
            sh = max(1, round(height * scale))
            image = image.resize((sw, sh), Image.LANCZOS)
        else:
            sx, sy, sw, sh = left, top, width, height

        sbase = sanitize_filename(name)
        filename = f"{len(layers_out):02d}_{sbase}.png"
        if filename in used_filenames:
            i = 2
            while f"{len(layers_out):02d}_{sbase}_{i}.png" in used_filenames:
                i += 1
            filename = f"{len(layers_out):02d}_{sbase}_{i}.png"
        used_filenames.add(filename)

        if image.mode == "RGBA":
            truly_opaque = image.split()[-1].getextrema()[0] >= 250
        else:
            truly_opaque = True
        hint_opaque = bool(hints.get("opaque")) or hints.get("encoding") in ("jpg", "jpeg")

        if truly_opaque or hint_opaque:
            if image.mode == "RGBA":
                flat = Image.new("RGB", image.size, (255, 255, 255))
                flat.paste(image, mask=image.split()[-1])
                image = flat
            elif image.mode != "RGB":
                image = image.convert("RGB")
            filename = filename.rsplit(".", 1)[0] + ".jpg"
            image.save(out_dir / filename, "JPEG", quality=jpeg_quality, optimize=True)
        else:
            image.save(out_dir / filename, "PNG", optimize=True)

        opacity_byte = getattr(node, "opacity", 255)
        layers_out.append({
            "id": name,
            "index": len(layers_out),
            "file": filename,
            "bounds": {"x": sx, "y": sy, "width": sw, "height": sh},
            "opacity": round(opacity_byte / 255.0, 3),
            "blend_mode": blend_mode_name(node.blend_mode),
            "is_group": bool(node.is_group()),
            "hints": hints,
        })

    _log("Compositing flat PSD...", 0.85)
    composite = psd.composite()
    composite_filename = None
    if composite is not None:
        if composite.mode != "RGB":
            composite = composite.convert("RGB")
        if scale != 1.0:
            composite = composite.resize((out_canvas_w, out_canvas_h), Image.LANCZOS)
        composite_path = out_dir / "composite.jpg"
        composite.save(composite_path, "JPEG", quality=jpeg_quality, optimize=True)
        composite_filename = "composite.jpg"

    _log("Writing manifest...", 0.93)
    manifest = {
        "canvas": {"width": out_canvas_w, "height": out_canvas_h},
        "source": psd_path.name,
        "source_canvas": {"width": src_canvas_w, "height": src_canvas_h},
        "scale": round(scale, 6),
        "composite": composite_filename,
        "layers": layers_out,
    }
    manifest_path = out_dir / "layers.json"
    manifest_path.write_text(json.dumps(manifest, indent=2))

    zip_path = None
    if make_zip:
        _log("Writing zip...", 0.97)
        zip_path = out_dir.parent / f"{psd_path.stem}.figma.zip"
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(out_dir / "layers.json", "layers.json")
            for layer in layers_out:
                z.write(out_dir / layer["file"], layer["file"])
            if composite_filename:
                z.write(out_dir / composite_filename, composite_filename)

    _log(f"Done — {len(layers_out)} layer(s)", 1.0)

    return {
        "manifest_path": manifest_path,
        "zip_path": zip_path,
        "out_dir": out_dir,
        "layer_count": len(layers_out),
        "canvas": (out_canvas_w, out_canvas_h),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("psd_path", help="Input .psd file")
    parser.add_argument("--out", default="./out", help="Output directory (default: ./out)")
    parser.add_argument("--include-hidden", action="store_true", help="Export nodes that are hidden in the PSD")
    parser.add_argument("--max-width", type=int, default=2400, help="Downsample so canvas width <= this (default: 2400). Use 0 to keep full PSD resolution.")
    parser.add_argument("--clean", action="store_true", help="Delete existing PNGs/JPGs/JSON in the output dir before writing")
    parser.add_argument("--zip", dest="make_zip", action="store_true", help="After extraction, also write <psd-name>.figma.zip containing the manifest + all images (drop into the Figma plugin)")
    parser.add_argument("--jpeg-quality", type=int, default=88, help="Quality for JPEG encoding (default: 88)")
    args = parser.parse_args()

    try:
        result = extract(
            psd_path=args.psd_path,
            out_dir=args.out,
            max_width=args.max_width,
            clean=args.clean,
            make_zip=args.make_zip,
            jpeg_quality=args.jpeg_quality,
            include_hidden=args.include_hidden,
        )
    except FileNotFoundError as e:
        print(f"error: {e}", file=sys.stderr)
        sys.exit(1)

    print(f"\nWrote {result['manifest_path']} ({result['layer_count']} plane(s)).")
    if result["zip_path"]:
        size_kb = result["zip_path"].stat().st_size / 1024
        print(f"Wrote {result['zip_path']} ({size_kb:.0f}KB) — drop into the Figma plugin.")


if __name__ == "__main__":
    main()
