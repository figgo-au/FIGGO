/**
 * Model registry — the single place that knows how each Leonardo model wants its request shaped.
 *
 * All models go through POST /api/rest/v2/generations with { model, public, parameters }.
 * Dimensions, quantity and reference-image keys differ per model, so each entry declares them.
 * Anything here can be overridden per model from the Models page (JSON merged into `parameters`).
 *
 * Sources: docs.leonardo.ai per-model guides (read 2026-11-14). Entries marked `verified: false`
 * had no readable guide — their params are best guesses; check the first generation's error if any.
 */

export type AspectRatio = "1:1" | "4:5" | "9:16" | "16:9" | "2:3" | "3:2" | "3:4" | "4:3";
export const ASPECT_RATIOS: AspectRatio[] = ["1:1", "4:5", "9:16", "16:9", "2:3", "3:2", "3:4", "4:3"];

export type Dims = { width: number; height: number };

export type ModelDef = {
  key: string; // Leonardo v2 `model` string
  label: string;
  vendor: string;
  kind: "image" | "video";
  blurb: string;
  dims: (ar: AspectRatio) => Dims;
  /** extra params merged into `parameters` by default */
  defaults?: Record<string, unknown>;
  /** name of the field that sets the number of outputs (null = model only supports 1) */
  quantityKey?: string | null;
  maxQuantity?: number;
  /** guidance key used to pass a reference/product image, or null if the model has no image input */
  refGuidance?: string | null;
  refStrength?: string | null;
  defaultEnabled?: boolean;
  verified?: boolean;
  /** video models only */
  video?: VideoSpec;
};

export type Resolution = "480p" | "720p" | "1080p";
export const RESOLUTIONS: Resolution[] = ["480p", "720p", "1080p"];
/** How a video prompt uses its product image: as the first frame, as a free reference, or not at all. */
export type VideoInput = "start_frame" | "reference" | "text";

export type VideoSpec = {
  /** allowed clip lengths in seconds: an explicit list, or {min, max} for any whole number between */
  durations: number[] | { min: number; max: number };
  resolutions: Resolution[];
  dims: (ar: AspectRatio, res: Resolution) => Dims;
  /** extra parameters that select the resolution, e.g. {mode: "RESOLUTION_1080"} */
  resParams?: (res: Resolution) => Record<string, unknown>;
  /** guidance key for each supported image input; a missing key = that input isn't supported */
  inputs: { start_frame?: string; reference?: string };
  referenceStrength?: string | null;
  /** parameter that switches generated audio on/off (null = no audio control) */
  audioKey?: string | null;
  /** longest prompt the model accepts, in characters (Leonardo rejects longer ones with a bare BadRequestException) */
  maxPrompt?: number;
  /** the request must carry quantity: 1 */
  quantityOne?: boolean;
};

function ratio(ar: AspectRatio) {
  const [a, b] = ar.split(":").map(Number);
  return a / b;
}

/** Compute dims for ~targetPx pixels, snapped to `multiple`, clamped to [min,max] per edge. */
function free(opts: { targetPx: number; multiple: number; min: number; max: number }) {
  return (ar: AspectRatio): Dims => {
    const r = ratio(ar);
    let w = Math.sqrt(opts.targetPx * r);
    let h = w / r;
    const scale = Math.min(1, opts.max / Math.max(w, h));
    w *= scale;
    h *= scale;
    const snap = (v: number) =>
      Math.min(opts.max, Math.max(opts.min, Math.round(v / opts.multiple) * opts.multiple));
    return { width: snap(w), height: snap(h) };
  };
}

/** Pick from an explicit table, falling back to the closest ratio in the table. */
function table(t: Partial<Record<AspectRatio, Dims>>) {
  return (ar: AspectRatio): Dims => {
    if (t[ar]) return t[ar]!;
    const want = ratio(ar);
    let best: Dims = Object.values(t)[0]!;
    let bestDiff = Infinity;
    for (const d of Object.values(t)) {
      const diff = Math.abs(Math.log(d!.width / d!.height) - Math.log(want));
      if (diff < bestDiff) {
        bestDiff = diff;
        best = d!;
      }
    }
    return best;
  };
}

