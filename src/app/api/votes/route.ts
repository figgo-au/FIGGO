import { get, run } from "@/lib/db";
import { bad, handle, me, ok } from "@/lib/server";
import { votesFor } from "@/lib/stats";

export const dynamic = "force-dynamic";

const clamp = (v: unknown) => (v === null || v === undefined || v === "" ? null : Math.max(1, Math.min(5, Math.round(Number(v)))));

/** 1–5 score columns. Images use text_accuracy/realism/color; videos use realism (product fidelity)/motion/adherence (+ text_accuracy when there's on-screen text). */
const SCORES = ["text_accuracy", "realism", "color", "motion", "adherence"] as const;

/** GET ?outputId= → everyone's votes on one output. */
export const GET = handle(async (req: Request) => {
  await me();
  const outputId = Number(new URL(req.url).searchParams.get("outputId"));
  if (!outputId) return bad("outputId required");
  return ok(await votesFor([outputId]));
});

/** PUT {outputId, <score>?, keep?, notes?} → the signed-in person's vote (partial updates merge). */
export const PUT = handle(async (req: Request) => {
  const user = await me();
  const b = await req.json();
  const outputId = Number(b.outputId);
  if (!outputId) return bad("outputId required");
  const cur = ((await get("SELECT * FROM votes WHERE output_id = ? AND user_id = ?", [outputId, user.uid])) ?? {}) as Record<string, unknown>;
  const pick = (k: string) => (k in b ? b[k] : cur[k]);
  const keep = pick("keep");
  await run(
    `INSERT INTO votes (output_id, user_id, ${SCORES.join(", ")}, keep, notes, updated_at) VALUES (?, ?, ${SCORES.map(() => "?").join(", ")}, ?, ?, datetime('now'))
     ON CONFLICT(output_id, user_id) DO UPDATE SET ${SCORES.map((s) => `${s} = excluded.${s}`).join(", ")},
       keep = excluded.keep, notes = excluded.notes, updated_at = excluded.updated_at`,
    [outputId, user.uid, ...SCORES.map((s) => clamp(pick(s))), keep === null || keep === undefined ? null : keep ? 1 : 0, String(pick("notes") ?? "")],
  );
  // a vote cleared back to nothing is removed, so it doesn't count as "voted"
  await run(
    `DELETE FROM votes WHERE output_id = ? AND user_id = ? AND ${SCORES.map((s) => `${s} IS NULL`).join(" AND ")} AND keep IS NULL AND COALESCE(notes,'') = ''`,
    [outputId, user.uid],
  );
  return ok(await votesFor([outputId]));
});
