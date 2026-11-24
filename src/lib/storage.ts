import fs from "node:fs";
import path from "node:path";
import { del, get as blobGet, put } from "@vercel/blob";
import { all, get, run, MEDIA_DIR, UPLOAD_DIR } from "./db";

/**
 * File storage for generated media and reference uploads.
 *  - Local:    data/media/<name>, data/uploads/<name>
 *  - Deployed: Vercel Blob (BLOB_READ_WRITE_TOKEN), keys "media/<name>" / "uploads/<name>",
 *              URL recorded in the `media` table.
 * Blob stores are private by default (BLOB_ACCESS=private): files are only readable with the store token, so
 * /api/media/... streams them to signed-in users. With BLOB_ACCESS=public it redirects to the public URL instead.
 */

export type Folder = "media" | "uploads";
/**
 * Blob is on when the project has a store: either a read-write token, or (newer Vercel store connections)
 * BLOB_STORE_ID with Vercel's automatic OIDC token — @vercel/blob picks up either by itself.
 */
export const USE_BLOB = !!(process.env.BLOB_READ_WRITE_TOKEN || process.env.BLOB_STORE_ID);
export const STORAGE_MODE = USE_BLOB ? (process.env.BLOB_READ_WRITE_TOKEN ? "blob (token)" : "blob (oidc)") : "local disk";
export const BLOB_ACCESS: "public" | "private" = process.env.BLOB_ACCESS === "public" ? "public" : "private";

const dirOf = (f: Folder) => (f === "media" ? MEDIA_DIR : UPLOAD_DIR);
const keyOf = (f: Folder, name: string) => `${f}/${path.basename(name)}`;

const TYPES: Record<string, string> = {
  png: "image/png",
  jpg: "image/jpeg",
  jpeg: "image/jpeg",
  webp: "image/webp",
  svg: "image/svg+xml",
  gif: "image/gif",
  mp4: "video/mp4",
  webm: "video/webm",
  mov: "video/quicktime",
};
export const contentTypeOf = (name: string) => TYPES[name.split(".").pop()!.toLowerCase()] ?? "application/octet-stream";

export async function putFile(folder: Folder, name: string, data: Buffer): Promise<void> {
  const contentType = contentTypeOf(name);
  if (!USE_BLOB) {
    fs.mkdirSync(dirOf(folder), { recursive: true });
    fs.writeFileSync(path.join(dirOf(folder), path.basename(name)), data);
    return;
  }
  const key = keyOf(folder, name);
  const blob = await put(key, data, { access: BLOB_ACCESS, addRandomSuffix: false, allowOverwrite: true, contentType });
  await run(
    "INSERT INTO media (key, url, content_type, size) VALUES (?, ?, ?, ?) ON CONFLICT(key) DO UPDATE SET url = excluded.url, content_type = excluded.content_type, size = excluded.size",
    [key, blob.url, contentType, data.length],
  );
}

/** A stored file as a web stream + type (for serving), or null. */
export type OpenedFile = {
  body: ReadableStream | Buffer;
  contentType: string;
  /** 206 when a byte range was served (video seeking needs this), else 200 */
  status: 200 | 206;
  contentRange?: string;
  contentLength?: number;
};

/**
 * A stored file, optionally just the byte range a browser asked for (`Range: bytes=start-end`).
 * Browsers scrub videos with range requests; serving whole files only makes seeking unreliable.
 */
export async function openFile(folder: Folder, name: string, range?: string | null): Promise<OpenedFile | null> {
  if (!USE_BLOB) {
    const p = path.join(dirOf(folder), path.basename(name));
    if (!fs.existsSync(p)) return null;
    const size = fs.statSync(p).size;
    const m = range?.match(/^bytes=(\d*)-(\d*)$/);
    if (m && (m[1] || m[2])) {
      // "bytes=100-" (to end), "bytes=100-199", or "bytes=-500" (last 500)
      const start = m[1] ? Number(m[1]) : Math.max(0, size - Number(m[2]));
      const end = m[1] && m[2] ? Math.min(Number(m[2]), size - 1) : size - 1;
      if (start >= size || start > end) return null;
      const fd = fs.openSync(p, "r");
      const buf = Buffer.alloc(end - start + 1);
      fs.readSync(fd, buf, 0, buf.length, start);
      fs.closeSync(fd);
      return { body: buf, contentType: contentTypeOf(name), status: 206, contentRange: `bytes ${start}-${end}/${size}`, contentLength: buf.length };
    }
    return { body: fs.readFileSync(p), contentType: contentTypeOf(name), status: 200, contentLength: size };
  }
  const url = await blobUrl(folder, name);
  if (!url) return null;
  const headers: Record<string, string> = range ? { range } : {};
  if (BLOB_ACCESS === "public") {
    const res = await fetch(url, { headers });
    if (!res.ok || !res.body) return null;
    return fromHeaders(res.body, res.status, res.headers, name);
  }
  const r = await blobGet(url, { access: "private", headers });
  if (!r || r.statusCode !== 200 || !r.stream) return null;
  // the library reports any 2xx as 200; the raw headers say whether it was a partial (206) answer
  return fromHeaders(r.stream, r.headers.get("content-range") ? 206 : 200, r.headers, name);
}

function fromHeaders(body: ReadableStream, status: number, h: { get(name: string): string | null }, name: string): OpenedFile {
  const len = Number(h.get("content-length"));
  return {
    body,
    contentType: h.get("content-type") ?? contentTypeOf(name),
    status: status === 206 || h.get("content-range") ? 206 : 200,
    contentRange: h.get("content-range") ?? undefined,
    contentLength: Number.isFinite(len) && len > 0 ? len : undefined,
  };
}

export async function readFile(folder: Folder, name: string): Promise<Buffer | null> {
  const f = await openFile(folder, name);
  if (!f) return null;
  if (Buffer.isBuffer(f.body)) return f.body;
  return Buffer.from(await new Response(f.body).arrayBuffer());
}

/** Blob URL of a stored file (Blob mode), or null. Only directly openable when BLOB_ACCESS=public. */
export async function blobUrl(folder: Folder, name: string): Promise<string | null> {
  return (await get<{ url: string }>("SELECT url FROM media WHERE key = ?", [keyOf(folder, name)]))?.url ?? null;
}

export async function deleteFiles(folder: Folder, names: (string | null | undefined)[]) {
  const list = names.filter((n): n is string => !!n);
  if (!list.length) return;
  if (!USE_BLOB) {
    for (const n of list) fs.rmSync(path.join(dirOf(folder), path.basename(n)), { force: true });
    return;
  }
  const keys = list.map((n) => keyOf(folder, n));
  const rows = await all<{ key: string; url: string }>(`SELECT key, url FROM media WHERE key IN (${keys.map(() => "?").join(",")})`, keys);
  if (rows.length) await del(rows.map((r) => r.url)).catch(() => {});
  await run(`DELETE FROM media WHERE key IN (${keys.map(() => "?").join(",")})`, keys);
}
