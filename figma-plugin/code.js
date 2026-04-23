// Runs in the Figma plugin context. Receives { manifest, images } from ui.html
// (images is { filename: ArrayBuffer }) and reconstructs the scene as a Frame
// with a child Rectangle per layer, positioned by manifest bounds and filled
// with the corresponding image.

const BLEND_MAP = {
  normal: "NORMAL",
  darken: "DARKEN",
  multiply: "MULTIPLY",
  "color_burn": "COLOR_BURN",
  "linear_burn": "LINEAR_BURN",
  lighten: "LIGHTEN",
  screen: "SCREEN",
  "color_dodge": "COLOR_DODGE",
  "linear_dodge": "LINEAR_DODGE",
  overlay: "OVERLAY",
  "soft_light": "SOFT_LIGHT",
  "hard_light": "HARD_LIGHT",
  difference: "DIFFERENCE",
  exclusion: "EXCLUSION",
  hue: "HUE",
  saturation: "SATURATION",
  color: "COLOR",
  luminosity: "LUMINOSITY",
};

figma.showUI(__html__, { width: 400, height: 280 });

figma.ui.onmessage = async (msg) => {
  if (msg.type !== "import") return;
  try {
    const { manifest, images } = msg;
    const canvasW = manifest.canvas.width;
    const canvasH = manifest.canvas.height;

    const frame = figma.createFrame();
    frame.name = manifest.source || "PSD Import";
    frame.resize(canvasW, canvasH);
    frame.fills = []; // transparent background
    frame.clipsContent = false;

    // Place the frame at the current viewport center.
    const vp = figma.viewport.center;
    frame.x = Math.round(vp.x - canvasW / 2);
    frame.y = Math.round(vp.y - canvasH / 2);

    figma.currentPage.appendChild(frame);

    let imported = 0;
    for (const layer of manifest.layers) {
      const bytes = images[layer.file];
      if (!bytes) {
        console.warn(`No image bytes for ${layer.id} (${layer.file})`);
        continue;
      }
      const figImage = figma.createImage(new Uint8Array(bytes));

      const rect = figma.createRectangle();
      rect.name = layer.id;
      rect.x = layer.bounds.x;
      rect.y = layer.bounds.y;
      rect.resize(Math.max(1, layer.bounds.width), Math.max(1, layer.bounds.height));
      rect.fills = [
        {
          type: "IMAGE",
          scaleMode: "FILL",
          imageHash: figImage.hash,
        },
      ];
      if (typeof layer.opacity === "number") {
        rect.opacity = Math.max(0, Math.min(1, layer.opacity));
      }
      const bm = BLEND_MAP[(layer.blend_mode || "normal").toLowerCase()];
      if (bm && bm !== "NORMAL") rect.blendMode = bm;

      frame.appendChild(rect);
      imported += 1;
    }

    figma.currentPage.selection = [frame];
    figma.viewport.scrollAndZoomIntoView([frame]);
    figma.notify(`Imported ${imported} layer${imported === 1 ? "" : "s"} from ${manifest.source || "PSD"}`);
    figma.closePlugin();
  } catch (err) {
    console.error(err);
    figma.notify("Import failed: " + (err && err.message ? err.message : String(err)), { error: true });
    figma.closePlugin();
  }
};
