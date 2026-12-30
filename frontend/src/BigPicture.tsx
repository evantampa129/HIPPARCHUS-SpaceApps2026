import { useEffect, useMemo, useRef, useState } from "react";
import { SOURCE, WORDS } from "./journeyText";

// Written mostly by an AI coding assistant (Anthropic Claude).
// "The big picture": every stored image pair of three stars is one dot (backend/scripts/make_bigpicture.py, from the stored evidence).
// Display only: nothing is compared here. "Can't be compared" does not mean "false".

export interface BigData {
  causes: string[]; counts: Record<string, number>; total: number;
  stars: { id: string; name: string; epochs: [string, string, number | null][]; pairs: [number, number, number][] }[];
}

const file = (name: string) => `${import.meta.env.BASE_URL}bigpicture/${name}`;
const reducedMotion = () => typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

export default function BigPicture() {
  const [data, setData] = useState<BigData | null>(null);
  const [removed, setRemoved] = useState(0);          // how many causes have been taken away
  const [target, setTarget] = useState(0);
  const [picked, setPicked] = useState<number | null>(null);
  const [width, setWidth] = useState(0);
  const box = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const w = WORDS.big;

  useEffect(() => {
    const ac = new AbortController();
    fetch(file("data.json"), { signal: ac.signal }).then((r) => (r.ok ? r.json() : Promise.reject(new Error()))).then(setData).catch(() => { /* the heading stays */ });
    return () => ac.abort();
  }, []);
  const dots = useMemo(() => (data?.stars ?? []).flatMap((s, star) => s.pairs.map(([i, j, c]) => ({ star, i, j, c }))), [data]);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const measure = () => setWidth(el.clientWidth);
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, [data]);
  // One cause after another leaves; at once when the visitor asked for less motion.
  useEffect(() => {
    if (removed >= target) return;
    const t = window.setTimeout(() => setRemoved((v) => (reducedMotion() ? target : v + 1)), reducedMotion() ? 0 : 700);
    return () => window.clearTimeout(t);
  }, [removed, target]);

  const cell = width >= 600 ? 7 : 4.5;
  const cols = Math.max(1, Math.floor(width / cell));
  const height = Math.ceil(dots.length / cols) * cell;
  useEffect(() => {
    const el = canvas.current;
    const g = el?.getContext("2d");
    if (!el || !g || !width) return;
    const ratio = window.devicePixelRatio || 1;
    el.width = Math.round(width * ratio); el.height = Math.round(height * ratio);
    g.setTransform(ratio, 0, 0, ratio, 0, 0);
    g.clearRect(0, 0, width, height);
    const css = getComputedStyle(el);
    const colour = css.color;
    const kept = css.getPropertyValue("--ok").trim() || colour;
    dots.forEach((d, n) => {
      if (d.c > 0 && d.c <= removed) return;
      const x = (n % cols) * cell, y = Math.floor(n / cols) * cell;
      g.fillStyle = d.c === 0 && removed > 0 ? kept : colour;
      g.beginPath();
      g.arc(x + cell / 2, y + cell / 2, d.c === 0 && removed > 0 ? cell * 0.48 : cell * 0.34, 0, 2 * Math.PI);
      g.fill();
    });
    if (picked !== null) {
      g.strokeStyle = colour; g.lineWidth = 1.5;
      g.beginPath();
      g.arc((picked % cols) * cell + cell / 2, Math.floor(picked / cols) * cell + cell / 2, cell, 0, 2 * Math.PI);
      g.stroke();
    }
  }, [dots, removed, picked, width, height, cols, cell]);

  if (!data) return <div ref={box} />;
  const steps = data.causes.length - 1;
  // The arrows step through the dots still on screen, so the ring is never drawn around one that was taken away.
  const shown = (n: number) => dots[n].c === 0 || dots[n].c > removed;
  const move = (by: number) => setPicked((p) => {
    for (let n = p === null ? 0 : p + by; n >= 0 && n < dots.length; n += by) if (shown(n)) return n;
    return p;
  });
  const keys = (e: React.KeyboardEvent) => {
    const by: Record<string, number> = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -cols, ArrowDown: cols };
    if (by[e.key] === undefined) return;
    e.preventDefault(); move(by[e.key]);
  };
  const click = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    const n = Math.floor((e.clientY - r.top) / cell) * cols + Math.min(cols - 1, Math.floor((e.clientX - r.left) / cell));
    if (n >= 0 && n < dots.length) setPicked(n);
  };
  const d = picked === null ? null : dots[picked];
  const star = d && data.stars[d.star];
  return (
    <div ref={box} className="bigpicture" data-testid="bigpicture">
      <p data-testid="big-lead">{removed === 0 ? w.lead : w.left(data.counts.kept)}</p>
      <p><button type="button" className="btn primary" data-testid="big-remove" onClick={() => { if (target === 0) setTarget(steps); else { setTarget(0); setRemoved(0); } }}>{target === 0 ? w.remove : w.back}</button></p>
      <canvas ref={canvas} data-testid="big-dots" role="img" tabIndex={0} aria-label={w.alt(data.total, data.counts.kept)} style={{ width: "100%", height }} onClick={click} onKeyDown={keys} data-removed={removed} />
      <p className="journey-answers">
        <button type="button" className="btn" data-testid="big-prev" aria-label={w.prev} onClick={() => move(-1)}>◀</button>
        <button type="button" className="btn" data-testid="big-next" aria-label={w.next} onClick={() => move(1)}>▶</button>
      </p>
      {d && star && (
        <div data-testid="big-pair" role="status">
          <p><b>{star.name}</b> · {w.causes[data.causes[d.c]]}</p>
          <div className="fooled-pictures">
            {[d.i, d.j].map((n) => {
              const [obs, date, um] = star.epochs[n];
              return <figure key={obs}><img src={file(`${obs}_${star.id}.png`)} width={320} height={320} alt={`${star.name}, ${date}`} /><figcaption>{SOURCE} · {date}{um === null ? "" : ` · ${um} µm`}</figcaption></figure>;
            })}
          </div>
          <p><a className="linkish" href={`?star=${star.id}`}>{WORDS.why.evidence}</a></p>
        </div>
      )}
      {removed > 0 && <p data-testid="big-bright">{w.bright}</p>}
      <p className="hint">{w.notFalse}</p>
      <details className="journey-numbers" data-testid="big-numbers">
        <summary>{w.numbers}</summary>
        <table data-testid="big-table">
          <caption>{w.caption(data.stars.map((s) => s.name).join(", "))}</caption>
          <tbody>
            {data.causes.map((c) => <tr key={c}><th scope="row">{w.causes[c]}</th><td className="mono" data-testid={`big-count-${c}`}>{data.counts[c]}</td></tr>)}
            <tr><th scope="row">{w.all}</th><td className="mono" data-testid="big-count-all">{data.total}</td></tr>
          </tbody>
        </table>
        <p className="hint" data-testid="big-once">{w.once}</p>
      </details>
    </div>
  );
}
