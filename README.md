# UXIF PSD Layer Extractor

Convert a layered Photoshop file into per-layer image files + a JSON manifest
you can feed to any runtime (web, game engine, Figma plugin, etc.) to
reconstruct the scene with independent control over each plane.

Built alongside a layered hero compositor, but the extractor itself is
domain-agnostic.

## What it does

Given a `.psd`, for each top-level layer or group:

- Writes a trimmed image file (PNG if it has real transparency, JPEG if opaque
  or marked `@opaque`).
- Records its canvas-space bounds, opacity, blend mode, and any `@key=value`
  hints from the layer name into `layers.json`.
- Optionally bundles everything into a `.figma.zip` ready to drop into the
  included Figma plugin.

Also emits `composite.jpg` — a flat render of the entire PSD, handy as a
fallback image or for previewing before the manifest loads.

## Two ways to use it

### I'm an artist / I just want to extract layers

Download the latest **`PSD Layer Extractor.exe`** from the [Releases page](https://github.com/UXIFDarkmatter/UXIF-psd-layer-extractor/releases) (Mac `.app` available if built), run it, drop a `.psd` onto the window. Output lands in `<psd-name>_layers/` next to your PSD and the folder opens automatically. A `.figma.zip` is produced in the same spot for use with the [Figma plugin](figma-plugin/README.md).

No Python or Photoshop install required.

### I'm a dev / I want the CLI or to contribute

Python 3.10+.

```bash
pip install -r requirements.txt
python gui.py                          # same GUI, from source
python extract_psd.py input.psd --out ./out   # CLI
```

## CLI usage

```bash
python extract_psd.py input.psd --out ./out
```

Common flags:

| Flag | Purpose |
|---|---|
| `--out DIR` | Output directory (default `./out`) |
| `--max-width N` | Downsample so canvas width ≤ N (default 2400; use 0 for full PSD resolution) |
| `--clean` | Wipe existing PNG/JPG/JSON in the output dir before writing |
| `--zip` | Also write `<psd-name>.figma.zip` for the Figma plugin |
| `--include-hidden` | Export layers that are hidden in the PSD |
| `--jpeg-quality N` | JPEG quality 1–100 (default 88) |

## PSD naming convention

The extractor treats each **top-level** node (layer or group) as one export
unit. Nest freely inside groups — group children are flattened into one
image. This means you organize your PSD however you want internally; your
top-level structure is the spec.

- **Name layers semantically** (`bg_forest`, `fg_dino`, `mid_smoke`). Layer
  panel order = manifest z-order; bottom of the panel is index 0 (back).
- **Skip a layer** by prefixing its name with `_` or `hidden_` (reference/
  scratch material stays in the PSD without being exported).
- **Pass metadata into the manifest** with `@key=value` suffixes:
  `fg_dino@parallax=0.6@anchor=bottom`. Flag-style (no `=value`) also works:
  `bg@opaque`. The extractor has no opinion on what the keys mean — they're
  pass-through metadata that consumers (your runtime, the Figma plugin, etc.)
  interpret.
- **Built-in meaning for one hint:** `@opaque` (or `@encoding=jpg`) forces
  JPEG encoding and flattens any remaining transparent pixels over white.
  Use this on backgrounds with painterly edges for huge file-size wins.

## Manifest shape

```jsonc
{
  "canvas":        { "width": 2400, "height": 1057 },
  "source":        "hero.psd",
  "source_canvas": { "width": 10900, "height": 4800 },
  "scale":         0.220183,
  "composite":     "composite.jpg",
  "layers": [
    {
      "id":         "bg_forest",
      "index":      0,
      "file":       "00_bg_forest.jpg",
      "bounds":     { "x": -61, "y": 0, "width": 2461, "height": 1119 },
      "opacity":    1.0,
      "blend_mode": "normal",
      "is_group":   false,
      "hints":      { "opaque": true }
    },
    ...
  ]
}
```

Coordinates are in canvas pixels. Layers extending beyond the canvas
(negative x, or right > canvas.width) are allowed — useful for bleed.

## Figma plugin

See `figma-plugin/README.md`. One-click import of the extractor output into
Figma as a Frame with one positioned, named, image-filled Rectangle per layer.
Use `extract_psd.py --zip` (or the GUI, which always produces a zip) to create
the file the plugin accepts.

## Building the desktop app from source

`build.spec` is a PyInstaller spec for producing a single-file
windowed executable from `gui.py`. Artists get prebuilt binaries from
GitHub Releases; devs can build locally:

```bash
pip install -r requirements.txt pyinstaller
pyinstaller build.spec --clean --noconfirm
# output: dist/PSD Layer Extractor.exe  (Windows)
#         dist/PSD Layer Extractor.app  (Mac)
```

The spec explicitly excludes heavy unrelated packages (torch, transformers,
opencv, etc.) in case your dev env has them installed — produces a ~33 MB
bundle instead of 260 MB+. Icons and code signing are not configured; Mac
binaries will be unsigned and Gatekeeper will warn on first launch.

## Known caveats (of `psd-tools`, not this script)

- Smart objects composite best-effort.
- Some adjustment layers (Hue/Saturation, Curves) may not match Photoshop's
  output pixel-for-pixel.
- Exotic blend modes can differ from Photoshop's rendering.
- Text layers are rasterized (baked to pixels).

When a PSD feature doesn't export cleanly, flatten the problem group in
Photoshop before export.

## License

MIT.
