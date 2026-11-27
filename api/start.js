const crypto = require("crypto");

const REPO = process.env.GH_REPO || "ExoticInsaan/jatin-caption-machine";
const MODELS = ["tiny", "base", "small", "medium", "large-v3"];

module.exports = async (req, res) => {
  if (req.method !== "POST") return res.status(405).json({ error: "POST only" });

  const { videoUrl, model = "small", language = "", code = "" } = req.body || {};

  if (process.env.ACCESS_CODE && code !== process.env.ACCESS_CODE) {
    return res.status(401).json({ error: "Wrong access code" });
  }
  if (!/^https?:\/\/\S+$/i.test(videoUrl || "")) {
    return res.status(400).json({ error: "Please enter a valid http(s) video link" });
  }
  if (!MODELS.includes(model)) return res.status(400).json({ error: "Unknown model" });
  if (!/^[a-z]{0,3}$/.test(language)) return res.status(400).json({ error: "Bad language code" });
  if (!process.env.GH_DISPATCH_TOKEN) return res.status(500).json({ error: "Server is missing GH_DISPATCH_TOKEN" });

  const jobId = crypto.randomBytes(8).toString("hex");

  const r = await fetch(`https://api.github.com/repos/${REPO}/actions/workflows/caption.yml/dispatches`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${process.env.GH_DISPATCH_TOKEN}`,
      Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      ref: "main",
      inputs: { video_url: videoUrl, model, language, job_id: jobId },
    }),
  });

  if (r.status !== 204) {
    return res.status(502).json({ error: "GitHub refused to start the job", status: r.status });
  }
  res.status(200).json({ jobId });
};
