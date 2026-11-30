# Jatin Caption Machine

Paste a video link, get captions (.srt and .vtt). Speech-to-text runs on GitHub Actions using Whisper.

## How it works
1. You pick a video on the web page. It uploads straight to Supabase Storage (bucket `caption-videos`).
2. The page asks `/api/start` to run the GitHub Actions workflow `caption.yml`.
3. The workflow downloads the video, runs Whisper (`engine/caption.py`), burns the captions in with ffmpeg (`engine/burn.py`), and sends the result back to Supabase Storage (`engine/upload_result.mjs`).
4. The page polls `/api/status` and shows the captioned video with a download button.
5. A daily cron (`/api/cleanup`) deletes files older than 3 days.

The Python and Node code for processing lives in `engine/`. The repo root only holds the website (`index.html` and `api/`).

## Run without the web page
Actions tab > Jatin Caption Machine > Run workflow. Download the `captions` artifact when done.

## Deploy on Vercel
1. Import this repo at https://vercel.com/new
2. Add environment variables:
   - `GH_DISPATCH_TOKEN`: a fine-grained GitHub token for THIS repo only, with **Actions: Read and write**
   - `ACCESS_CODE`: a password so strangers cannot use your Actions minutes
   - `RESULT_SECRET`: a long random string (lets the workflow send results back)
   - `SUPABASE_SERVICE_ROLE_KEY`: Supabase dashboard > Project Settings > API Keys (keep it secret, server only)
   - `SUPABASE_URL` (optional): defaults to this project's Supabase URL
3. Deploy.

## Notes
- Keep this repo PRIVATE: workflow inputs and logs contain links to uploaded videos.
- Direct video links (.mp4) work best. YouTube links are often blocked on GitHub servers.

## Editing flow (v4)
1. Gallery video uploads, the workflow runs in `transcribe` mode and returns `captions.json` (no burning yet).
2. The page opens an editor: live caption preview on the video, editable lines, add or delete lines.
3. Export uploads `edits.json` (lines + style) and runs the workflow in `export` mode, where `engine/render.py` burns them in with ffmpeg/libass.
Links (not gallery uploads) still use `auto` mode: transcribe and burn in one go.

## Style controls (v5)
Fonts live in `engine/fonts` (Poppins, Anton, Bebas Neue, Bangers, Pacifico, all SIL OFL). The page loads the same files for its preview that `engine/render.py` gives ffmpeg, and sizes are defined as real text height (% of the shorter video side) so preview and export match. Look settings (font, size, colours, outline, box) are remembered in the browser.

## Moving the caption (v6)
Drag the caption on the video (it snaps to the middle), or use Top / Middle / Bottom. `style.x` / `style.y` are the bottom-centre of the caption as % of the frame. Near a side the caption wraps narrower (`min(90, 2 * distance to nearest side)` %), in the page preview and in `engine/render.py` alike, so it can never run off the video.


## Word highlight (v7)
Whisper's word timestamps are now kept: `captions.json` cues carry `words:[{t,s,e}]` (whole words; pieces like "skin"+"care" are joined). In the editor, Word highlight (or the Karaoke quick style) colours the word being spoken. The page sends one `{t,s,e}` per space-separated word with each cue in `edits.json`; if you change the number of words in a line, the times are spread by word length. `engine/render.py` draws one ASS event per word (same text, only the highlighted word changes colour), so preview and export match. Links (auto mode) still burn plain captions.

## Emphasis words (v8)
In the editor, Emphasis words lists every word of the transcript as a chip. Tap a word (or type one) and it is drawn in `style.emColor` at `style.emScale` % size everywhere it appears (ignoring capitals and punctuation). The page works out the positions and sends them per cue as `em:[word numbers]`; `engine/render.py` only draws them (inline `\1c` + `\fscx/\fscy` tags), together with Word highlight if that is on (the spoken word then shows the highlight colour). The chosen words are kept while the page stays open, not saved in the browser.

## Templates and effects (v9)
The editor has a **Templates** strip (Neon Night, Hustle, Pop Art, Marker, Bubblegum, Cinema, Retro 3D, Fire, Boxed Pop, Rainbow, Ghost). A template sets font, size, colours and these effects, which are also in the style panel:
`upper` (uppercase), `pop` (line pops in), `tilt` (degrees), `glow` + `glowColor`, `shadow` + `shadowColor` (hard 3D drop shadow), `hlScale` (size of the spoken word), `spacing` (letter spacing), `wordColors` (words take turns in these colours). Picking any template or quick style first resets all effects.
Render notes (`engine/render.py`): the glow is a second, blurred layer under the text; with a box the box is drawn as one unbroken layer under the words (libass otherwise leaves seams at colour changes), and in that case the glow and the spoken/emphasis word *size* are ignored. New fonts in `engine/fonts`: Titan One (OFL), Permanent Marker and Luckiest Guy (Apache 2.0); their licences are in `engine/fonts/licenses`. To add a font: drop the .ttf in, then add it to `FONTS`/`FONT_WIN` in `render.py` and to `FONTS` and an `@font-face` (with ascent/descent overrides = winAscent/winDescent) in `index.html`.
