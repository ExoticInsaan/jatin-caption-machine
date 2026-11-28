// Tiny helper for Supabase Storage (plain fetch, no extra packages).
const BUCKET = "caption-videos";
const BASE = (process.env.SUPABASE_URL || "https://jwyvazdswiwbchbotgvc.supabase.co").replace(/\/$/, "");
const API = `${BASE}/storage/v1`;

function key() { return process.env.SUPABASE_SERVICE_ROLE_KEY || ""; }
function configured() { return key().length > 20; }

function authHeaders(extra = {}) {
  const k = key();
  const h = { apikey: k, ...extra };
  if (k.startsWith("eyJ")) h.Authorization = `Bearer ${k}`; // legacy JWT-style keys
  return h;
}

function publicUrl(path) {
  return `${API}/object/public/${BUCKET}/${path.split("/").map(encodeURIComponent).join("/")}`;
}

// Returns a one-time URL the browser (or GitHub) can PUT a file to.
async function signedUpload(path) {
  const r = await fetch(`${API}/object/upload/sign/${BUCKET}/${path}`, {
    method: "POST",
    headers: authHeaders({ "Content-Type": "application/json", "x-upsert": "true" }),
    body: "{}",
  });
  const data = await r.json().catch(() => ({}));
  if (!r.ok || !data.url) throw new Error(`Supabase refused (${r.status}): ${data.message || data.error || "unknown"}`);
  return { uploadUrl: `${API}${data.url}`, publicUrl: publicUrl(path) };
}

// Lists one folder level. Folders come back with id === null.
async function listFolder(prefix) {
  const out = [];
  for (let offset = 0; ; offset += 100) {
    const r = await fetch(`${API}/object/list/${BUCKET}`, {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ prefix, limit: 100, offset, sortBy: { column: "name", order: "asc" } }),
    });
    if (!r.ok) throw new Error(`Supabase list failed (${r.status})`);
    const page = await r.json();
    out.push(...page);
    if (page.length < 100) break;
  }
  return out;
}

// Lists every file under a prefix, with its created time.
async function listFiles(prefix) {
  const files = [];
  for (const e of await listFolder(prefix)) {
    const full = prefix ? `${prefix.replace(/\/$/, "")}/${e.name}` : e.name;
    if (e.id === null) files.push(...(await listFiles(full)));
    else files.push({ path: full, createdAt: e.created_at || e.updated_at });
  }
  return files;
}

async function removeFiles(paths) {
  for (let i = 0; i < paths.length; i += 100) {
    const r = await fetch(`${API}/object/${BUCKET}`, {
      method: "DELETE",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ prefixes: paths.slice(i, i + 100) }),
    });
    if (!r.ok) throw new Error(`Supabase delete failed (${r.status})`);
  }
}

module.exports = { BASE, API, BUCKET, configured, publicUrl, signedUpload, listFolder, listFiles, removeFiles };
