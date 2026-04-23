# UXIF PSD Layer Importer (Figma plugin)

Imports the output of `extract_psd.py` into Figma as a single Frame containing
one image-filled Rectangle per layer, positioned per the extractor's manifest.

## Install (development mode)

1. Clone or download this repo to your machine.
2. Open Figma → **Plugins** → **Development** → **Import plugin from manifest…**
3. Select `figma-plugin/manifest.json`.

The plugin now shows up under *Plugins → Development → UXIF PSD Layer Importer*.

## Use

1. Run `python extract_psd.py your.psd --zip`. The `--zip` flag writes
   `your.figma.zip` alongside the `out/` dir.
2. In Figma, open the plugin.
3. Drag the `.zip` into the drop zone (or click to pick one).
4. A new Frame matching the PSD canvas is created at your viewport center,
   with each layer as a named, positioned, image-filled Rectangle.

## What it imports

For each entry in `layers.json`:
- **Name:** the layer's `id` (from the PSD layer/group name, with `@hints`
  stripped).
- **Position/size:** `bounds.x/y/width/height`, in canvas pixel coordinates.
- **Fill:** the layer's PNG or JPG, as an `IMAGE` fill with `FILL` scale mode.
- **Opacity:** the PSD layer opacity.
- **Blend mode:** mapped PSD → Figma (`multiply`, `screen`, `overlay`, etc.).

## Known limits

- The plugin uses `figma.createImage()`, which requires the image bytes to be
  delivered via the plugin UI. The zip workflow keeps everything self-contained.
- Hints (`@parallax`, `@anchor`, `@opaque`, etc.) are NOT applied in Figma —
  they're inert metadata meant for downstream runtimes. Figma just gets the
  visual reconstruction.
- PSD blend modes that don't have a Figma equivalent fall back to `NORMAL`.
- Hidden PSD nodes aren't included unless you ran the extractor with
  `--include-hidden`.
