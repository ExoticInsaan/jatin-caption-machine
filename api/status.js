const { list } = require("@vercel/blob");

module.exports = async (req, res) => {
  res.setHeader("Cache-Control", "no-store");
  const jobId = String((req.query && req.query.jobId) || "");
  if (!/^[a-f0-9]{16}$/.test(jobId)) return res.status(400).json({ error: "Bad job id" });
  try {
    const { blobs } = await list({ prefix: `results/${jobId}/` });
    const f = {};
    for (const b of blobs) f[b.pathname.split("/").pop()] = b.url;

    if (f["error.txt"]) {
      const text = await (await fetch(f["error.txt"])).text();
      return res.status(200).json({ state: "error", message: text.slice(0, 300) });
    }
    if (f["captioned.mp4"]) {
      return res.status(200).json({ state: "done", video: f["captioned.mp4"], srt: f["captions.srt"] || null, vtt: f["captions.vtt"] || null });
    }
    res.status(200).json({ state: "working" });
  } catch (e) {
    res.status(500).json({ error: "Could not check status" });
  }
};
