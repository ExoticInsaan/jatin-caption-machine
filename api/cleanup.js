// Runs daily (see vercel.json). Deletes uploads and results older than 3 days.
const { configured, listFiles, removeFiles } = require("../lib/supabase");

module.exports = async (req, res) => {
  if (!configured()) return res.status(200).json({ removed: 0, note: "storage not configured" });
  try {
    const cutoff = Date.now() - 3 * 24 * 60 * 60 * 1000;
    const files = [...(await listFiles("inputs")), ...(await listFiles("results"))];
    const old = files.filter(f => f.createdAt && new Date(f.createdAt).getTime() < cutoff).map(f => f.path);
    if (old.length) await removeFiles(old);
    res.status(200).json({ removed: old.length });
  } catch (e) {
    console.error("cleanup failed:", e.message);
    res.status(500).json({ error: "Cleanup failed" });
  }
};
