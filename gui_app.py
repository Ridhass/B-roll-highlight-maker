"""
gui_app.py
Simple desktop GUI (Windows/Mac/Linux, pure Python/Tkinter) for the
b-roll highlighter. Pick your b-roll file(s), choose a target length,
click Process, and get numbered clip files in an output folder that you
can drag straight into your timeline.

Run with:  python gui_app.py
(See README.md for how to turn this into a standalone .exe)
"""

import os
import sys
import threading
import traceback
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from broll_engine import process_broll


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("B-Roll Highlight Reel Maker")
        self.geometry("640x520")
        self.resizable(False, False)

        self.sources = []
        self.output_dir = tk.StringVar()

        self.target_minutes = tk.DoubleVar(value=5.0)
        self.clip_length = tk.DoubleVar(value=8.0)
        self.min_gap = tk.DoubleVar(value=10.0)
        self.precise = tk.BooleanVar(value=True)
        self.make_preview = tk.BooleanVar(value=True)

        self._build_ui()

    # ------------------------------------------------------------------
    def _build_ui(self):
        pad = {"padx": 10, "pady": 6}

        # --- source files ---
        frm_src = ttk.LabelFrame(self, text="1. B-roll footage")
        frm_src.pack(fill="x", **pad)

        self.lst_sources = tk.Listbox(frm_src, height=4)
        self.lst_sources.pack(fill="x", padx=8, pady=6)

        btn_row = ttk.Frame(frm_src)
        btn_row.pack(fill="x", padx=8, pady=(0, 8))
        ttk.Button(btn_row, text="Add file(s)...", command=self.add_files).pack(side="left")
        ttk.Button(btn_row, text="Remove selected", command=self.remove_selected).pack(side="left", padx=8)

        # --- output folder ---
        frm_out = ttk.LabelFrame(self, text="2. Output folder (clips go here)")
        frm_out.pack(fill="x", **pad)
        row = ttk.Frame(frm_out)
        row.pack(fill="x", padx=8, pady=8)
        ttk.Entry(row, textvariable=self.output_dir).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Browse...", command=self.choose_output).pack(side="left", padx=8)

        # --- settings ---
        frm_set = ttk.LabelFrame(self, text="3. Settings")
        frm_set.pack(fill="x", **pad)

        def add_slider(parent, label, var, frm, to, resolution=0.5):
            r = ttk.Frame(parent)
            r.pack(fill="x", padx=8, pady=4)
            ttk.Label(r, text=label, width=28).pack(side="left")
            s = ttk.Scale(r, from_=frm, to=to, variable=var, orient="horizontal")
            s.pack(side="left", fill="x", expand=True)
            val_lbl = ttk.Label(r, width=6)
            val_lbl.pack(side="left")

            def upd(*_):
                val_lbl.config(text=f"{var.get():.1f}")
            var.trace_add("write", upd)
            upd()

        add_slider(frm_set, "Target reel length (minutes)", self.target_minutes, 1, 15)
        add_slider(frm_set, "Individual clip length (sec)", self.clip_length, 2, 20)
        add_slider(frm_set, "Min. gap between clips (sec)", self.min_gap, 0, 60)

        ttk.Checkbutton(frm_set, text="Precise cuts (re-encode, recommended for editing)",
                         variable=self.precise).pack(anchor="w", padx=8, pady=2)
        ttk.Checkbutton(frm_set, text="Also build one combined preview video",
                         variable=self.make_preview).pack(anchor="w", padx=8, pady=2)

        # --- run ---
        self.btn_run = ttk.Button(self, text="Process B-Roll", command=self.run_clicked)
        self.btn_run.pack(pady=10)

        self.progress = ttk.Progressbar(self, mode="indeterminate")
        self.progress.pack(fill="x", padx=10)

        self.txt_log = tk.Text(self, height=10)
        self.txt_log.pack(fill="both", expand=True, padx=10, pady=10)

    # ------------------------------------------------------------------
    def log(self, msg):
        self.txt_log.insert("end", msg + "\n")
        self.txt_log.see("end")
        self.update_idletasks()

    def add_files(self):
        paths = filedialog.askopenfilenames(
            title="Select b-roll video file(s)",
            filetypes=[("Video files", "*.mp4 *.mov *.avi *.mkv *.m4v"), ("All files", "*.*")],
        )
        for p in paths:
            if p not in self.sources:
                self.sources.append(p)
                self.lst_sources.insert("end", p)

    def remove_selected(self):
        for i in reversed(self.lst_sources.curselection()):
            del self.sources[i]
            self.lst_sources.delete(i)

    def choose_output(self):
        d = filedialog.askdirectory(title="Choose output folder")
        if d:
            self.output_dir.set(d)

    def run_clicked(self):
        if not self.sources:
            messagebox.showwarning("No footage", "Add at least one b-roll video file first.")
            return
        if not self.output_dir.get():
            messagebox.showwarning("No output folder", "Choose an output folder first.")
            return

        self.btn_run.config(state="disabled")
        self.progress.start(10)
        self.txt_log.delete("1.0", "end")

        thread = threading.Thread(target=self._run_pipeline, daemon=True)
        thread.start()

    def _run_pipeline(self):
        try:
            result = process_broll(
                sources=list(self.sources),
                output_dir=self.output_dir.get(),
                target_total=self.target_minutes.get() * 60.0,
                clip_length=self.clip_length.get(),
                min_gap=self.min_gap.get(),
                precise=self.precise.get(),
                make_preview=self.make_preview.get(),
                log_cb=lambda m: self.after(0, self.log, m),
            )
            self.after(0, self._on_done, result)
        except Exception as e:
            err = "".join(traceback.format_exception(type(e), e, e.__traceback__))
            self.after(0, self._on_error, err)

    def _on_done(self, result):
        self.progress.stop()
        self.btn_run.config(state="normal")
        self.log(f"\nDone! {result['num_clips']} clips exported, "
                  f"total {result['total_duration']:.0f}s.")
        if result["preview"]:
            self.log(f"Preview reel: {result['preview']}")
        messagebox.showinfo("Done", f"Exported {result['num_clips']} clips to:\n{self.output_dir.get()}")

    def _on_error(self, err):
        self.progress.stop()
        self.btn_run.config(state="normal")
        self.log("ERROR:\n" + err)
        messagebox.showerror("Error", "Something went wrong. See the log for details.")


if __name__ == "__main__":
    app = App()
    app.mainloop()
