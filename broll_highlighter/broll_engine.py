"""
broll_engine.py
Core logic for turning long b-roll footage into a shorter reel made of the
most 'active' (motion-heavy) shots, exported as individual clip files ready
to drag into an editing timeline.

No external services are called. Everything runs locally using OpenCV
(for motion analysis) and ffmpeg (for cutting/exporting).
"""

import os
import sys
import subprocess
import shutil
import cv2
import numpy as np
from dataclasses import dataclass
from typing import List, Callable, Optional


def get_ffmpeg_path() -> str:
    """
    Looks for ffmpeg.exe sitting next to the app (so a packaged .exe with
    ffmpeg.exe copied alongside it works with zero installation). Falls back
    to whatever 'ffmpeg' resolves to on PATH.
    """
    if getattr(sys, "frozen", False):
        base = os.path.dirname(sys.executable)
    else:
        base = os.path.dirname(os.path.abspath(__file__))

    for name in ("ffmpeg.exe", "ffmpeg"):
        candidate = os.path.join(base, name)
        if os.path.isfile(candidate):
            return candidate

    found = shutil.which("ffmpeg")
    return found if found else "ffmpeg"


FFMPEG = get_ffmpeg_path()


# --------------------------------------------------------------------------
# Data structures
# --------------------------------------------------------------------------

@dataclass
class Window:
    source: str          # path to source b-roll file
    start: float          # start time in seconds
    end: float            # end time in seconds
    score: float          # motion score (higher = more action)

    @property
    def duration(self):
        return self.end - self.start


# --------------------------------------------------------------------------
# Step 1: motion analysis
# --------------------------------------------------------------------------

def analyze_motion(video_path: str, sample_fps: float = 4.0,
                    resize_width: int = 320,
                    progress_cb: Optional[Callable[[float], None]] = None):
    """
    Scans a video and returns a list of (time_seconds, motion_score) samples.
    Uses simple frame-differencing on downscaled grayscale frames — fast and
    good enough to tell "a lot is moving" from "mostly static".
    """
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video: {video_path}")

    src_fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    duration = frame_count / src_fps if src_fps else 0.0

    # how many source frames to skip between analyzed samples
    step = max(1, int(round(src_fps / sample_fps)))

    samples = []
    prev_gray = None
    idx = 0
    while True:
        ret = cap.grab()
        if not ret:
            break
        if idx % step == 0:
            ret2, frame = cap.retrieve()
            if not ret2:
                break
            h, w = frame.shape[:2]
            scale = resize_width / w
            small = cv2.resize(frame, (resize_width, max(1, int(h * scale))))
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            gray = cv2.GaussianBlur(gray, (5, 5), 0)

            if prev_gray is not None:
                diff = cv2.absdiff(gray, prev_gray)
                score = float(np.mean(diff))
            else:
                score = 0.0

            t = idx / src_fps
            samples.append((t, score))
            prev_gray = gray

            if progress_cb and duration > 0:
                progress_cb(min(1.0, t / duration))
        idx += 1

    cap.release()
    return samples, duration, src_fps


def smooth(values: List[float], window: int = 5) -> List[float]:
    if window <= 1 or len(values) == 0:
        return values
    kernel = np.ones(window) / window
    return list(np.convolve(values, kernel, mode="same"))


# --------------------------------------------------------------------------
# Step 2: turn motion samples into candidate windows, then pick the best,
# spread-out set that adds up to the target duration.
# --------------------------------------------------------------------------

def build_candidate_windows(samples, duration, clip_length=8.0, stride=2.0):
    """Slide a window of `clip_length` seconds across the footage and score
    each by its average motion."""
    if not samples:
        return []
    times = np.array([s[0] for s in samples])
    scores = np.array([s[1] for s in samples])

    windows = []
    t = 0.0
    while t + clip_length <= duration:
        mask = (times >= t) & (times < t + clip_length)
        if mask.any():
            avg = float(scores[mask].mean())
            windows.append((t, t + clip_length, avg))
        t += stride
    return windows


def select_best_windows(candidate_windows, source_path, target_total=300.0,
                         min_gap=10.0):
    """
    Greedily picks the highest-scoring windows, skipping any that overlap
    (within min_gap seconds) with an already-picked window, so the final
    reel pulls varied moments from across the footage rather than
    5 overlapping clips of the same 20-second burst.
    """
    ranked = sorted(candidate_windows, key=lambda w: w[2], reverse=True)
    picked: List[Window] = []
    total = 0.0

    def overlaps(a_start, a_end, b_start, b_end, gap):
        return not (a_end + gap <= b_start or b_end + gap <= a_start)

    for start, end, score in ranked:
        if total >= target_total:
            break
        if any(overlaps(start, end, w.start, w.end, min_gap) for w in picked):
            continue
        picked.append(Window(source=source_path, start=start, end=end, score=score))
        total += (end - start)

    # Return in chronological order (nicer for reviewing / dragging into a timeline)
    picked.sort(key=lambda w: w.start)
    return picked, total


