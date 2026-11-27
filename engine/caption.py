#!/usr/bin/env python3
"""Jatin Caption Machine - generate captions (.srt / .vtt) from any video."""
import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

from faster_whisper import WhisperModel


def extract_audio(video: Path, wav: Path) -> None:
    """Pull 16 kHz mono audio out of the video using ffmpeg."""
    cmd = [
        "ffmpeg", "-y", "-i", str(video),
        "-vn", "-ac", "1", "-ar", "16000", "-f", "wav", str(wav),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        sys.exit(f"ffmpeg failed:\n{result.stderr[-800:]}")


def fmt_time(seconds: float, vtt: bool = False) -> str:
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    sep = "." if vtt else ","
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def write_srt(segments, path: Path) -> None:
    lines = []
    for i, seg in enumerate(segments, 1):
        lines += [str(i), f"{fmt_time(seg.start)} --> {fmt_time(seg.end)}", seg.text.strip(), ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def write_vtt(segments, path: Path) -> None:
    lines = ["WEBVTT", ""]
    for seg in segments:
        lines += [f"{fmt_time(seg.start, True)} --> {fmt_time(seg.end, True)}", seg.text.strip(), ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    p = argparse.ArgumentParser(description="Jatin Caption Machine")
    p.add_argument("video", type=Path, help="Path to the video file")
    p.add_argument("--model", default="small", help="tiny | base | small | medium | large-v3")
    p.add_argument("--language", default=None, help="e.g. en, hi. Leave empty to auto-detect")
    p.add_argument("--out", type=Path, default=Path("captions"), help="Output folder")
    args = p.parse_args()

    if not args.video.exists():
        sys.exit(f"Video not found: {args.video}")
    args.out.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "audio.wav"
        print("1/3 Extracting audio...")
        extract_audio(args.video, wav)

        print(f"2/3 Transcribing with Whisper ({args.model})...")
        model = WhisperModel(args.model, device="cpu", compute_type="int8")
        segments, info = model.transcribe(str(wav), language=args.language, vad_filter=True)
        segments = list(segments)
        print(f"    Detected language: {info.language} ({info.language_probability:.0%})")

    print("3/3 Writing caption files...")
    stem = args.video.stem
    write_srt(segments, args.out / f"{stem}.srt")
    write_vtt(segments, args.out / f"{stem}.vtt")
    print(f"Done! Saved to {args.out}/{stem}.srt and .vtt")


if __name__ == "__main__":
    main()