/**
 * Pick a (width, height) pair from an allowed edge list whose ratio matches the target as exactly as possible,
 * then closest to targetPx. Snapping each edge independently produced off-ratio pairs (896×1152 for 4:5) that
 * Ideogram rejects with a bare "An error occurred".
 */
function snapList(allowed: number[], targetPx: number) {
  return (ar: AspectRatio): Dims => {
    const want = Math.log(ratio(ar));
    let best: Dims = { width: allowed[0], height: allowed[0] };
    let bestScore = Infinity;
    for (const w of allowed) {
      for (const h of allowed) {
        const score = Math.abs(Math.log(w / h) - want) * 20 + Math.abs(Math.log((w * h) / targetPx));
        if (score < bestScore) {
          bestScore = score;
          best = { width: w, height: h };
        }
      }
    }
    return best;
  };
}

// Gemini / Nano Banana 1K preset sizes (mismatched pairs silently fall back to 1:1 per docs)
const GEMINI_1K: Partial<Record<AspectRatio, Dims>> = {
  "1:1": { width: 1024, height: 1024 },
  "2:3": { width: 848, height: 1264 },
  "3:2": { width: 1264, height: 848 },
  "3:4": { width: 896, height: 1200 },
  "4:3": { width: 1200, height: 896 },
  "4:5": { width: 928, height: 1152 },
  "9:16": { width: 768, height: 1376 },
  "16:9": { width: 1376, height: 768 },
};

const IDEOGRAM_45_EDGES = [
  720, 800, 832, 864, 896, 1024, 1120, 1152, 1248, 1280, 1296, 1440, 1600, 1664, 1728, 1792, 2048, 2240,
  2304, 2496, 2560, 2880, 2944, 3072, 3168, 3328,
];
const RECRAFT_41_EDGES = [
  768, 832, 896, 1024, 1152, 1216, 1280, 1344, 1536, 1664, 1792, 2048, 2304, 2432, 2560, 2688, 3072,
];

const MP1 = 1024 * 1024;

// Video sizes per resolution. Ratios a model doesn't offer fall back to its closest one (4:5 → 1:1 or 9:16).
type DimTable = Partial<Record<Resolution, Partial<Record<AspectRatio, Dims>>>>;
const KLING_DIMS: DimTable = {
  "720p": { "16:9": { width: 1280, height: 720 }, "9:16": { width: 720, height: 1280 }, "1:1": { width: 960, height: 960 } },
  "1080p": { "16:9": { width: 1920, height: 1080 }, "9:16": { width: 1080, height: 1920 }, "1:1": { width: 1440, height: 1440 } },
};
const STD_DIMS: DimTable = {
  "480p": { "16:9": { width: 854, height: 480 }, "9:16": { width: 480, height: 854 }, "1:1": { width: 640, height: 640 } },
  "720p": { "16:9": { width: 1280, height: 720 }, "9:16": { width: 720, height: 1280 }, "1:1": { width: 960, height: 960 } },
  "1080p": { "16:9": { width: 1920, height: 1080 }, "9:16": { width: 1080, height: 1920 }, "1:1": { width: 1440, height: 1440 } },
};
const VEO_DIMS: DimTable = {
  "720p": { "16:9": { width: 1280, height: 720 }, "9:16": { width: 720, height: 1280 } },
  "1080p": { "16:9": { width: 1920, height: 1080 }, "9:16": { width: 1080, height: 1920 } },
};
// Hailuo 03 only accepts its own sizes (docs.leonardo.ai/docs/minimax-hailuo-03). Our 720p = its 768p, 1080p = its 2K.
const HAILUO_DIMS: DimTable = {
  "480p": { "16:9": { width: 856, height: 480 }, "9:16": { width: 480, height: 856 }, "1:1": { width: 480, height: 480 }, "4:3": { width: 640, height: 480 }, "3:4": { width: 480, height: 640 } },
  "720p": { "16:9": { width: 1376, height: 768 }, "9:16": { width: 768, height: 1376 }, "1:1": { width: 768, height: 768 }, "4:3": { width: 1024, height: 768 }, "3:4": { width: 768, height: 1024 } },
  "1080p": { "16:9": { width: 2560, height: 1440 }, "9:16": { width: 1440, height: 2560 }, "1:1": { width: 1440, height: 1440 }, "4:3": { width: 1920, height: 1440 }, "3:4": { width: 1440, height: 1920 } },
};
const MOTION_DIMS: DimTable = {
  "480p": { "16:9": { width: 832, height: 480 }, "9:16": { width: 480, height: 832 }, "4:5": { width: 512, height: 768 } },
  "720p": { "16:9": { width: 1280, height: 720 }, "9:16": { width: 720, height: 1280 }, "4:5": { width: 576, height: 720 } },
};

