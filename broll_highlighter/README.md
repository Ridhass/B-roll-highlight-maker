# B-Roll Highlight Reel Maker

A small local Windows app that takes long b-roll footage (10–15 min) and
picks out the most "active" (motion-heavy) moments, exporting each one as
its own numbered clip file so you can drag them straight into your editing
timeline. It also stitches them into one combined preview reel.

How it decides what to keep: it scans the footage and scores every few
seconds for how much is visually changing frame-to-frame (motion/action),
then picks the highest-scoring moments, spread out across the whole video
so you don't get 5 clips from the same 20-second burst.

Everything runs 100% locally on your PC — no uploading, no cloud service.

## Option A: Get a ready-made .exe with nothing to install (recommended)

Windows apps have to be built *on* Windows — I can't produce the .exe file
directly for you, but this repo is set up to build it for you automatically
on a free Microsoft-hosted Windows machine via GitHub Actions. You just need
a free GitHub account (no Python, no ffmpeg, nothing installed on your PC).

1. Go to https://github.com/new and create a new **public** repository
   (any name, e.g. `broll-highlighter`).
2. On the new repo's page, use **"Add file" → "Upload files"** and drag in
   every file/folder from this project, including the hidden `.github`
   folder (make sure `.github/workflows/build-exe.yml` ends up in the repo —
   if drag-and-drop hides dot-folders, installing the free **GitHub Desktop**
   app and dragging the whole project folder in is the easiest no-command-line
   way). Commit the files.
3. Click the **"Actions"** tab at the top of the repo. A workflow run should
   start automatically (or click **"Run workflow"** if it doesn't).
4. Wait ~3–5 minutes for the green checkmark.
5. Open the finished run and, under **"Artifacts"**, download
   **BrollHighlighter-Windows** — a zip containing:
   - `BrollHighlighter.exe` — double-click to run, nothing to install
   - `ffmpeg.exe` — keep this in the **same folder** as the .exe
6. Unzip anywhere and double-click `BrollHighlighter.exe`. Done.

This gives you a real, self-contained Windows app — Python and ffmpeg are
baked in, so the machine that runs it needs neither installed.

## Option B: Run it locally with Python (needs a one-time install)

You need Python and ffmpeg installed on Windows.

1. Install Python 3.10+ from https://www.python.org/downloads/windows/
   — during install, check **"Add python.exe to PATH"**.
2. Install ffmpeg:
   - Easiest way: open PowerShell and run `winget install ffmpeg`
   - Or download a build from https://www.gyan.dev/ffmpeg/builds/ and add
     its `bin` folder to your PATH.
3. Open a terminal (PowerShell) in this project folder and run:
   ```
   pip install -r requirements.txt
   ```

## 2. Run it

```
python gui_app.py
```

A window opens:
1. **Add file(s)** — pick your b-roll video(s) (mp4/mov/avi/mkv).
2. **Output folder** — where the trimmed clips will be saved.
3. Adjust settings if you want:
   - **Target reel length** — total minutes you want across all clips (e.g. 5).
   - **Individual clip length** — how long each extracted clip is (e.g. 8s).
   - **Min. gap between clips** — minimum spacing so clips aren't picked
     from right next to each other.
   - **Precise cuts** — leave this ON. It re-encodes so cuts land exactly
     where selected (frame-accurate for editing). Turning it off is faster
     but cuts may snap to the nearest keyframe.
4. Click **Process B-Roll**. When it finishes, open the output folder —
   you'll see clips named like:
   `01_myfootage_00-00-14_00_score11.3.mp4`
   (in order, with the timestamp from the source and its motion score),
   plus a `_preview_reel.mp4` combining them all.
5. Drag the numbered clips (or the whole folder) into your timeline in
   Premiere / DaVinci / CapCut / whatever you edit in.

## 3. Turn it into a standalone .exe (optional)

If you want a double-clickable app instead of running via `python`:

```
pip install pyinstaller
pyinstaller --onefile --windowed --name BrollHighlighter gui_app.py
```

This produces `dist/BrollHighlighter.exe`. Note: the .exe still needs
**ffmpeg** available on the machine that runs it (either on PATH, or
copy `ffmpeg.exe` into the same folder as the .exe).

## Files

- `gui_app.py` — the desktop window (Tkinter, built into Python — no extra GUI framework needed).
- `broll_engine.py` — the actual motion analysis / clip selection / export logic. You can also import and call `process_broll(...)` directly from your own script if you'd rather skip the GUI.
- `requirements.txt` — Python package dependencies.

## Tuning tips

- Handheld/gimbal b-roll with subtle motion: lower the effective threshold
  by shortening **clip length** (shorter windows highlight bursts better).
- If clips feel too clustered in one part of the video, increase **min. gap**.
- If you want more variety even from lower-motion footage, just increase
  the number of clips by raising target length or shortening clip length.
