#!/usr/bin/env python3
"""Jatin Caption Machine - generate captions (.srt / .vtt) from any video."""
import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from faster_whisper import WhisperModel


def extract_audio(video: Path, wav: Path) -> None:
    """Pull 16 kHz mono audio out of the video using ffmpeg."""
    cmd = ["ffmpeg", "-y", "-i", str(video), "-vn", "-ac", "1", "-ar", "16000", "-f", "wav", str(wav)]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        sys.exit(f"ffmpeg failed:\n{result.stderr[-800:]}")


HINGLISH_PROMPT = ("Aaj hum baat karenge ek important cheez ke baare mein. "
                   "Yeh bahut kaam ki hai, toh video ko end tak zaroor dekhna.")
DEVANAGARI = re.compile(r"[\u0900-\u097F]")


def to_hinglish(text: str) -> str:
    """Safety net: turn any leftover Devanagari into Roman letters (Hinglish)."""
    if not DEVANAGARI.search(text):
        return text
    from indic_transliteration import sanscript
    out = sanscript.transliterate(text, sanscript.DEVANAGARI, sanscript.ITRANS)
    # drop the silent trailing 'a' (hama -> hum style), keep long vowels (A -> a)
    out = re.sub(r"(?<=[b-df-hj-np-tv-zBCDFGHJKLMNPQRSTVWXYZ])a\b", "", out)
    out = (out.replace("A", "a").replace("I", "i").replace("U", "u")
              .replace("~N", "n").replace("M", "n").replace("N", "n")
              .replace(".h", "").replace("aa", "a"))
    return out.lower()


def fmt_time(seconds: float, vtt: bool = False) -> str:
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    sep = "." if vtt else ","
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def build_cues(segments, max_words=6, max_chars=36, max_dur=3.2, max_gap=0.7):
    """Split long sentences into short, reel-style caption lines."""
    cues = []
    if max_words <= 0:
        for s in segments:
            t = s.text.strip()
            if t:
                cues.append([s.start, s.end, t])
    else:
        def flush(cur):
            text = "".join(x.word for x in cur).strip()
            if text:
                cues.append([cur[0].start, cur[-1].end, text])

        for seg in segments:
            words = list(getattr(seg, "words", None) or [])
            if not words:
                t = seg.text.strip()
                if t:
                    cues.append([seg.start, seg.end, t])
                continue
            cur = []
            for w in words:
                if cur:
                    too_long = len("".join(x.word for x in cur) + w.word) > max_chars
                    if (len(cur) >= max_words or too_long
                            or w.end - cur[0].start > max_dur
                            or w.start - cur[-1].end > max_gap):
                        flush(cur)
                        cur = []
                cur.append(w)
            if cur:
                flush(cur)

    for i, c in enumerate(cues):
        end = c[1] + 0.15
        if i + 1 < len(cues):
            end = min(end, cues[i + 1][0])
        c[1] = end if end > c[0] else c[0] + 0.3
    return [tuple(c) for c in cues]


def write_srt(cues, path: Path) -> None:
    lines = []
    for i, (a, b, text) in enumerate(cues, 1):
        lines += [str(i), f"{fmt_time(a)} --> {fmt_time(b)}", text, ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def write_vtt(cues, path: Path) -> None:
    lines = ["WEBVTT", ""]
    for a, b, text in cues:
        lines += [f"{fmt_time(a, True)} --> {fmt_time(b, True)}", text, ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def write_json(cues, language, path: Path) -> None:
    data = {"language": language,
            "cues": [{"start": round(a, 2), "end": round(b, 2), "text": t} for a, b, t in cues]}
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def main() -> None:
    p = argparse.ArgumentParser(description="Jatin Caption Machine")
    p.add_argument("video", type=Path, help="Path to the video file")
    p.add_argument("--model", default="small", help="tiny | base | small | medium | large-v3")
    p.add_argument("--language", default=None, help="e.g. en, hi. Leave empty to auto-detect")
    p.add_argument("--max-words", type=int, default=6, help="Max words per caption line (0 = whole sentences)")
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
        # Hindi: a Roman-script prompt makes Whisper write Hinglish instead of Devanagari.
        lang = args.language
        prompt = HINGLISH_PROMPT if lang == "hi" else None
        segments, info = model.transcribe(
            str(wav), language=lang, vad_filter=True, word_timestamps=args.max_words > 0,
            initial_prompt=prompt,
        )
        if lang is None and info.language == "hi":  # auto-detected Hindi: redo with the Hinglish prompt
            segments, info = model.transcribe(
                str(wav), language="hi", vad_filter=True, word_timestamps=args.max_words > 0,
                initial_prompt=HINGLISH_PROMPT,
            )
        segments = list(segments)
        print(f"    Detected language: {info.language} ({info.language_probability:.0%})")

    print("3/3 Writing caption files...")
    cues = build_cues(segments, args.max_words)
    cues = [(a, b, to_hinglish(t)) for a, b, t in cues]
    if not cues:
        sys.exit("No speech was found in this video.")
    stem = args.video.stem
    write_srt(cues, args.out / f"{stem}.srt")
    write_vtt(cues, args.out / f"{stem}.vtt")
    write_json(cues, info.language, args.out / f"{stem}.json")
    print(f"Done! {len(cues)} caption lines saved to {args.out}/{stem}.srt and .vtt")


if __name__ == "__main__":
    main()
