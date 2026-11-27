#!/usr/bin/env python3
"""Burn an .srt into a video (big bold reel-style captions)."""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def display_size(video: str):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height:stream_side_data=rotation",
         "-of", "json", video],
        capture_output=True, text=True, check=True).stdout
    s = json.loads(out)["streams"][0]
    w, h = int(s["width"]), int(s["height"])
    rot = 0
    for sd in s.get("side_data_list") or []:
        if "rotation" in sd:
            rot = int(float(sd["rotation"]))
    if abs(rot) % 180 == 90:  # phone videos are often stored sideways
        w, h = h, w
    return w, h


def main() -> None:
    if len(sys.argv) != 4:
        sys.exit("usage: burn.py input_video captions.srt output.mp4")
    video, srt, out = sys.argv[1], sys.argv[2], sys.argv[3]
    w, h = display_size(video)

    # libass scales SRT text against a 384x288 canvas, so convert pixel sizes.
    font_px = 0.068 * min(w, h)
    size = round(font_px * 288 / h, 2)
    outline = round(max(2.0, font_px * 0.09) * 288 / h, 2)
    # portrait (reels/shorts): sit higher so app buttons don't cover the text
    margin_v = 58 if h > w else 30
    style = (f"FontName=Noto Sans,Bold=1,Fontsize={size},PrimaryColour=&H00FFFFFF,"
             f"OutlineColour=&H00000000,BorderStyle=1,Outline={outline},Shadow=0,"
             f"Alignment=2,MarginV={margin_v},MarginL=24,MarginR=24")

    Path(out).parent.mkdir(parents=True, exist_ok=True)
    out_abs = str(Path(out).resolve())
    video_abs = str(Path(video).resolve())
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copy(srt, Path(tmp) / "subs.srt")
        cmd = ["ffmpeg", "-y", "-i", video_abs,
               "-vf", f"subtitles=filename=subs.srt:force_style='{style}'",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
               "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", out_abs]
        r = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit(f"ffmpeg burn failed:\n{r.stderr[-1200:]}")
    print(f"Captioned video saved: {out} ({w}x{h})")


if __name__ == "__main__":
    main()
