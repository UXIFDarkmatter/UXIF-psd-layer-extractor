"""
Simple Tkinter GUI wrapper around extract_psd.extract().

Artist workflow:
  1. Launch gui.py (or the PyInstaller-built exe)
  2. Drop a .psd onto the window (or click to browse)
  3. Progress bar fills, status updates; output lands next to the PSD in
     <psd-name>_layers/ and the folder is opened automatically
  4. A .figma.zip is also produced for the Figma plugin

Install for dev:
  pip install -r requirements.txt
  python gui.py

Drag-drop requires tkinterdnd2; click-to-pick works without it.
"""

import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    HAS_DND = True
except ImportError:
    HAS_DND = False

from extract_psd import extract


def open_in_file_manager(path):
    path = str(Path(path))
    try:
        if sys.platform == "win32":
            os.startfile(path)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except Exception:
        pass


class App:
    def __init__(self, root):
        self.root = root
        self.root.title("UXIF PSD Layer Extractor")
        self.root.geometry("560x400")
        self.root.minsize(520, 360)
        self.bg = "#f7f7f8"
        self.root.configure(bg=self.bg)

        self.queue = queue.Queue()
        self.last_out_dir = None
        self.running = False

        self._build_ui()

        if HAS_DND:
            self.drop_frame.drop_target_register(DND_FILES)
            self.drop_frame.dnd_bind("<<Drop>>", self._on_drop)
            for w in (self.drop_label, self.drop_sub):
                w.drop_target_register(DND_FILES)
                w.dnd_bind("<<Drop>>", self._on_drop)

    def _build_ui(self):
        header = tk.Label(
            self.root, text="PSD Layer Extractor",
            font=("Segoe UI", 18, "bold"), bg=self.bg, fg="#141414",
        )
        header.pack(pady=(22, 2))

        sub = "Drop a .psd below, or click to choose." if HAS_DND else "Click below to choose a .psd file."
        subhead = tk.Label(
            self.root, text=sub,
            font=("Segoe UI", 10), bg=self.bg, fg="#6a6a6a",
        )
        subhead.pack(pady=(0, 16))

        self.drop_frame = tk.Frame(
            self.root, bg="#ffffff",
            highlightbackground="#cfd3da", highlightthickness=2,
            cursor="hand2",
        )
        self.drop_frame.pack(fill="both", expand=True, padx=24)

        self.drop_label = tk.Label(
            self.drop_frame, text="Drop .psd here" if HAS_DND else "Click to choose .psd",
            font=("Segoe UI", 13), bg="#ffffff", fg="#9a9fab",
        )
        self.drop_label.pack(expand=True, pady=(34, 4))
        self.drop_sub = tk.Label(
            self.drop_frame,
            text="Output will appear in <psd-name>_layers/ next to your PSD.",
            font=("Segoe UI", 9), bg="#ffffff", fg="#9a9fab",
        )
        self.drop_sub.pack(expand=True, pady=(0, 34))

        for widget in (self.drop_frame, self.drop_label, self.drop_sub):
            widget.bind("<Button-1>", self._pick_file)

        self.status = tk.Label(
            self.root, text="Ready.",
            font=("Segoe UI", 9), bg=self.bg, fg="#555", anchor="w",
        )
        self.status.pack(fill="x", padx=26, pady=(14, 4))

        self.progress = ttk.Progressbar(self.root, mode="determinate", maximum=100)
        self.progress.pack(fill="x", padx=26, pady=(0, 14))

        btn_frame = tk.Frame(self.root, bg=self.bg)
        btn_frame.pack(fill="x", padx=26, pady=(0, 22))
        self.open_button = ttk.Button(
            btn_frame, text="Open output folder",
            command=self._open_output, state="disabled",
        )
        self.open_button.pack(side="right")

    def _pick_file(self, _event=None):
        if self.running:
            return
        path = filedialog.askopenfilename(
            filetypes=[("Photoshop Document", "*.psd"), ("All files", "*.*")],
        )
        if path:
            self._start_extract(path)

    def _on_drop(self, event):
        if self.running:
            return
        raw = event.data.strip()
        # tkinterdnd2 wraps paths containing spaces in braces; may be space-separated list
        if raw.startswith("{") and raw.endswith("}"):
            raw = raw[1:-1]
        path = raw.split("} {")[0].strip("{}")
        if not path.lower().endswith(".psd"):
            self._set_status("That's not a .psd file.", error=True)
            return
        self._start_extract(path)

    def _start_extract(self, psd_path):
        psd_path = Path(psd_path)
        out_dir = psd_path.parent / f"{psd_path.stem}_layers"

        self.running = True
        self.open_button.configure(state="disabled")
        self.progress["value"] = 0
        self._set_status("Starting…")

        def cb(msg, pct):
            self.queue.put(("progress", msg, pct))

        def work():
            try:
                result = extract(
                    psd_path=psd_path,
                    out_dir=out_dir,
                    clean=True,
                    make_zip=True,
                    progress=cb,
                )
                self.queue.put(("done", result, None))
            except Exception as err:
                self.queue.put(("error", str(err), None))

        threading.Thread(target=work, daemon=True).start()
        self.root.after(80, self._poll)

    def _poll(self):
        drained = False
        try:
            while True:
                kind, a, b = self.queue.get_nowait()
                drained = True
                if kind == "done":
                    result = a
                    self.running = False
                    self.last_out_dir = result["out_dir"]
                    self.progress["value"] = 100
                    n = result["layer_count"]
                    msg = f"Done. Extracted {n} layer{'s' if n != 1 else ''}."
                    if result.get("zip_path"):
                        msg += f"  Figma zip: {Path(result['zip_path']).name}"
                    self._set_status(msg)
                    self.open_button.configure(state="normal")
                    open_in_file_manager(self.last_out_dir)
                    return
                if kind == "error":
                    self.running = False
                    self._set_status(f"Error: {a}", error=True)
                    return
                # progress
                msg, pct = a, b
                self._set_status(msg)
                if isinstance(pct, (int, float)):
                    self.progress["value"] = float(pct) * 100.0
        except queue.Empty:
            pass
        if self.running:
            self.root.after(80, self._poll)

    def _set_status(self, msg, error=False):
        self.status.configure(text=msg, fg="#cc3333" if error else "#555")

    def _open_output(self):
        if self.last_out_dir:
            open_in_file_manager(self.last_out_dir)


def main():
    root = TkinterDnD.Tk() if HAS_DND else tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
