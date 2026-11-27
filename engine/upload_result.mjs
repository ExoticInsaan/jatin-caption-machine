// Uploads finished files back to Vercel Blob through the website's /api/blob-upload route.
import fs from "node:fs";
import { upload } from "@vercel/blob/client";

const { JOB_ID, RESULT_KEY, SITE_URL } = process.env;
if (!JOB_ID || !RESULT_KEY || !SITE_URL) throw new Error("JOB_ID, RESULT_KEY and SITE_URL are required");

const TYPES = { mp4: "video/mp4", srt: "text/plain", vtt: "text/vtt", txt: "text/plain" };

for (const pair of process.argv.slice(2)) {
  const [local, remote] = pair.split(":");
  if (!fs.existsSync(local)) { console.log("skip (missing):", local); continue; }
  const size = fs.statSync(local).size;
  const contentType = TYPES[remote.split(".").pop()] || "application/octet-stream";
  const body = await fs.openAsBlob(local, { type: contentType });
  console.log(`uploading ${remote} (${(size / 1048576).toFixed(1)} MB)`);
  const res = await upload(`results/${JOB_ID}/${remote}`, body, {
    access: "public",
    contentType,
    multipart: size > 20 * 1048576,
    handleUploadUrl: `${SITE_URL}/api/blob-upload`,
    clientPayload: JSON.stringify({ kind: "result", jobId: JOB_ID, key: RESULT_KEY }),
  });
  console.log("done:", res.pathname);
}
