const crypto = require("crypto");
const { handleUpload } = require("@vercel/blob/client");

const MB = 1024 * 1024;

function resultKey(jobId) {
  return crypto.createHmac("sha256", process.env.RESULT_SECRET || "").update(jobId).digest("hex");
}
function safeEqual(a, b) {
  const A = Buffer.from(String(a)), B = Buffer.from(String(b));
  return A.length === B.length && crypto.timingSafeEqual(A, B);
}

module.exports = async (req, res) => {
  if (req.method !== "POST") return res.status(405).json({ error: "POST only" });
  try {
    const json = await handleUpload({
      body: req.body,
      request: req,
      onBeforeGenerateToken: async (pathname, clientPayload) => {
        let p = {};
        try { p = JSON.parse(clientPayload || "{}"); } catch (e) {}

        if (p.kind === "input") {
          if (process.env.ACCESS_CODE && p.code !== process.env.ACCESS_CODE) throw new Error("Wrong access code");
          if (!/^inputs\/[a-f0-9]{16}\/[A-Za-z0-9._-]{1,100}$/.test(pathname)) throw new Error("Bad upload path");
          return { allowedContentTypes: ["video/*"], maximumSizeInBytes: 500 * MB, addRandomSuffix: false, allowOverwrite: true };
        }

        if (p.kind === "result") {
          if (!process.env.RESULT_SECRET) throw new Error("Server not configured");
          if (!/^[a-f0-9]{16}$/.test(p.jobId || "") || !safeEqual(p.key || "", resultKey(p.jobId))) throw new Error("Not authorized");
          const ok = new RegExp(`^results/${p.jobId}/(captioned\\.mp4|captions\\.srt|captions\\.vtt|error\\.txt)$`);
          if (!ok.test(pathname)) throw new Error("Bad result path");
          return { allowedContentTypes: ["video/mp4", "text/plain", "text/vtt"], maximumSizeInBytes: 1024 * MB, addRandomSuffix: false, allowOverwrite: true };
        }

        throw new Error("Unknown upload type");
      },
    });
    res.status(200).json(json);
  } catch (e) {
    res.status(400).json({ error: e.message });
  }
};
