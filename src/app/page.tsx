"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  Columns2,
  History,
  Film,
  ImagePlus,
  LayoutGrid,
  Loader2,
  Play,
  Search,
  Target,
  Upload,
  List as ListIcon,
  Wand2,
  X,
} from "lucide-react";
import {
  ACTIVE,
  api,
  fmtCost,
  inputLabel,
  mediaSrc,
  uploadSrc,
  type Generation,
  type ModelInfo,
  type Output,
  type Prompt,
} from "@/lib/client";
import { ModelCard } from "@/components/ModelCard";
import { Lightbox, type LightItem } from "@/components/Lightbox";

type Scope = "prompt" | "category" | "all";

export default function ComparePage() {
  const [prompts, setPrompts] = useState<Prompt[]>([]);
  const [models, setModels] = useState<ModelInfo[]>([]);
  const [pid, setPid] = useState<number | null>(null);
  const [results, setResults] = useState<Generation[]>([]);
  const [chosen, setChosen] = useState<Set<string>>(new Set());
  const [quantity, setQuantity] = useState(1);
  const [view, setView] = useState<"latest" | "history">("latest");
  const [cardW, setCardW] = useState(300);
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState<{ text: string; tone: "ok" | "warn" } | null>(null);
  const [sel, setSel] = useState<Map<number, LightItem>>(new Map());
  const [withRef, setWithRef] = useState(true);
  const [showList, setShowList] = useState(false); // phones: prompt list drawer
  const [fullPrompt, setFullPrompt] = useState(false); // phones: long prompts start collapsed
  const [lb, setLb] = useState<{ items: LightItem[]; start: number; compare?: LightItem[] } | null>(null);
  const [confirm, setConfirm] = useState<{ scope: Scope; promptIds: number[]; calls: number } | null>(null);
  const kickRef = useRef(0);

  const prompt = prompts.find((p) => p.id === pid) ?? null;
  const modelMap = useMemo(() => new Map(models.map((m) => [m.key, m])), [models]);

  // ── loading ──
  const [loaded, setLoaded] = useState(false);
  const loadPrompts = useCallback(
    () =>
      api<Prompt[]>("/api/prompts").then((p) => {
        setPrompts(p);
        setLoaded(true);
      }),
    [],
  );
  const loadResults = useCallback(async () => {
    if (!pid) return setResults([]);
    setResults(await api<Generation[]>(`/api/results?promptId=${pid}`));
  }, [pid]);

  useEffect(() => {
    void loadPrompts();
    api<ModelInfo[]>("/api/models").then(setModels);
    const saved = Number(new URLSearchParams(window.location.search).get("p"));
    if (saved) setPid(saved);
    try {
      const w = Number(localStorage.getItem("lab.cardW"));
      if (w) setCardW(w);
    } catch {}
  }, [loadPrompts]);

  useEffect(() => {
    // also covers a prompt id from another test run (old link or after switching runs)
    if (prompts.length && (!pid || !prompts.some((p) => p.id === pid))) setPid(prompts[0].id);
  }, [prompts, pid]);

  useEffect(() => {
    if (!pid) return;
    window.history.replaceState(null, "", `/?p=${pid}`);
    setSel(new Map());
    void loadResults();
  }, [pid, loadResults]);

  // model selection persisted per media kind
  const kind = prompt?.kind ?? "image";
  useEffect(() => {
    if (!models.length) return;
    let keys: string[] | null = null;
    try {
      keys = JSON.parse(localStorage.getItem(`lab.models.${kind}`) ?? "null");
    } catch {}
    const enabled = models.filter((m) => m.enabled && m.kind === kind).map((m) => m.key);
    setChosen(new Set((keys ?? enabled).filter((k) => enabled.includes(k))));
  }, [models, kind]);

  const toggleModel = (key: string) => {
    setChosen((cur) => {
      const next = new Set(cur);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      try {
        localStorage.setItem(`lab.models.${kind}`, JSON.stringify([...next]));
      } catch {}
      return next;
    });
  };

  // ── polling: fast while anything is generating, slow otherwise (to pick up teammates' votes and runs) ──
  const anyActive = results.some((g) => ACTIVE.has(g.status));
  useEffect(() => {
    const fast = anyActive || Date.now() - kickRef.current < 8000;
    const t = setInterval(
      () => {
        if (document.hidden || lb) return;
        void loadResults();
        void loadPrompts();
      },
      fast ? 2500 : 15000,
    );
    return () => clearInterval(t);
  }, [anyActive, loadResults, loadPrompts, lb]);

  // ── derived ──
  const visibleModels = useMemo(() => {
    const keys = new Set(chosen);
    for (const g of results) keys.add(g.model_key);
    return models.filter((m) => keys.has(m.key) && m.kind === kind);
  }, [chosen, results, models, kind]);

  const latestByModel = useMemo(() => {
    const m = new Map<string, Generation>();
    for (const g of results) if (!m.has(g.model_key)) m.set(g.model_key, g);
    return m;
  }, [results]);

  const runs = useMemo(() => {
    const byRun = new Map<number, Generation[]>();
    for (const g of results) {
      if (!byRun.has(g.run_id)) byRun.set(g.run_id, []);
      byRun.get(g.run_id)!.push(g);
    }
    return [...byRun.entries()];
  }, [results]);

  const grouped = useMemo(() => {
    const ql = q.toLowerCase();
    const list = prompts.filter(
      (p) => !ql || [p.test_id, p.prompt, p.ad_category, p.sku ?? "", p.product_name ?? ""].join(" ").toLowerCase().includes(ql),
    );
    const g = new Map<string, Prompt[]>();
    for (const p of list) {
      const k = p.ad_category || "Uncategorised";
      if (!g.has(k)) g.set(k, []);
      g.get(k)!.push(p);
    }
    return [...g.entries()];
  }, [prompts, q]);

  const itemFor = useCallback(
    (o: Output, g: Generation): LightItem => {
      const m = modelMap.get(g.model_key);
      return {
        output: o,
        title: m?.label ?? g.model_key,
        subtitle: `${prompt?.test_id ?? ""} · ${g.width}×${g.height} · ${fmtCost(g.credit_cost, g.cost_source).text}${g.mock ? " · MOCK" : ""}`,
        reference: g.ref_image,
      };
    },
    [modelMap, prompt],
  );

  const viewItems = useMemo(() => {
    const gens = view === "latest" ? visibleModels.map((m) => latestByModel.get(m.key)).filter(Boolean) as Generation[] : results;
    return gens.flatMap((g) => g.outputs.map((o) => itemFor(o, g)));
  }, [view, visibleModels, latestByModel, results, itemFor]);

  const openOutput = (o: Output) => {
    const idx = viewItems.findIndex((it) => it.output?.id === o.id);
    setLb({ items: viewItems, start: Math.max(0, idx) });
  };

  const toggleSel = (o: Output, g: Generation) => {
    setSel((cur) => {
      const next = new Map(cur);
      if (next.has(o.id)) next.delete(o.id);
      else if (next.size < 6) next.set(o.id, itemFor(o, g));
      return next;
    });
  };

  // ── actions ──
  const modelsForRun = [...chosen].filter((k) => modelMap.get(k)?.kind === kind);

  const askRun = (scope: Scope) => {
    if (!prompt) return;
    const ids =
      scope === "prompt"
        ? [prompt.id]
        : scope === "category"
          ? prompts.filter((p) => p.ad_category === prompt.ad_category && p.kind === kind).map((p) => p.id)
          : prompts.filter((p) => p.kind === kind).map((p) => p.id);
    const calls = ids.length * modelsForRun.length;
    // videos cost several times more than images: always confirm
    if (scope === "prompt" && kind !== "video") return void run(ids);
    setConfirm({ scope, promptIds: ids, calls });
  };

  const run = async (promptIds: number[]) => {
    setConfirm(null);
    if (!modelsForRun.length) return setToast({ text: "Select at least one model", tone: "warn" });
    setBusy(true);
    try {
      const r = await api<{ queued: number; warnings: string[] }>("/api/runs", {
        method: "POST",
        json: { promptIds, modelKeys: modelsForRun, quantity },
      });
      kickRef.current = Date.now();
      setView("latest");
      setToast({
        text: `Queued ${r.queued} generation${r.queued === 1 ? "" : "s"}${r.warnings.length ? ` · ${r.warnings.join(" · ")}` : ""}`,
        tone: r.warnings.length ? "warn" : "ok",
      });
      await Promise.all([loadResults(), loadPrompts()]);
    } catch (e) {
      setToast({ text: (e as Error).message, tone: "warn" });
    } finally {
      setBusy(false);
    }
  };

  const retry = async (g: Generation) => {
    try {
      await api(`/api/generations/${g.id}`, { method: "POST" });
      kickRef.current = Date.now();
      void loadResults();
    } catch (e) {
      setToast({ text: (e as Error).message, tone: "warn" });
    }
  };

  const uploadRef = async (file: File) => {
    if (!prompt) return;
    const fd = new FormData();
    fd.append("file", file);
    try {
      await api(`/api/prompts/${prompt.id}/image`, { method: "POST", body: fd });
      await loadPrompts();
      setToast({ text: "Reference image attached — this prompt now runs as image-to-image", tone: "ok" });
    } catch (e) {
      setToast({ text: (e as Error).message, tone: "warn" });
    }
  };

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), 6000);
    return () => clearTimeout(t);
  }, [toast]);

  const refImg = prompt && prompt.input_mode !== "text" ? (prompt.input_image ?? prompt.product_ref_image ?? null) : null;
  const refItem: LightItem | null =
    prompt && refImg ? { src: uploadSrc(refImg), title: "Reference image", subtitle: `${prompt.test_id} · input sent to the models` } : null;
  const compareSet = [...(withRef && refItem ? [refItem] : []), ...sel.values()];
  // min(…, 100%) so a wide card setting never overflows a phone screen
  const gridStyle = { gridTemplateColumns: `repeat(auto-fill, minmax(min(${cardW}px, 100%), 1fr))` };

  return (
    <div className="md:flex md:h-[calc(100vh-56px)]">
      {/* ── Prompt sidebar: fixed column on desktop, slide-out drawer on phones ── */}
      {showList && <div className="fixed inset-0 z-40 bg-black/60 md:hidden" onClick={() => setShowList(false)} />}
      <aside
        className={`fixed inset-y-0 left-0 z-50 flex w-[85vw] max-w-80 flex-col border-r border-line bg-panel transition-transform md:static md:z-auto md:w-80 md:max-w-none md:translate-x-0 md:bg-panel/50 ${
          showList ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex items-center justify-between px-4 pt-3 md:hidden">
          <span className="text-sm font-semibold">Prompts ({prompts.length})</span>
          <button onClick={() => setShowList(false)} className="rounded-md p-1.5 text-muted hover:text-ink" aria-label="Close prompt list">
            <X size={18} />
          </button>
        </div>
        <div className="p-3">
          <div className="flex items-center gap-2 rounded-lg border border-line bg-panel-2 px-2.5 focus-within:border-accent/60">
            <Search size={14} className="text-faint" />
            <input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Search prompts, SKUs…"
              className="h-9 w-full bg-transparent text-sm outline-none placeholder:text-faint"
            />
          </div>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto px-2 pb-4">
          {grouped.map(([cat, list]) => (
            <div key={cat} className="mb-3">
              <div className="px-2 pt-2 pb-1.5 text-[10px] font-semibold tracking-wider text-faint uppercase">{cat}</div>
              {list.map((p) => (
                <button
                  key={p.id}
                  onClick={() => {
                    setPid(p.id);
                    setShowList(false);
                  }}
                  className={`mb-0.5 w-full rounded-lg px-2.5 py-2 text-left transition ${
                    p.id === pid ? "bg-panel-3 ring-1 ring-line-2" : "hover:bg-panel-2"
                  }`}
                >
                  <div className="flex items-center gap-2">
                    <span className="rounded bg-accent/15 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-accent-2">{p.test_id}</span>
                    {p.sku && <span className="font-mono text-[10px] text-faint">{p.sku}</span>}
                    <span className="ml-auto flex items-center gap-1.5 text-[10px] text-faint">
                      {p.kind === "video" && <Film size={11} className="text-accent-2" />}
                      {p.input_mode !== "text" && <ImagePlus size={11} className="text-warn" />}
                      {p.aspect_ratio}
                    </span>
                  </div>
                  <p className="mt-1 line-clamp-2 text-xs leading-snug text-muted">{p.prompt}</p>
                  <div className="mt-1.5 flex items-center gap-2 text-[10px] text-faint">
                    {p.running > 0 ? (
                      <span className="flex items-center gap-1 text-accent-2">
                        <Loader2 size={10} className="animate-spin" /> {p.running} running
                      </span>
                    ) : (
                      <span>{p.models_done ? `${p.models_done} models · ${p.done} runs` : "Not run yet"}</span>
                    )}
                  </div>
                </button>
              ))}
            </div>
          ))}
          {!prompts.length && (
            <div className="p-4 text-sm text-muted">
              No prompts in this test run yet. <Link href="/library?import=1" className="text-accent">Import a prompt sheet →</Link>
              <br />
              <Link href="/runs" className="mt-2 inline-block text-accent">
                Open another test run →
              </Link>
            </div>
          )}
        </div>
      </aside>

      {/* ── Main ── */}
      <section className="min-w-0 md:flex-1 md:overflow-y-auto">
        {prompt ? (
          <div className="mx-auto max-w-[1800px] space-y-4 p-3 md:space-y-5 md:p-5">
            {/* phones: open the prompt list */}
            <button
              onClick={() => setShowList(true)}
              className="flex w-full items-center gap-2 rounded-xl border border-line bg-panel px-3 py-2.5 text-left text-sm md:hidden"
            >
              <ListIcon size={16} className="text-accent" />
              <span className="font-mono text-xs font-semibold text-accent-2">{prompt.test_id}</span>
              <span className="truncate text-muted">{prompt.ad_category}</span>
              <span className="ml-auto shrink-0 text-xs text-faint">All prompts ({prompts.length})</span>
            </button>
            {/* Prompt header */}
            <div className="rounded-xl border border-line bg-panel p-4 md:p-5">
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <span className="rounded-md bg-accent/15 px-2 py-0.5 font-mono font-semibold text-accent-2">{prompt.test_id}</span>
                <span className="font-medium text-ink">{prompt.ad_category}</span>
                {prompt.sku && (
                  <span className="text-muted">
                    · <span className="font-mono">{prompt.sku}</span> {prompt.product_name}
                  </span>
                )}
                <span className="flex w-full items-center gap-2 sm:ml-auto sm:w-auto">
                  <Badge>{prompt.aspect_ratio}</Badge>
                  <Badge tone={prompt.input_mode !== "text" ? "warn" : undefined}>{inputLabel(prompt)}</Badge>
                  {prompt.kind === "video" && (
                    <Badge>
                      {prompt.duration ?? 5}s · {prompt.resolution ?? "720p"} · {prompt.audio ? "audio" : "no audio"}
                    </Badge>
                  )}
                  <Link href={`/library?edit=${prompt.id}`} className="text-muted hover:text-ink">
                    Edit
                  </Link>
                </span>
              </div>
              <div className="mt-3 flex flex-col gap-4 sm:flex-row sm:gap-5">
                <div className="min-w-0 flex-1 space-y-3">
                  <p className={`text-sm leading-relaxed text-ink/90 md:line-clamp-none md:text-[15px] ${fullPrompt ? "" : "line-clamp-4"}`}>{prompt.prompt}</p>
                  <button onClick={() => setFullPrompt((v) => !v)} className="-mt-1 text-xs text-accent md:hidden">
                    {fullPrompt ? "Show less" : "Show full prompt"}
                  </button>
                  {prompt.criteria && (
                    <div className="flex gap-2 rounded-lg border border-line bg-panel-2 px-3 py-2 text-sm">
                      <Target size={15} className="mt-0.5 shrink-0 text-accent" />
                      <div>
                        <span className="text-[10px] font-semibold tracking-wider text-faint uppercase">Pass / fail criteria</span>
                        <p className="text-muted">{prompt.criteria}</p>
                      </div>
                    </div>
                  )}
                </div>
                {prompt.input_mode !== "text" && (
                  <div className="w-36 shrink-0 self-center sm:self-auto">
                    <div className="mb-1 text-[10px] font-semibold tracking-wider text-faint uppercase">
                      {prompt.input_mode === "start_frame" ? "First frame" : "Reference"}
                    </div>
                    {refImg ? (
                      <button
                        onClick={() => refItem && setLb({ items: [refItem], start: 0 })}
                        title="View reference image"
                        className="checker relative block aspect-square w-full cursor-zoom-in overflow-hidden rounded-lg border border-line-2 hover:border-accent"
                      >
                        {/* eslint-disable-next-line @next/next/no-img-element */}
                        <img src={uploadSrc(refImg)} alt="" className="h-full w-full object-contain" />
                      </button>
                    ) : (
                      <span className="checker relative block aspect-square overflow-hidden rounded-lg border border-dashed border-line-2" />
                    )}
                    <div className="mt-1 flex items-center justify-between text-[10px] text-faint">
                      <span>{refImg && !prompt.input_image ? `From ${prompt.sku}` : refImg ? "Prompt image" : "None yet"}</span>
                      <label className="flex cursor-pointer items-center gap-1 text-muted hover:text-ink">
                        <Upload size={11} /> {refImg ? "Replace" : "Upload"}
                        <input
                          type="file"
                          accept="image/*,.avif,.heic"
                          className="hidden"
                          onChange={(e) => e.target.files?.[0] && uploadRef(e.target.files[0])}
                        />
                      </label>
                    </div>
                  </div>
                )}
              </div>
            </div>

            {/* Generate bar */}
            <div className="rounded-xl border border-line bg-panel p-4">
              <div className="mb-2.5 flex items-center gap-3 text-xs text-muted">
                <span className="font-semibold tracking-wider text-faint uppercase">Models</span>
                <button
                  className="hover:text-ink"
                  onClick={() => {
                    const all = models.filter((m) => m.enabled && m.kind === kind).map((m) => m.key);
                    setChosen(new Set(all));
                    try {
                      localStorage.setItem(`lab.models.${kind}`, JSON.stringify(all));
                    } catch {}
                  }}
                >
                  All
                </button>
                <button
                  className="hover:text-ink"
                  onClick={() => {
                    setChosen(new Set());
                    try {
                      localStorage.setItem(`lab.models.${kind}`, "[]");
                    } catch {}
                  }}
                >
                  None
                </button>
                <Link href="/models" className="ml-auto hover:text-ink">
                  Manage models →
                </Link>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {models
                  .filter((m) => m.enabled && m.kind === kind)
                  .map((m) => {
                    const on = chosen.has(m.key);
                    const noRef =
                      prompt.kind === "video"
                        ? prompt.input_mode !== "text" && !(m.videoInputs ?? []).includes(prompt.input_mode)
                        : prompt.input_mode === "reference" && !m.supportsReference;
                    return (
                      <button
                        key={m.key}
                        onClick={() => toggleModel(m.key)}
                        title={noRef ? `${m.label} can't use the product image this way (${inputLabel(prompt)}): it will be skipped for this prompt` : m.blurb}
                        className={`rounded-full border px-3 py-1.5 text-xs font-medium transition ${
                          on
                            ? "border-accent/60 bg-accent/15 text-ink"
                            : "border-line text-muted hover:border-line-2 hover:text-ink"
                        } ${noRef ? "line-through opacity-60" : ""}`}
                      >
                        {m.label}
                      </button>
                    );
                  })}
                {!models.some((m) => m.enabled && m.kind === kind) && (
                  <span className="text-sm text-muted">
                    No {kind} models enabled — <Link href="/models" className="text-accent">enable some</Link>.
                  </span>
                )}
              </div>
              <div className="mt-4 flex flex-wrap items-center gap-3">
                <label className="flex items-center gap-2 text-xs text-muted">
                  Outputs per model
                  <select
                    value={quantity}
                    onChange={(e) => setQuantity(Number(e.target.value))}
                    className="rounded-md border border-line bg-panel-2 px-2 py-1 text-ink outline-none"
                  >
                    {[1, 2, 3, 4].map((n) => (
                      <option key={n}>{n}</option>
                    ))}
                  </select>
                </label>
                <div className="flex w-full flex-wrap items-center gap-2 sm:ml-auto sm:w-auto">
                  <button
                    onClick={() => askRun("category")}
                    disabled={busy}
                    className="rounded-lg border border-line px-3 py-2 text-xs text-muted transition hover:border-line-2 hover:text-ink disabled:opacity-50"
                  >
                    Run whole category
                  </button>
                  <button
                    onClick={() => askRun("all")}
                    disabled={busy}
                    className="rounded-lg border border-line px-3 py-2 text-xs text-muted transition hover:border-line-2 hover:text-ink disabled:opacity-50"
                  >
                    Run entire sheet
                  </button>
                  <button
                    onClick={() => askRun("prompt")}
                    disabled={busy || !modelsForRun.length}
                    className="flex items-center gap-2 rounded-lg bg-accent px-4 py-2 text-sm font-semibold text-white shadow-lg shadow-accent/20 transition hover:bg-accent/90 disabled:opacity-50"
                  >
                    {busy ? <Loader2 size={15} className="animate-spin" /> : <Wand2 size={15} />}
                    Generate across {modelsForRun.length} model{modelsForRun.length === 1 ? "" : "s"}
                  </button>
                </div>
              </div>
            </div>

            {/* View controls */}
            <div className="flex items-center gap-3">
              <div className="flex rounded-lg border border-line bg-panel p-0.5 text-xs">
                <Seg on={view === "latest"} onClick={() => setView("latest")} icon={<LayoutGrid size={13} />}>
                  Latest per model
                </Seg>
                <Seg on={view === "history"} onClick={() => setView("history")} icon={<History size={13} />}>
                  All runs ({runs.length})
                </Seg>
              </div>
              <label className="ml-auto hidden items-center gap-2 text-xs text-muted sm:flex">
                Card size
                <input
                  type="range"
                  min={220}
                  max={560}
                  value={cardW}
                  onChange={(e) => {
                    setCardW(Number(e.target.value));
                    try {
                      localStorage.setItem("lab.cardW", e.target.value);
                    } catch {}
                  }}
                  className="accent-[#8b6cff]"
                />
              </label>
            </div>

            {/* Results */}
            {view === "latest" ? (
              <div className="grid gap-4" style={gridStyle}>
                {visibleModels.map((m) => {
                  const g = latestByModel.get(m.key) ?? null;
                  return (
                    <ModelCard
                      key={m.key + (g?.id ?? "")}
                      model={m}
                      gen={g}
                      aspect={prompt.aspect_ratio}
                      selected={new Set(sel.keys())}
                      onToggleSelect={(o) => g && toggleSel(o, g)}
                      onOpen={openOutput}
                      onRetry={retry}
                    />
                  );
                })}
                {!visibleModels.length && <Empty>Select models above, then hit Generate.</Empty>}
              </div>
            ) : (
              <div className="space-y-6">
                {runs.map(([runId, gens]) => (
                  <div key={runId}>
                    <div className="mb-2 flex items-center gap-2 text-xs text-muted">
                      <span className="font-mono text-faint">Run #{runId}</span>
                      <span>{new Date(gens[0].run_created_at.replace(" ", "T") + "Z").toLocaleString()}</span>
                      <span className="text-faint">· {gens.length} models</span>
                    </div>
                    <div className="grid gap-4" style={gridStyle}>
                      {gens.map((g) => (
                        <ModelCard
                          key={g.id}
                          model={modelMap.get(g.model_key) ?? { key: g.model_key, label: g.model_key, vendor: "" }}
                          gen={g}
                          aspect={prompt.aspect_ratio}
                          selected={new Set(sel.keys())}
                          onToggleSelect={(o) => toggleSel(o, g)}
                          onOpen={openOutput}
                          onRetry={retry}
                        />
                      ))}
                    </div>
                  </div>
                ))}
                {!runs.length && <Empty>No runs yet for this prompt.</Empty>}
              </div>
            )}
          </div>
        ) : (
          <div className="grid h-full min-h-[60vh] place-items-center text-muted">
            {loaded && !prompts.length ? (
              <div className="max-w-sm space-y-3 text-center text-sm">
                <p>This test run has no prompts yet.</p>
                <div className="flex justify-center gap-2">
                  <Link href="/library?import=1" className="rounded-lg bg-accent px-3 py-2 font-semibold text-white">
                    Import a prompt sheet
                  </Link>
                  <Link href="/runs" className="rounded-lg border border-line px-3 py-2 hover:text-ink">
                    Other test runs
                  </Link>
                </div>
              </div>
            ) : (
              <Loader2 className="animate-spin" />
            )}
          </div>
        )}
      </section>

      {/* Compare tray */}
      {sel.size > 0 && (
        <div className="fixed bottom-3 left-1/2 z-40 flex w-max max-w-[calc(100vw-1.5rem)] -translate-x-1/2 flex-wrap items-center gap-2 rounded-2xl sm:bottom-5 sm:gap-3 border border-line-2 bg-panel-2/95 p-2 pl-3 shadow-2xl backdrop-blur">
          <div className="flex -space-x-2">
            {compareSet.map((it) => (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                key={it.output?.id ?? it.src}
                src={it.output ? (it.output.media_type === "video" && it.output.poster_path ? mediaSrc({ local_path: it.output.poster_path, remote_url: null }) : mediaSrc(it.output)) : it.src}
                alt=""
                className={`h-9 w-9 rounded-md border-2 object-cover ${it.output ? "border-panel-2" : "border-warn"}`}
              />
            ))}
          </div>
          <span className="text-sm text-muted">{sel.size} selected</span>
          {refItem && (
            <label className="flex cursor-pointer items-center gap-1.5 text-xs text-muted" title="Add the reference image as a pane in the comparison">
              <input type="checkbox" checked={withRef} onChange={(e) => setWithRef(e.target.checked)} className="accent-[#8b6cff]" />
              + reference
            </label>
          )}
          <button
            disabled={compareSet.length < 2}
            onClick={() => setLb({ items: compareSet, start: 0, compare: compareSet })}
            className="flex items-center gap-1.5 rounded-lg bg-accent px-3 py-2 text-sm font-semibold text-white disabled:opacity-40"
          >
            <Columns2 size={14} /> Compare side by side
          </button>
          <button onClick={() => setSel(new Map())} className="rounded-lg p-2 text-muted hover:bg-panel-3 hover:text-ink">
            <X size={16} />
          </button>
        </div>
      )}

      {/* Confirm bulk run */}
      {confirm && (
        <div className="fixed inset-0 z-50 grid place-items-center bg-black/60 p-4" onClick={() => setConfirm(null)}>
          <div className="w-full max-w-md rounded-2xl border border-line-2 bg-panel p-6" onClick={(e) => e.stopPropagation()}>
            <h3 className="text-lg font-semibold">
              {confirm.scope === "prompt"
                ? `Generate ${confirm.calls} video clip${confirm.calls === 1 ? "" : "s"}?`
                : `Run ${confirm.scope === "category" ? `“${prompt?.ad_category}”` : "the entire sheet"}?`}
            </h3>
            <p className="mt-2 text-sm text-muted">
              {confirm.promptIds.length} prompt{confirm.promptIds.length === 1 ? "" : "s"} × {modelsForRun.length} model
              {modelsForRun.length === 1 ? "" : "s"} × {quantity} output{quantity === 1 ? "" : "s"} ={" "}
              <b className="text-ink">{confirm.calls} API calls</b>. This spends credits on the live API.
            </p>
            {kind === "video" && prompt && (
              <p className="mt-2 rounded-lg border border-warn/30 bg-warn/10 px-3 py-2 text-xs text-warn">
                Each clip: {prompt.duration ?? 5}s at {prompt.resolution ?? "720p"}, {prompt.audio ? "with" : "without"} audio. Video costs
                several times more than an image; longer, 1080p and audio clips cost more. Each model snaps to its nearest allowed length.
              </p>
            )}
            <div className="mt-6 flex justify-end gap-2">
              <button onClick={() => setConfirm(null)} className="rounded-lg px-4 py-2 text-sm text-muted hover:text-ink">
                Cancel
              </button>
              <button
                onClick={() => run(confirm.promptIds)}
                className="flex items-center gap-2 rounded-lg bg-accent px-4 py-2 text-sm font-semibold text-white"
              >
                <Play size={14} /> Run {confirm.calls} generations
              </button>
            </div>
          </div>
        </div>
      )}

      {toast && (
        <div
          className={`fixed top-16 right-5 z-50 max-w-md rounded-xl border px-4 py-3 text-sm shadow-xl ${
            toast.tone === "ok" ? "border-good/30 bg-panel-2 text-ink" : "border-warn/40 bg-panel-2 text-warn"
          }`}
        >
          {toast.text}
        </div>
      )}

      {lb && <Lightbox items={lb.items} start={lb.start} compare={lb.compare} onClose={() => { setLb(null); void loadResults(); }} />}
    </div>
  );
}

function Badge({ children, tone }: { children: React.ReactNode; tone?: "warn" }) {
  return (
    <span
      className={`rounded-md border px-2 py-0.5 font-mono text-[11px] ${
        tone === "warn" ? "border-warn/30 bg-warn/10 text-warn" : "border-line bg-panel-2 text-muted"
      }`}
    >
      {children}
    </span>
  );
}

function Seg({ on, onClick, icon, children }: { on: boolean; onClick: () => void; icon: React.ReactNode; children: React.ReactNode }) {
  return (
    <button
      onClick={onClick}
      className={`flex items-center gap-1.5 rounded-md px-3 py-1.5 transition ${on ? "bg-panel-3 text-ink" : "text-muted hover:text-ink"}`}
    >
      {icon}
      {children}
    </button>
  );
}

function Empty({ children }: { children: React.ReactNode }) {
  return <div className="col-span-full rounded-xl border border-dashed border-line p-10 text-center text-sm text-muted">{children}</div>;
}
