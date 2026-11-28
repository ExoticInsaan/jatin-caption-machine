const { configured, listFolder, publicUrl } = require("../lib/supabase");

module.exports = async (req, res) => {
  res.setHeader("Cache-Control", "no-store");
  const jobId = String((req.query && req.query.jobId) || "");
  if (!/^[a-f0-9]{16}$/.test(jobId)) return res.status(400).json({ error: "Bad job id" });
  if (!configured()) return res.status(500).json({ error: "Storage is not set up yet" });
  try {
    const dir = `results/${jobId}`;
    const names = new Set((await listFolder(dir)).filter(e => e.id !== null).map(e => e.name));
    const url = n => publicUrl(`${dir}/${n}`);

    if (names.has("error.txt")) {
      const text = await (await fetch(url("error.txt") + `?t=${Date.now()}`)).text();
      return res.status(200).json({ state: "error", message: text.slice(0, 300) });
    }
    if (names.has("captioned.mp4")) {
      return res.status(200).json({
        state: "done",
        video: url("captioned.mp4"),
        srt: names.has("captions.srt") ? url("captions.srt") : null,
        vtt: names.has("captions.vtt") ? url("captions.vtt") : null,
      });
    }
    if (names.has("captions.json")) {
      // Captions are ready but not burned in yet: hand them to the editor.
      const data = await (await fetch(url("captions.json") + `?t=${Date.now()}`)).json();
      return res.status(200).json({ state: "transcribed", cues: data.cues || [], language: data.language || "" });
    }
    res.status(200).json({ state: "working" });
  } catch (e) {
    console.error("status failed:", e.message);
    res.status(500).json({ error: "Could not check status" });
  }
};
