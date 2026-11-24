import path from "node:path";
import { BLOB_ACCESS, USE_BLOB, blobUrl, openFile } from "@/lib/storage";

export const dynamic = "force-dynamic";

/**
 * /api/media/<file> → generated media; /api/media/uploads/<file> → reference images. Signed-in users only (middleware).
 * Local disk or private Blob: streamed through here, honouring Range requests (needed to scrub videos).
 * Public Blob: redirect to the public URL.
 */
export async function GET(req: Request, { params }: { params: Promise<{ p: string[] }> }) {
  const parts = (await params).p;
  const isUpload = parts[0] === "uploads";
  const name = path.basename(isUpload ? parts.slice(1).join("/") : parts.join("/"));
  const folder = isUpload ? "uploads" : "media";

  if (USE_BLOB && BLOB_ACCESS === "public") {
    const url = await blobUrl(folder, name);
    if (!url) return new Response("Not found", { status: 404 });
    return new Response(null, { status: 308, headers: { location: url, "cache-control": "public, max-age=31536000, immutable" } });
  }
  const range = req.headers.get("range");
  const f = await openFile(folder, name, range);
  if (!f) return new Response(range ? "Range not satisfiable" : "Not found", { status: range ? 416 : 404 });
  const headers: Record<string, string> = {
    "content-type": f.contentType,
    "accept-ranges": "bytes",
    // files never change under the same name (new generations get new names), so browsers can keep them
    "cache-control": "private, max-age=31536000, immutable",
  };
  if (f.contentRange) headers["content-range"] = f.contentRange;
  if (f.contentLength) headers["content-length"] = String(f.contentLength);
  return new Response(f.body as BodyInit, { status: f.status, headers });
}
