"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Pause, Play, RotateCcw, Volume2, VolumeX } from "lucide-react";

/**
 * One transport for every <video> inside `root`: play/pause together, scrub together, restart, sound.
 * The first video is the clock; others are nudged back in line when they drift more than ~0.15 s.
 * Clips of different lengths each stop at their own end and loop with the rest on restart.
 */
export function VideoSyncBar({ root }: { root: React.RefObject<HTMLElement | null> }) {
  const [playing, setPlaying] = useState(false);
  const [t, setT] = useState(0);
  const [dur, setDur] = useState(0);
  const [muted, setMuted] = useState(true);
  const scrubbing = useRef(false);

  const videos = useCallback(() => Array.from(root.current?.querySelectorAll("video") ?? []), [root]);

  // Some files (e.g. browser-recorded WebM) don't state their length until read to the end; ask the browser to find it.
  useEffect(() => {
    const vs = videos();
    const fix = (v: HTMLVideoElement) => {
      if (v.duration === Infinity) {
        const back = () => {
          v.removeEventListener("durationchange", back);
          v.currentTime = 0;
        };
        v.addEventListener("durationchange", back);
        v.currentTime = 1e101;
      }
    };
    const onMeta = (e: Event) => fix(e.currentTarget as HTMLVideoElement);
    vs.forEach((v) => {
      v.loop = false; // the bar loops them together instead
      v.muted = true;
      if (v.readyState >= 1) fix(v);
      v.addEventListener("loadedmetadata", onMeta);
    });
    return () => vs.forEach((v) => v.removeEventListener("loadedmetadata", onMeta));
  }, [videos]);

  // clock + drift correction + shared loop
  useEffect(() => {
    const id = setInterval(() => {
      const vs = videos();
      if (!vs.length) return;
      const lengths = vs.map((v) => (Number.isFinite(v.duration) ? v.duration : 0));
      const longest = Math.max(0, ...lengths);
      setDur(longest);
      const master = vs.reduce((a, b) => ((Number.isFinite(b.duration) ? b.duration : 0) > (Number.isFinite(a.duration) ? a.duration : 0) ? b : a));
      if (!scrubbing.current) setT(master.currentTime);
      if (!playing) return;
      for (const v of vs) {
        if (v === master || !Number.isFinite(v.duration)) continue;
        if (master.currentTime < v.duration && Math.abs(v.currentTime - master.currentTime) > 0.15) v.currentTime = master.currentTime;
      }
      if (longest && vs.every((v) => v.ended || v.currentTime >= (Number.isFinite(v.duration) ? v.duration : Infinity) - 0.05)) {
        vs.forEach((v) => {
          v.currentTime = 0;
          void v.play().catch(() => {});
        });
      }
    }, 150);
    return () => clearInterval(id);
  }, [videos, playing]);

  const toggle = () => {
    const vs = videos();
    if (playing) {
      vs.forEach((v) => v.pause());
      setPlaying(false);
    } else {
      vs.forEach((v) => {
        if (Number.isFinite(v.duration) && t < v.duration) v.currentTime = t;
        void v.play().catch(() => {});
      });
      setPlaying(true);
    }
  };
  const seek = (to: number) => {
    setT(to);
    videos().forEach((v) => {
      v.currentTime = Number.isFinite(v.duration) ? Math.min(to, v.duration) : to;
    });
  };
  const restart = () => {
    seek(0);
    if (!playing) toggle();
  };
  const sound = () => {
    const next = !muted;
    videos().forEach((v) => (v.muted = next));
    setMuted(next);
  };

  return (
    <div className="pointer-events-auto flex items-center gap-2 rounded-lg border border-white/10 bg-black/75 px-2 py-1.5 text-xs text-white/90 backdrop-blur">
      <button onClick={toggle} className="rounded-md p-1.5 hover:bg-white/15" title={playing ? "Pause all" : "Play all together"}>
        {playing ? <Pause size={15} /> : <Play size={15} />}
      </button>
      <button onClick={restart} className="rounded-md p-1.5 hover:bg-white/15" title="Restart all from 0">
        <RotateCcw size={14} />
      </button>
      <input
        type="range"
        min={0}
        max={dur || 1}
        step={0.05}
        value={Math.min(t, dur || 1)}
        onPointerDown={() => (scrubbing.current = true)}
        onPointerUp={() => (scrubbing.current = false)}
        onChange={(e) => seek(Number(e.target.value))}
        className="w-40 accent-[#8b6cff] sm:w-64"
        aria-label="Scrub all videos"
      />
      <span className="w-20 text-center font-mono tabular-nums">
        {t.toFixed(1)} / {dur ? dur.toFixed(1) : "–"} s
      </span>
      <button onClick={sound} className="rounded-md p-1.5 hover:bg-white/15" title={muted ? "Sound on (all clips)" : "Mute all"}>
        {muted ? <VolumeX size={14} /> : <Volume2 size={14} />}
      </button>
    </div>
  );
}
