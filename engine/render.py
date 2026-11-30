#!/usr/bin/env python3
"""Burn edited captions (text + style from edits.json) into a video.

usage: render.py input_video edits.json output.mp4 [--srt out.srt] [--vtt out.vtt]

edits.json:
  {"cues":[{"start":1.2,"end":3.4,"text":"Hello"}],
   "style":{"font":"Poppins","size":6.8,"bold":true,"italic":false,
            "color":"#FFFFFF","outlineColor":"#000000","outline":9,
            "box":false,"boxColor":"#000000","boxOpacity":60,
            "x":50,"y":80,"hl":true,"hlColor":"#FFE600"}}
A cue may also carry "words":[{"t":"Hello","s":1.2,"e":1.6}, ...] (one entry per space-separated word). With style.hl on,
the word being spoken is drawn in hlColor.
A cue may also carry "em":[0,3] = positions of the space-separated words to emphasise (colour style.emColor, size
style.emScale % of normal). The page decides which words those are; this script only draws them.
Sizes are percentages: size = text height (em) as % of the shorter video side, outline = % of that size,
x / y = where the bottom-centre of the caption sits, as % of the video width / height (x is kept between 10 and 90).
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from burn import display_size

FONTS_DIR = Path(__file__).resolve().parent / "fonts"
# Fonts shipped in engine/fonts (the web page loads the very same files for its preview).
FONTS = ["Poppins", "Anton", "Bebas Neue", "Bangers", "Pacifico", "Titan One", "Permanent Marker", "Luckiest Guy"]
# libass sizes text by the font's full line height (OS/2 winAscent + winDescent), not by its em size.
# These factors (measured from the bundled files) let "size" mean the same thing for every font.
FONT_WIN = {"Poppins": 1.7620, "Anton": 1.7334, "Bebas Neue": 1.3000, "Bangers": 1.7570, "Pacifico": 1.9350,
            "Titan One": 1.1450, "Permanent Marker": 1.4268, "Luckiest Guy": 1.2256}

DEFAULTS = {
    "font": "Poppins", "size": 5.4, "bold": True, "italic": False,
    "color": "#FFFFFF", "outlineColor": "#000000", "outline": 9,
    "box": False, "boxColor": "#000000", "boxOpacity": 60,
    "x": 50, "y": None,
    "hl": False, "hlColor": "#FFE600",
    "emColor": "#FF4D4D", "emScale": 125,
    # effects (used by the templates): uppercase, pop-in, tilt in degrees, neon glow, hard 3D shadow,
    # size of the spoken word, letter spacing (% of text size), colours the words take turns in
    "upper": False, "pop": False, "tilt": 0, "glow": 0, "glowColor": "#00E5FF",
    "shadow": 0, "shadowColor": "#000000", "hlScale": 100, "spacing": 0, "wordColors": [],
}
MAX_CUES = 3000


def num(v, lo, hi, default):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return default
    return min(hi, max(lo, v))


def colour(v, default):
    return v if isinstance(v, str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", v) else default


def ass_colour(hex_rgb: str, alpha: int = 0) -> str:
    r, g, b = hex_rgb[1:3], hex_rgb[3:5], hex_rgb[5:7]
    return f"&H{alpha:02X}{b}{g}{r}".upper()


def clean_style(raw, w, h):
    raw = raw if isinstance(raw, dict) else {}
    st = dict(DEFAULTS)
    font = str(raw.get("font", st["font"]))
    st["font"] = font if font in FONTS else DEFAULTS["font"]
    st["size"] = num(raw.get("size"), 2, 14, DEFAULTS["size"])
    st["bold"] = bool(raw.get("bold", DEFAULTS["bold"]))
    st["italic"] = bool(raw.get("italic", DEFAULTS["italic"]))
    st["color"] = colour(raw.get("color"), DEFAULTS["color"])
    st["outlineColor"] = colour(raw.get("outlineColor"), DEFAULTS["outlineColor"])
    st["outline"] = num(raw.get("outline"), 0, 30, DEFAULTS["outline"])
    st["box"] = bool(raw.get("box", False))
    st["boxColor"] = colour(raw.get("boxColor"), DEFAULTS["boxColor"])
    st["boxOpacity"] = num(raw.get("boxOpacity"), 0, 100, DEFAULTS["boxOpacity"])
    st["hl"] = bool(raw.get("hl", False))
    st["hlColor"] = colour(raw.get("hlColor"), DEFAULTS["hlColor"])
    st["emColor"] = colour(raw.get("emColor"), DEFAULTS["emColor"])
    st["emScale"] = 100 if st["box"] else num(raw.get("emScale"), 100, 200, DEFAULTS["emScale"])
    st["upper"] = bool(raw.get("upper", False))
    st["pop"] = bool(raw.get("pop", False))
    st["tilt"] = num(raw.get("tilt"), -15, 15, 0)
    st["glow"] = 0 if st["box"] else num(raw.get("glow"), 0, 30, 0)   # a glow needs letters, not a box
    st["glowColor"] = colour(raw.get("glowColor"), DEFAULTS["glowColor"])
    st["shadow"] = num(raw.get("shadow"), 0, 20, 0)
    st["shadowColor"] = colour(raw.get("shadowColor"), DEFAULTS["shadowColor"])
    st["hlScale"] = 100 if st["box"] else num(raw.get("hlScale"), 100, 170, 100)
    st["spacing"] = num(raw.get("spacing"), -5, 30, 0)
    wc = raw.get("wordColors")
    st["wordColors"] = [c for c in wc[:6] if colour(c, None)] if isinstance(wc, list) else []
    st["x"] = num(raw.get("x"), 10, 90, 50)
    default_y = 80 if h > w else 90  # portrait sits higher so app buttons don't cover it
    st["y"] = num(raw.get("y"), 5, 100, default_y)
    return st


def clean_cues(raw):
    cues = []
    for c in (raw if isinstance(raw, list) else [])[:MAX_CUES]:
        if not isinstance(c, dict):
            continue
        text = str(c.get("text", "")).replace("\r", "").strip()[:300]
        start = num(c.get("start"), 0, 86400, None)
        end = num(c.get("end"), 0, 86400, None)
        if not text or start is None or end is None:
            continue
        if end <= start:
            end = start + 0.5
        words = None
        raw_w = c.get("words")
        if isinstance(raw_w, list) and 0 < len(raw_w) <= 60:
            words = []
            for w in raw_w:
                ws = num(w.get("s"), 0, 86400, None) if isinstance(w, dict) else None
                we = num(w.get("e"), 0, 86400, None) if isinstance(w, dict) else None
                if ws is None or we is None:
                    words = None
                    break
                words.append((ws, we))
        if words is not None and len(words) != len(re.findall(r"\S+", text)):
            words = None  # edited so the word count no longer matches: skip highlighting for this line
        em = set()
        n_tok = len(re.findall(r"\S+", text))
        raw_em = c.get("em")
        if isinstance(raw_em, list):
            em = {i for i in raw_em[:200] if isinstance(i, int) and not isinstance(i, bool) and 0 <= i < n_tok}
        cues.append((start, end, text, words, em))
    cues.sort(key=lambda c: c[0])
    return cues


def ass_time(t: float) -> str:
    cs = int(round(t * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def ass_text(text: str) -> str:
    text = text.replace("\\", "").replace("{", "(").replace("}", ")")
    return "\\N".join(line.strip() for line in text.split("\n"))


def ass_inline(hex_rgb: str) -> str:
    """Colour for an inline override tag: &HBBGGRR (no alpha)."""
    return f"&H{hex_rgb[5:7]}{hex_rgb[3:5]}{hex_rgb[1:3]}".upper()


def styled_text(text, active, em, st, force_col=None) -> str:
    """Caption text for ASS. Word number `active` gets the highlight colour/size (-1 = none), words in `em` the
    emphasis colour/size, and the other words take turns in style.wordColors. `force_col` paints every
    coloured word in one colour (used for the glow layer). Plain words get no tags at all."""
    hl, base, emc = ass_inline(st["hlColor"]), ass_inline(st["color"]), ass_inline(st["emColor"])
    wcols = [ass_inline(c) for c in st["wordColors"]]
    em_sc, hl_sc = round(st["emScale"]), round(st["hlScale"])
    after = force_col or base
    if st["upper"]:
        text = text.upper()
    out, pos = [], 0
    for k, m in enumerate(re.finditer(r"\S+", text)):
        sep = text[pos:m.start()]
        if k > 0:
            out.append("\\N" if "\n" in sep else " ")
        tok = ass_text(m.group())
        col, sc = (wcols[k % len(wcols)] if wcols else None), 100
        if k in em:
            col, sc = emc, em_sc
        if k == active:
            col, sc = hl, max(sc, hl_sc)
        if col or sc != 100:
            col = (force_col or col)
            on = (f"\\1c{col}&" if col else "") + (f"\\fscx{sc}\\fscy{sc}" if sc != 100 else "")
            off = (f"\\1c{after}&" if col else "") + ("\\fscx100\\fscy100" if sc != 100 else "")
            out.append(f"{{{on}}}{tok}{{{off}}}")
        else:
            out.append(tok)
        pos = m.end()
    return "".join(out)


def build_ass(cues, st, w, h) -> str:
    em_px = st["size"] / 100 * min(w, h)            # text size as the eye sees it
    font_px = em_px * FONT_WIN[st["font"]]          # what libass expects for the same look
    outline_px = em_px * st["outline"] / 100
    if st["box"]:
        border_style = 3
        outline_col = ass_colour(st["boxColor"], round((100 - st["boxOpacity"]) / 100 * 255))
        outline_px = em_px * 0.22  # padding around the text
    else:
        border_style = 1
        outline_col = ass_colour(st["outlineColor"])
    shadow_px = em_px * st["shadow"] / 100
    spacing_px = em_px * st["spacing"] / 100
    x, y = round(st["x"] / 100 * w), round(st["y"] / 100 * h)
    margin = round(0.05 * w)
    # A caption moved towards a side may only be as wide as the space on both sides of its centre,
    # so it can never run off the frame (the page preview uses the same rule).
    wrap_pct = min(90.0, 2 * min(st["x"], 100 - st["x"]))
    ev_margin = max(1, round((100 - wrap_pct) / 200 * w))
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 1
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{st['font']},{font_px:.2f},{ass_colour(st['color'])},&H000000FF,{outline_col},{ass_colour(st['shadowColor'])},{-1 if st['bold'] else 0},{-1 if st['italic'] else 0},0,0,100,100,{spacing_px:.2f},0,{border_style},{outline_px:.2f},{shadow_px:.2f},2,{margin},{margin},0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    place = f"\\an2\\pos({x},{y})\\org({x},{y})" + (f"\\frz{-st['tilt']:g}" if st["tilt"] else "")  # \\frz turns the other way round
    needs_style = bool(st["wordColors"])
    glow_tags = ""
    if st["glow"]:
        g = em_px * st["glow"] / 100
        gc = ass_inline(st["glowColor"])
        glow_tags = f"\\1c{gc}&\\3c{gc}&\\bord{outline_px + g * 0.45:.2f}\\blur{g * 0.7:.2f}\\shad0"

    def emit(start, end, markup, glow_markup, plain, pop):
        """One caption line on screen: its glow underneath if the style has one, or, with a box, the box as one
        unbroken piece (libass draws a separate box per colour change, which leaves seams) with the words on top."""
        pop_tag = "\\fscx80\\fscy80\\t(0,140,\\fscx100\\fscy100)" if pop else ""

        def ev(layer, tags, text):
            lines.append(f"Dialogue: {layer},{ass_time(start)},{ass_time(end)},Default,,{ev_margin},{ev_margin},0,,{{{place}{tags}{pop_tag}}}{text}")

        if glow_tags:
            ev(0, glow_tags, glow_markup)
        if st["box"] and "{" in markup:
            ev(1, "\\1a&HFF&", plain)
            ev(2, "\\bord0\\shad0", markup)
        else:
            ev(1, "", markup)

    glow_col = ass_inline(st["glowColor"])
    for a, b, t, words, em in cues:
        pop = st["pop"]
        plain = ass_text(t.upper() if st["upper"] else t)
        styled = bool(em) or needs_style
        if st["hl"] and words:
            # one event per spoken word: the same text each time, only the highlighted word moves
            n = len(words)
            for k, (ws, _we) in enumerate(words):
                k_start = a if k == 0 else min(max(a, ws), b)
                k_end = b if k == n - 1 else min(max(k_start, words[k + 1][0]), b)
                if k_end - k_start < 0.01:
                    continue
                emit(k_start, k_end, styled_text(t, k, em, st),
                     styled_text(t, k, em, st, force_col=glow_col) if glow_tags else "", plain, pop)
                pop = False
        else:
            emit(a, b, styled_text(t, -1, em, st) if styled else plain,
                 (styled_text(t, -1, em, st, force_col=glow_col) if styled else plain) if glow_tags else "", plain, pop)
    return head + "\n".join(lines) + "\n"


def srt_time(t: float, vtt=False) -> str:
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{'.' if vtt else ','}{ms:03d}"


def write_srt_vtt(cues, srt_path, vtt_path):
    if srt_path:
        out = []
        for i, (a, b, t, *_r) in enumerate(cues, 1):
            out += [str(i), f"{srt_time(a)} --> {srt_time(b)}", t, ""]
        Path(srt_path).parent.mkdir(parents=True, exist_ok=True)
        Path(srt_path).write_text("\n".join(out), encoding="utf-8")
    if vtt_path:
        out = ["WEBVTT", ""]
        for a, b, t, *_r in cues:
            out += [f"{srt_time(a, True)} --> {srt_time(b, True)}", t, ""]
        Path(vtt_path).parent.mkdir(parents=True, exist_ok=True)
        Path(vtt_path).write_text("\n".join(out), encoding="utf-8")


def main() -> None:
    args = sys.argv[1:]
    srt = vtt = None
    for flag in ("--srt", "--vtt"):
        if flag in args:
            i = args.index(flag)
            val = args[i + 1]
            del args[i:i + 2]
            if flag == "--srt":
                srt = val
            else:
                vtt = val
    if len(args) != 3:
        sys.exit("usage: render.py input_video edits.json output.mp4 [--srt f] [--vtt f]")
    video, edits_path, out = args

    edits = json.loads(Path(edits_path).read_text(encoding="utf-8"))
    w, h = display_size(video)
    cues = clean_cues(edits.get("cues"))
    if not cues:
        sys.exit("There are no caption lines to add.")
    st = clean_style(edits.get("style"), w, h)
    write_srt_vtt(cues, srt, vtt)

    Path(out).parent.mkdir(parents=True, exist_ok=True)
    out_abs, video_abs = str(Path(out).resolve()), str(Path(video).resolve())
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp, "subs.ass").write_text(build_ass(cues, st, w, h), encoding="utf-8")
        shutil.copytree(FONTS_DIR, Path(tmp, "fonts"), ignore=shutil.ignore_patterns("licenses"))
        cmd = ["ffmpeg", "-y", "-i", video_abs, "-vf", "ass=subs.ass:fontsdir=fonts",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
               "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", out_abs]
        r = subprocess.run(cmd, cwd=tmp, capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit(f"ffmpeg render failed:\n{r.stderr[-1200:]}")
    print(f"Captioned video saved: {out} ({w}x{h}, {len(cues)} lines, font {st['font']})")


if __name__ == "__main__":
    main()