function videoTable(t: DimTable) {
  return (ar: AspectRatio, res: Resolution): Dims => {
    const forRes = t[res] ?? t[(Object.keys(t) as Resolution[]).at(-1)!]!;
    // ties (e.g. 1:1 between 9:16 and 16:9) go to vertical: short-form social is mostly 9:16
    const order = (Object.keys(forRes) as AspectRatio[]).sort((a, b) => (a === "9:16" ? -1 : b === "9:16" ? 1 : 0));
    const map = Object.fromEntries(order.map((k) => [k, forRes[k]!])) as Partial<Record<AspectRatio, Dims>>;
    return table(map)(ar);
  };
}

export const MODELS: ModelDef[] = [
  // ───────────── Leonardo native ─────────────
  {
    key: "lucid-origin",
    label: "Lucid Origin",
    vendor: "Leonardo",
    kind: "image",
    blurb: "Leonardo's flagship; strong prompt adherence and in-image text.",
    dims: free({ targetPx: 1.4 * MP1, multiple: 8, min: 16, max: 3840 }),
    defaults: { mode: "FAST", prompt_enhance: "OFF" },
    quantityKey: "quantity",
    maxQuantity: 8,
    refGuidance: "content",
    refStrength: "MID",
    defaultEnabled: true,
    verified: true,
  },
  {
    key: "lucid-realism",
    label: "Lucid Realism",
    vendor: "Leonardo",
    kind: "image",
    blurb: "Photographic look; cinematic lighting and skin texture.",
    dims: free({ targetPx: MP1, multiple: 8, min: 16, max: 2496 }),
    defaults: { mode: "FAST", prompt_enhance: "OFF" },
    quantityKey: "quantity",
    maxQuantity: 8,
    refGuidance: "content",
    refStrength: "MID",
    defaultEnabled: true,
    verified: true,
  },
  {
    key: "phoenix-v1.0",
    label: "Phoenix 1.0",
    vendor: "Leonardo",
    kind: "image",
    blurb: "Mature Leonardo model with image-to-image, character and style guidance.",
    dims: free({ targetPx: MP1, multiple: 8, min: 32, max: 2048 }),
    defaults: { mode: "QUALITY", contrast: "MEDIUM", prompt_enhance: "OFF" },
    quantityKey: "quantity",
    maxQuantity: 8,
    refGuidance: "image_to_image",
    refStrength: "MID",
    defaultEnabled: false,
    verified: true,
  },
  // ───────────── OpenAI ─────────────
  {
    key: "gpt-image-2",
    label: "GPT Image 2",
    vendor: "OpenAI",
    kind: "image",
    blurb: "Very strong typography and layout instruction following.",
    dims: table({
      "1:1": { width: 1024, height: 1024 },
      "2:3": { width: 848, height: 1264 },
      "3:2": { width: 1264, height: 848 },
      "16:9": { width: 1376, height: 768 },
      "9:16": { width: 768, height: 1376 },
      // 912×1136 was rejected ("An error occurred"); exact-ratio sizes in multiples of 64 instead
      "4:5": { width: 1024, height: 1280 },
      "3:4": { width: 960, height: 1280 },
      "4:3": { width: 1280, height: 960 },
    }),
    defaults: { quality: "MEDIUM", prompt_enhance: "OFF" },
    quantityKey: "quantity",
    maxQuantity: 8,
    refGuidance: "image_reference",
    refStrength: null,
    defaultEnabled: true,
    verified: true,
  },
  {
    key: "gpt-image-1.5",
    label: "GPT Image 1.5",
    vendor: "OpenAI",
    kind: "image",
    blurb: "Previous GPT image model; only 1:1, 2:3, 3:2 sizes.",
    dims: table({
      "1:1": { width: 1024, height: 1024 },
      "2:3": { width: 1024, height: 1536 },
      "3:2": { width: 1536, height: 1024 },
    }),
    defaults: { quality: "MEDIUM", prompt_enhance: "OFF" },
    quantityKey: "quantity",
    maxQuantity: 8,
    refGuidance: "image_reference",
    refStrength: "MID",
    defaultEnabled: false,
    verified: true,
  },
  // ───────────── Google ─────────────
  {
    key: "nano-banana-2",
    label: "Nano Banana 2",
    vendor: "Google",
    kind: "image",
    blurb: "Gemini image model; excellent product fidelity when editing with references.",
    dims: table(GEMINI_1K),
    defaults: { prompt_enhance: "OFF" },
    quantityKey: "quantity",
    maxQuantity: 8,
    refGuidance: "image_reference",
    refStrength: "MID",
    defaultEnabled: true,
    verified: true,
  },
  {
    key: "gemini-image-2",
    label: "Nano Banana Pro",
    vendor: "Google",
    kind: "image",
    blurb: "Gemini 'Pro' image model; higher quality text and composition.",
    dims: table(GEMINI_1K),
    defaults: { prompt_enhance: "OFF" },
    quantityKey: "quantity",
    maxQuantity: 8,
    refGuidance: "image_reference",
    refStrength: "MID",
    defaultEnabled: true,
    verified: true,
  },
  // ───────────── Black Forest Labs ─────────────
  {
    key: "flux-pro-2.0",
    label: "FLUX.2 Pro",
    vendor: "Black Forest Labs",
    kind: "image",
    blurb: "Photoreal product shots; multi-reference editing.",
    dims: table({
      "1:1": { width: 1440, height: 1440 },
      "2:3": { width: 960, height: 1440 },
      "3:2": { width: 1440, height: 960 },
      "16:9": { width: 1440, height: 810 },
      "9:16": { width: 810, height: 1440 },
      "4:5": { width: 1152, height: 1440 },
      "3:4": { width: 1080, height: 1440 },
      "4:3": { width: 1440, height: 1080 },
    }),
    defaults: {},
    quantityKey: "quantity",
    maxQuantity: 8,
    refGuidance: "image_reference",
    refStrength: "MID",
    defaultEnabled: true,
    verified: true,
  },
  {
    key: "flux-kontext-pro",
    label: "FLUX.1 Kontext Pro",
    vendor: "Black Forest Labs",
    kind: "image",
    blurb: "Instruction-based image editing — good for background swaps.",
    dims: free({ targetPx: MP1, multiple: 8, min: 32, max: 2048 }),
    defaults: {},
    quantityKey: "quantity",
    maxQuantity: 8,
    refGuidance: "image_reference",
    refStrength: "MID",
    defaultEnabled: false,
    verified: true,
  },
  // ───────────── ByteDance ─────────────
  {
    key: "seedream-4.5",
    label: "Seedream 4.5",
    vendor: "ByteDance",
    kind: "image",
    blurb: "Strong photoreal + poster text; up to 6 references.",
    dims: free({ targetPx: 1.2 * MP1, multiple: 16, min: 256, max: 1440 }),
    defaults: { prompt_enhance: "OFF" },
    quantityKey: "quantity",
    maxQuantity: 6,
    refGuidance: "image_reference",
    refStrength: "MID",
    defaultEnabled: true,
    verified: true,
  },
  {
    key: "seedream-5.0-pro",
    label: "Seedream 5.0 Pro",
    vendor: "ByteDance",
    kind: "image",
    blurb: "Newest Seedream; high resolution, up to 10 references.",
    dims: free({ targetPx: 2.2 * MP1, multiple: 16, min: 768, max: 2048 }),
    defaults: { output_format: "png" },
    quantityKey: "quantity",
    maxQuantity: 6,
    refGuidance: "image_reference",
    refStrength: "MID",
    defaultEnabled: false,
    verified: true,
  },
  // ───────────── Ideogram ─────────────
  {
    key: "ideogram/ideogram-4.5",
    label: "Ideogram 4.5",
    vendor: "Ideogram",
    kind: "image",
    blurb: "Typography specialist — posters, badges, flyers.",
    dims: snapList(IDEOGRAM_45_EDGES, MP1),
    defaults: { quality: "MEDIUM", prompt_enhance: "OFF" },
    quantityKey: "quantity",
    maxQuantity: 8,
    refGuidance: "image_reference",
    refStrength: null,
    defaultEnabled: true,
    verified: true,
  },
  {
    key: "ideogram-v3.0",
    label: "Ideogram 3.0",
    vendor: "Ideogram",
    kind: "image",
    blurb: "Previous Ideogram; text-to-image only via API.",
    dims: free({ targetPx: MP1, multiple: 16, min: 512, max: 2048 }),
    defaults: { quality: "BALANCED", prompt_enhance: "OFF" },
    quantityKey: "quantity",
    maxQuantity: 8,
    refGuidance: null,
    defaultEnabled: false,
    verified: true,
  },
  // ───────────── Recraft ─────────────
  {
    key: "recraft/recraft-4.1",
    label: "Recraft 4.1",
    vendor: "Recraft",
    kind: "image",
    blurb: "Design/vector-style graphics; accepts brand colour palette.",
    dims: snapList(RECRAFT_41_EDGES, MP1),
    defaults: { prompt_enhance: "OFF" },
    quantityKey: "quantity",
    maxQuantity: 8,
    refGuidance: null,
    defaultEnabled: true,
    verified: true,
  },
  // ───────────── Video ─────────────
  // Sources: docs.leonardo.ai guides for Kling 3.0, Seedance 2.0, Veo 3.1, Motion 2.0 (read 2026-11-14).
  // Not yet verified against the live API (mock only so far); the first real call per model confirms them.
  {
    key: "kling-3.0",
    label: "Kling 3.0",
    vendor: "Kuaishou",
    kind: "video",
    blurb: "3–15 s, 720p/1080p, optional audio. First frame or up to 7 references.",
    dims: (ar) => videoTable(KLING_DIMS)(ar, "1080p"),
    video: {
      durations: { min: 3, max: 15 },
      resolutions: ["720p", "1080p"],
      dims: videoTable(KLING_DIMS),
      resParams: (res) => ({ mode: res === "1080p" ? "RESOLUTION_1080" : "RESOLUTION_720" }),
      inputs: { start_frame: "start_frame", reference: "image_reference" },
      referenceStrength: null,
      audioKey: "motion_has_audio",
      maxPrompt: 2500,
    },
    quantityKey: null,
    refGuidance: "start_frame",
    defaultEnabled: true,
    verified: true,
  },
  {
    key: "hailuo-03",
    label: "Hailuo 03",
    vendor: "MiniMax",
    kind: "video",
    blurb: "5–15 s, 480p/768p/2K, always generates audio. First frame or up to 9 references. 720p is sent as 768p, 1080p as 2K.",
    dims: (ar) => videoTable(HAILUO_DIMS)(ar, "720p"),
    video: {
      durations: { min: 5, max: 15 },
      resolutions: ["480p", "720p", "1080p"],
      dims: videoTable(HAILUO_DIMS),
      // TURBO is Leonardo's default (cheapest/fastest); audio can't be switched off on this model
      resParams: () => ({ quality: "TURBO", motion_has_audio: true }),
      inputs: { start_frame: "start_frame", reference: "image_reference" },
      referenceStrength: null,
      audioKey: null,
      quantityOne: true,
      maxPrompt: 7000,
    },
    quantityKey: null,
    refGuidance: "start_frame",
    defaultEnabled: false,
    verified: false,
  },
  {
    key: "seedance-2.0",
    label: "Seedance 2.0",
    vendor: "ByteDance",
    kind: "video",
    blurb: "4–15 s, 480p–1080p, strong motion. First frame or up to 4 references.",
    dims: (ar) => videoTable(STD_DIMS)(ar, "720p"),
    video: {
      durations: { min: 4, max: 15 },
      resolutions: ["480p", "720p", "1080p"],
      dims: videoTable(STD_DIMS),
      resParams: (res) => ({ mode: `RESOLUTION_${res.replace("p", "")}` }),
      inputs: { start_frame: "start_frame", reference: "image_reference" },
      referenceStrength: "MID",
      audioKey: "motion_has_audio",
      quantityOne: true,
    },
    quantityKey: null,
    refGuidance: "start_frame",
    defaultEnabled: true,
    verified: true,
  },
  {
    key: "veo-3.1-generate-001",
    label: "Veo 3.1",
    vendor: "Google",
    kind: "video",
    blurb: "4/6/8 s, 720p/1080p, native audio. First frame or up to 3 references. 16:9 and 9:16 only.",
    dims: (ar) => videoTable(VEO_DIMS)(ar, "720p"),
    video: {
      durations: [4, 6, 8],
      resolutions: ["720p", "1080p"],
      dims: videoTable(VEO_DIMS),
      inputs: { start_frame: "start_frame", reference: "image_reference" },
      referenceStrength: "MID",
      audioKey: "motion_has_audio",
      quantityOne: true,
    },
    quantityKey: null,
    refGuidance: "start_frame",
    defaultEnabled: true,
    verified: true,
  },
  {
    key: "veo-3.1-fast-generate-001",
    label: "Veo 3.1 Fast",
    vendor: "Google",
    kind: "video",
    blurb: "Faster, cheaper Veo. 4/6/8 s, 720p/1080p. First frame only (no references). 16:9 and 9:16 only.",
    dims: (ar) => videoTable(VEO_DIMS)(ar, "720p"),
    video: {
      durations: [4, 6, 8],
      resolutions: ["720p", "1080p"],
      dims: videoTable(VEO_DIMS),
      inputs: { start_frame: "start_frame" },
      audioKey: "motion_has_audio",
      quantityOne: true,
    },
    quantityKey: null,
    refGuidance: "start_frame",
    defaultEnabled: true,
    verified: true,
  },
  {
    key: "motion_2.0",
    label: "Motion 2.0",
    vendor: "Leonardo",
    kind: "video",
    blurb: "Leonardo's own video model; first frame only, 480p/720p.",
    dims: (ar) => videoTable(MOTION_DIMS)(ar, "720p"),
    video: {
      durations: [5],
      resolutions: ["480p", "720p"],
      dims: videoTable(MOTION_DIMS),
      inputs: { start_frame: "start_frame" },
      audioKey: null,
      quantityOne: true,
    },
    defaults: { prompt_enhance: "OFF" },
    quantityKey: null,
    refGuidance: "start_frame",
    defaultEnabled: false,
    verified: true,
  },
];

