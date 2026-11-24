import { run } from "@/lib/db";
import { bad, handle, me, ok, saveUpload } from "@/lib/server";

export const dynamic = "force-dynamic";
export const maxDuration = 60;

export const POST = handle(async (req: Request, { params }: { params: Promise<{ id: string }> }) => {
  await me();
  const { id } = await params;
  const form = await req.formData();
  const file = form.get("file");
  if (!(file instanceof File)) return bad("file missing");
  try {
    const name = await saveUpload(file, `prompt${id}`);
    await run(`UPDATE prompts SET input_image = ?, input_leonardo_id = NULL,
         input_mode = CASE WHEN kind = 'video' AND input_mode IN ('start_frame','reference') THEN input_mode WHEN kind = 'video' THEN 'start_frame' ELSE 'reference' END
       WHERE id = ?`, [name, Number(id)]);
    return ok({ input_image: name });
  } catch (e) {
    return bad((e as Error).message);
  }
});
