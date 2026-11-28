// Uploads finished files back to Vercel Blob through the website's /api/blob-upload route.
// Retries a few times and prints the exact reason when something goes wrong.
import fs from "node:fs";
import { upload } from "@vercel/blob/client";

const { JOB_ID, RESULT_KEY, SITE_URL } = process.env;
if (!JOB_ID || !RESULT_KEY || !SITE_URL) throw new Error("JOB_ID, RESULT_KEY and SITE_URL are required");

const TYPES = { mp4: "video/mp4", srt: "text/plain", vtt: "text/vtt", txt: "text/plain" };
const ATTEMPTS = 3;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function describe(e) {
  const parts = [e?.name, e?.message];
  if (e?.cause) parts.push("cause: " + (e.cause.message || e.cause));
  return parts.filter(Boolean).join(" | ");
}

// Quick check that the website's upload endpoint is reachable, so problems show up clearly.
try {
  const probe = await fetch(`${SITE_URL}/api/blob-upload`, { method: "GET" });
  console.log(`site check: ${SITE_URL}/api/blob-upload -> HTTP ${probe.status} (405 is expected)`);
  if (probe.status === 401 || probe.status === 403) {
    console.log("WARNING: the website is blocking requests (Vercel Deployment Protection?).");
  }
} catch (e) {
  console.log("site check failed:", describe(e));
}

let failed = false;
for (const pair of process.argv.slice(2)) {
  const [local, remote] = pair.split(":");
  if (!fs.existsSync(local)) { console.log("skip (missing):", local); continue; }
  const size = fs.statSync(local).size;
  const contentType = TYPES[remote.split(".").pop()] || "application/octet-stream";

  let ok = false;
  for (let attempt = 1; attempt <= ATTEMPTS && !ok; attempt++) {
    try {
      const body = await fs.openAsBlob(local, { type: contentType });
      console.log(`uploading ${remote} (${(size / 1048576).toFixed(1)} MB), attempt ${attempt}/${ATTEMPTS}`);
      const res = await upload(`results/${JOB_ID}/${remote}`, body, {
        access: "public",
        contentType,
        multipart: size > 20 * 1048576,
        handleUploadUrl: `${SITE_URL}/api/blob-upload`,
        clientPayload: JSON.stringify({ kind: "result", jobId: JOB_ID, key: RESULT_KEY }),
      });
      console.log("done:", res.pathname);
      ok = true;
    } catch (e) {
      console.log(`FAILED ${remote} (attempt ${attempt}): ${describe(e)}`);
      if (attempt < ATTEMPTS) await sleep(3000 * attempt);
    }
  }
  if (!ok) failed = true;
}

if (failed) process.exit(1);
