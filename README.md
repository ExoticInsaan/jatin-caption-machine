# Jatin Caption Machine

Paste a video link, get captions (.srt and .vtt). Speech-to-text runs on GitHub Actions using Whisper.

## How it works
1. The web page (hosted on Vercel) sends the video link to `/api/start`.
2. `/api/start` triggers the GitHub Actions workflow `caption.yml`.
3. The workflow downloads the video, runs Whisper, and saves captions to the `results` branch.
4. The web page picks up the captions and shows them.

The Python captioning code lives in `engine/`. The repo root only holds the website (index.html and api/) so Vercel treats it as a plain site.

## Run without the web page
Actions tab > Jatin Caption Machine > Run workflow. Download the `captions` artifact when done.

## Deploy on Vercel
1. Import this repo at https://vercel.com/new
2. Add environment variables:
   - `GH_DISPATCH_TOKEN`: a fine-grained GitHub token for THIS repo only, with **Actions: Read and write**
   - `ACCESS_CODE`: a password so strangers cannot use your Actions minutes
3. Deploy.

## Notes
- Captions are saved in a public repo, so treat results as public.
- Direct video links (.mp4) work best. YouTube links are often blocked on GitHub servers.
