// Sends finished files back to Supabase Storage using one-time links from the website's /api/upload-url.
import fs from "node:fs";

const { JOB_ID, RESULT_KEY, SITE_URL } = process.env;
if (!JOB_ID || !RESULT_KEY || !SITE_URL) throw new Error("JOB_ID, RESULT_KEY and SITE_URL are required");

// json goes up as text/plain: the bucket only accepts the types it already allowed (mp4, plain text, vtt),
// and /api/status parses it with .json() regardless of the content type.
const TYPES = { mp4: "video/mp4", srt: "text/plain", vtt: "text/vtt", txt: "text/plain", json: "text/plain" };
const ATTEMPTS = 3;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const describe = (e) => [e?.name, e?.message, e?.cause && (e.cause.message || e.cause)].filter(Boolean).join(" | ");

try {
  const probe = await fetch(`${SITE_URL}/api/upload-url`);
  console.log(`site check: ${SITE_URL}/api/upload-url -> HTTP ${probe.status} (405 is expected)`);
} catch (e) {
  console.log("site check failed:", describe(e));
}

async function sendOne(local, remote) {
  const contentType = TYPES[remote.split(".").pop()] || "application/octet-stream";

  const r = await fetch(`${SITE_URL}/api/upload-url`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ kind: "result", jobId: JOB_ID, key: RESULT_KEY, name: remote }),
  });
  const info = await r.json().catch(() => ({}));
  if (!r.ok || !info.uploadUrl) throw new Error(`could not get upload link (HTTP ${r.status}): ${info.error || "no details"}`);

  const form = new FormData();
  form.append("cacheControl", "3600");
  form.append("", await fs.openAsBlob(local, { type: contentType }));
  const put = await fetch(info.uploadUrl, { method: "PUT", headers: { "x-upsert": "true" }, body: form });
  if (!put.ok) throw new Error(`storage rejected the file (HTTP ${put.status}): ${(await put.text()).slice(0, 300)}`);
}

let failed = false;
for (const pair of process.argv.slice(2)) {
  const [local, remote] = pair.split(":");
  if (!fs.existsSync(local)) { console.log("skip (missing):", local); continue; }
  const size = fs.statSync(local).size;

  let ok = false;
  for (let attempt = 1; attempt <= ATTEMPTS && !ok; attempt++) {
    try {
      console.log(`uploading ${remote} (${(size / 1048576).toFixed(1)} MB), attempt ${attempt}/${ATTEMPTS}`);
      await sendOne(local, remote);
      console.log("done:", remote);
      ok = true;
    } catch (e) {
      console.log(`FAILED ${remote} (attempt ${attempt}): ${describe(e)}`);
      if (attempt < ATTEMPTS) await sleep(3000 * attempt);
    }
  }
  if (!ok) failed = true;
}
if (failed) process.exit(1);