/** Snap a requested duration to one the model accepts. */
export function snapDuration(spec: VideoSpec, seconds: number) {
  if (Array.isArray(spec.durations)) {
    // ties go to the longer clip (5 s on Veo → 6 s), which is closer to what was asked for
    return spec.durations.reduce((a, b) => (Math.abs(b - seconds) < Math.abs(a - seconds) || (Math.abs(b - seconds) === Math.abs(a - seconds) && b > a) ? b : a));
  }
  return Math.max(spec.durations.min, Math.min(spec.durations.max, Math.round(seconds)));
}

/** Pick the requested resolution if offered, else the closest offered one. */
export function snapResolution(spec: VideoSpec, res: Resolution): Resolution {
  if (spec.resolutions.includes(res)) return res;
  const rank = (r: Resolution) => RESOLUTIONS.indexOf(r);
  return spec.resolutions.reduce((a, b) => (Math.abs(rank(b) - rank(res)) < Math.abs(rank(a) - rank(res)) ? b : a));
}

export const MODEL_MAP = new Map(MODELS.map((m) => [m.key, m]));

/** A custom model (raw model string added on the Models page) — uses generic sizing. */
export function customModel(key: string, kind: "image" | "video" = "image"): ModelDef {
  return {
    key,
    label: key,
    vendor: "Custom",
    kind,
    blurb: "Custom model string — configure parameters via overrides.",
    dims: kind === "video" ? (ar) => videoTable(STD_DIMS)(ar, "720p") : free({ targetPx: MP1, multiple: 16, min: 256, max: 2048 }),
    video:
      kind === "video"
        ? {
            durations: { min: 4, max: 10 },
            resolutions: ["720p", "1080p"],
            dims: videoTable(STD_DIMS),
            inputs: { start_frame: "start_frame", reference: "image_reference" },
            audioKey: "motion_has_audio",
            quantityOne: true,
          }
        : undefined,
    defaults: {},
    quantityKey: kind === "video" ? null : "quantity",
    maxQuantity: 8,
    refGuidance: kind === "video" ? "start_frame" : "image_reference",
    refStrength: kind === "video" ? null : "MID",
    defaultEnabled: true,
    verified: false,
  };
}