# --------------------------------------------------------------------------
# Step 3: export selected windows as individual clip files via ffmpeg
# --------------------------------------------------------------------------

def _fmt_ts(t: float) -> str:
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t % 60
    return f"{h:02d}-{m:02d}-{s:05.2f}".replace(".", "_")


def export_windows(windows: List[Window], output_dir: str, precise=True,
                    progress_cb: Optional[Callable[[int, int], None]] = None):
    """
    Cuts each window out of its source file with ffmpeg and writes it as a
    standalone clip in output_dir, numbered in chronological order.
    precise=True re-encodes for frame-accurate cuts (recommended for editing).
    precise=False uses stream copy (much faster, but cuts snap to keyframes).
    """
    os.makedirs(output_dir, exist_ok=True)
    exported = []

    for i, w in enumerate(windows, start=1):
        base = os.path.splitext(os.path.basename(w.source))[0]
        fname = f"{i:02d}_{base}_{_fmt_ts(w.start)}_score{w.score:.1f}.mp4"
        out_path = os.path.join(output_dir, fname)

        cmd = [
            FFMPEG, "-y",
            "-ss", f"{w.start:.2f}",
            "-i", w.source,
            "-t", f"{w.duration:.2f}",
        ]
        if precise:
            cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                    "-c:a", "aac", "-b:a", "192k"]
        else:
            cmd += ["-c", "copy"]
        cmd += [out_path]

        subprocess.run(cmd, check=True, capture_output=True)
        exported.append(out_path)

        if progress_cb:
            progress_cb(i, len(windows))

    return exported


def make_concat_preview(clip_paths: List[str], output_path: str):
    """Optionally stitches the exported clips into one preview reel."""
    if not clip_paths:
        return None
    list_file = output_path + ".txt"
    with open(list_file, "w") as f:
        for p in clip_paths:
            f.write(f"file '{os.path.abspath(p)}'\n")

    cmd = [
        FFMPEG, "-y", "-f", "concat", "-safe", "0",
        "-i", list_file,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
        "-c:a", "aac", "-b:a", "192k",
        output_path,
    ]
    subprocess.run(cmd, check=True, capture_output=True)
    os.remove(list_file)
    return output_path


# --------------------------------------------------------------------------
# Orchestration: full pipeline for one or more source files
# --------------------------------------------------------------------------

def process_broll(
    sources: List[str],
    output_dir: str,
    target_total: float = 300.0,
    clip_length: float = 8.0,
    min_gap: float = 10.0,
    precise: bool = True,
    make_preview: bool = True,
    log_cb: Optional[Callable[[str], None]] = None,
):
    """
    sources: list of b-roll video file paths (one long file, or several).
    Returns dict with exported clip paths and stats.
    """
    def log(msg):
        if log_cb:
            log_cb(msg)

    all_candidates = []
    total_source_duration = 0.0

    for src in sources:
        log(f"Analyzing motion in {os.path.basename(src)} ...")
        samples, duration, fps = analyze_motion(src)
        total_source_duration += duration
        smoothed_scores = smooth([s[1] for s in samples], window=5)
        samples = list(zip([s[0] for s in samples], smoothed_scores))
        cands = build_candidate_windows(samples, duration, clip_length=clip_length)
        # tag each candidate with its source file
        all_candidates.extend([(src, s, e, sc) for (s, e, sc) in cands])
        log(f"  -> {os.path.basename(src)}: {duration:.1f}s, {len(cands)} candidate windows")

    # Rank across ALL sources together, but keep per-source gap logic correct
    ranked = sorted(all_candidates, key=lambda c: c[3], reverse=True)
    picked: List[Window] = []
    total = 0.0

    def overlaps(a_start, a_end, b_start, b_end, gap):
        return not (a_end + gap <= b_start or b_end + gap <= a_start)

    for src, start, end, score in ranked:
        if total >= target_total:
            break
        conflict = any(
            w.source == src and overlaps(start, end, w.start, w.end, min_gap)
            for w in picked
        )
        if conflict:
            continue
        picked.append(Window(source=src, start=start, end=end, score=score))
        total += (end - start)

    picked.sort(key=lambda w: (w.source, w.start))
    log(f"Selected {len(picked)} clips, total {total:.1f}s (target {target_total:.0f}s)")

    log("Exporting clips ...")
    exported = export_windows(
        picked, output_dir, precise=precise,
        progress_cb=lambda i, n: log(f"  exported {i}/{n}")
    )

    preview_path = None
    if make_preview and exported:
        preview_path = os.path.join(output_dir, "_preview_reel.mp4")
        log("Building concatenated preview reel ...")
        make_concat_preview(exported, preview_path)

    return {
        "clips": exported,
        "preview": preview_path,
        "total_duration": total,
        "num_clips": len(exported),
        "source_duration": total_source_duration,
    }
