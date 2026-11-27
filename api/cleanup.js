const { list, del } = require("@vercel/blob");

module.exports = async (req, res) => {
  const cutoff = Date.now() - 3 * 24 * 60 * 60 * 1000;
  let cursor, removed = 0;
  do {
    const page = await list({ cursor, limit: 500 });
    const old = page.blobs.filter(b => new Date(b.uploadedAt).getTime() < cutoff).map(b => b.url);
    if (old.length) { await del(old); removed += old.length; }
    cursor = page.hasMore ? page.cursor : undefined;
  } while (cursor);
  res.status(200).json({ removed });
};