export type VideoOptions = { duration: number; resolution: Resolution; audio: boolean; input: VideoInput };

export type BuildInput = {
  model: ModelDef;
  prompt: string;
  aspectRatio: AspectRatio;
  quantity: number;
  referenceImageId?: string | null;
  overrides?: Record<string, unknown>;
  /** video prompts only */
  video?: VideoOptions;
};

/** Why a model can't run a video prompt as configured (null = it can). */
export function videoUnsupported(model: ModelDef, input: VideoInput, prompt = ""): string | null {
  if (!model.video) return "Not a video model";
  const max = model.video.maxPrompt;
  if (max && prompt.length > max)
    return `Prompt is ${prompt.length.toLocaleString("en-AU")} characters; ${model.label} accepts at most ${max.toLocaleString("en-AU")}. Shorten it by ${(prompt.length - max).toLocaleString("en-AU")}+ characters`;
  if (input === "start_frame" && !model.video.inputs.start_frame) return `${model.label} can't start from a product photo`;
  if (input === "reference" && !model.video.inputs.reference) return `${model.label} can't take a product reference image (use first frame instead)`;
  return null;
}

/** Build the v2 request body for a model. */
export function buildRequest({ model, prompt, aspectRatio, quantity, referenceImageId, overrides, video }: BuildInput) {
  if (model.video && video) return buildVideoRequest(model, model.video, prompt, aspectRatio, video, referenceImageId ?? null, overrides);
  const { width, height } = model.dims(aspectRatio);
  const parameters: Record<string, unknown> = {
    prompt,
    width,
    height,
    ...(model.defaults ?? {}),
  };
  if (model.quantityKey) {
    parameters[model.quantityKey] = Math.max(1, Math.min(quantity, model.maxQuantity ?? 8));
  }
  if (referenceImageId && model.refGuidance) {
    const item: Record<string, unknown> = { image: { id: referenceImageId, type: "UPLOADED" } };
    if (model.refStrength) item.strength = model.refStrength;
    parameters.guidances = { [model.refGuidance]: [item] };
  }
  if (overrides) Object.assign(parameters, overrides);
  return { model: model.key, public: false, parameters };
}

function buildVideoRequest(
  model: ModelDef,
  spec: VideoSpec,
  prompt: string,
  ar: AspectRatio,
  v: VideoOptions,
  refId: string | null,
  overrides?: Record<string, unknown>,
) {
  const res = snapResolution(spec, v.resolution);
  const { width, height } = spec.dims(ar, res);
  const parameters: Record<string, unknown> = {
    prompt,
    width,
    height,
    duration: snapDuration(spec, v.duration),
    ...(spec.resParams?.(res) ?? {}),
    ...(model.defaults ?? {}),
  };
  if (spec.audioKey) parameters[spec.audioKey] = v.audio;
  if (spec.quantityOne) parameters.quantity = 1;
  const key = v.input === "text" ? null : spec.inputs[v.input];
  if (refId && key) {
    const item: Record<string, unknown> = { image: { id: refId, type: "UPLOADED" } };
    if (v.input === "reference" && spec.referenceStrength) item.strength = spec.referenceStrength;
    parameters.guidances = { [key]: [item] };
  }
  if (overrides) Object.assign(parameters, overrides);
  return { model: model.key, public: false, parameters };
}
