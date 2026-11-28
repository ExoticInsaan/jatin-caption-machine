// Hands out one-time upload links so big videos go straight from the phone to Supabase Storage.
const crypto = require("crypto");
const { configured, signedUpload } = require("../lib/supabase");

function resultKey(jobId) {
  return crypto.createHmac("sha256", process.env.RESULT_SECRET || "").update(jobId).digest("hex");
}
function safeEqual(a, b) {
  const A = Buffer.from(String(a)), B = Buffer.from(String(b));
  return A.length === B.length && crypto.timingSafeEqual(A, B);
}

module.exports = async (req, res) => {
  if (req.method !== "POST") return res.status(405).json({ error: "POST only" });
  if (!configured()) return res.status(500).json({ error: "Storage is not set up yet (missing SUPABASE_SERVICE_ROLE_KEY)" });

  const b = req.body || {};
  const jobId = String(b.jobId || "");
  if (!/^[a-f0-9]{16}$/.test(jobId)) return res.status(400).json({ error: "Bad job id" });

  try {
    if (b.kind === "input") {
      if (process.env.ACCESS_CODE && b.code !== process.env.ACCESS_CODE) return res.status(401).json({ error: "Wrong access code" });
      const name = String(b.filename || "");
      if (!/^[A-Za-z0-9._-]{1,100}$/.test(name)) return res.status(400).json({ error: "Bad file name" });
      if (!/^video\//.test(String(b.contentType || ""))) return res.status(400).json({ error: "Only video files are allowed" });
      return res.status(200).json(await signedUpload(`inputs/${jobId}/${name}`));
    }

    if (b.kind === "edits") {
      if (process.env.ACCESS_CODE && b.code !== process.env.ACCESS_CODE) return res.status(401).json({ error: "Wrong access code" });
      return res.status(200).json(await signedUpload(`inputs/${jobId}/edits.json`));
    }

    if (b.kind === "result") {
      if (!process.env.RESULT_SECRET) return res.status(500).json({ error: "Server not configured" });
      if (!safeEqual(b.key || "", resultKey(jobId))) return res.status(401).json({ error: "Not authorized" });
      if (!/^(captioned\.mp4|captions\.srt|captions\.vtt|captions\.json|error\.txt)$/.test(String(b.name || ""))) return res.status(400).json({ error: "Bad result name" });
      return res.status(200).json(await signedUpload(`results/${jobId}/${b.name}`));
    }

    return res.status(400).json({ error: "Unknown upload type" });
  } catch (e) {
    console.error("upload-url failed:", e.message);
    return res.status(502).json({ error: e.message });
  }
};
