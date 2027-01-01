// The 30-second film "See what moved" (1920x1080, 30 fps), in the look of the 29-second original: the same colours, Inter,
// star field, headlines, cross-fades, end card and synthesised ambient bed. The star pictures are the real ones the app serves.
// Written by an AI coding assistant (Anthropic Claude). Build: ./scripts/build.sh moved
import React from "react";
import { AbsoluteFill, Audio, Img, Sequence, interpolate, staticFile, useCurrentFrame } from "remotion";
import { Captions, C, FONT, Headline, SceneFade, Tag, ramp } from "./ui";
import { Stars } from "./scenes";
import { CUES } from "./captions_moved";
import barnard from "../../../frontend/public/motion/barnard.json";
import eps from "../../../frontend/public/motion/eps_indi_b.json";
import kapteyn from "../../../frontend/public/motion/kapteyn.json";
import found from "../../../frontend/src/found.json";
import pairA from "../../../frontend/public/fooled/refused_a.png";
import pairB from "../../../frontend/public/fooled/refused_b.png";
import pairDiff from "../../../frontend/public/fooled/refused_diff.png";

export const MOVED_DURATION = 900; // 30 s
const OVERLAP = 10;
const T = { star: 0, real: 300, measured: 510, anywhere: 660, identity: 780 };
const len = (a: number, b: number) => b - a + OVERLAP;
const LINK = "evantampa129.github.io/HIPPARCHUS-SpaceApps2026";
type Film = { frames: { date: string; telescope: string; image: string; at?: { x: number; y: number } }[] };

const Space: React.FC<{ seed: string; children?: React.ReactNode; stars?: boolean }> = ({ seed, children, stars = true }) => (
  <AbsoluteFill style={{ background: "#000" }}>
    {stars && <Stars n={220} seed={seed} />}
    {children}
  </AbsoluteFill>
);
const text: React.CSSProperties = { position: "absolute", fontFamily: FONT, color: C.fg };

// A real picture that fills the frame (square pictures, 1920 wide); `y` is the height of the picture, in percent, that the camera looks at.
const Sky: React.FC<{ src: string; zoom: number; x?: number; y?: number; opacity?: number; children?: React.ReactNode }> = ({ src, zoom, x = 50, y = 50, opacity = 1, children }) => {
  const s = 1920 * zoom;
  const left = Math.min(0, Math.max(1920 - s, 960 - (x / 100) * s));
  const top = Math.min(0, Math.max(1080 - s, 540 - (y / 100) * s));
  return (
    <div style={{ position: "absolute", left, top, width: s, height: s, opacity }}>
      <Img src={src} style={{ width: s, height: s }} />
      {children}
    </div>
  );
};

// 0-10 s: one star through 76 years, the camera following it.
const OneStar: React.FC = () => {
  const f = useCurrentFrame();
  const frames = (barnard as Film).frames;
  const n = frames.length;
  const pos = interpolate(f, [20, 285], [0, n - 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const i = Math.floor(pos), next = Math.min(i + 1, n - 1), mix = ramp(pos - i, 0.65, 1);
  const a = frames[i].at!, b = frames[next].at!;
  const at = { x: a.x + (b.x - a.x) * mix, y: a.y + (b.y - a.y) * mix };
  const shown = mix > 0.5 ? frames[next] : frames[i];
  const zoom = interpolate(f, [0, 300], [1, 1.12]);
  const mark = (
    <svg viewBox="0 0 100 100" style={{ position: "absolute", inset: 0, width: "100%", height: "100%" }}>
      <polyline points={[...frames.slice(0, i + 1).map((k) => `${k.at!.x},${k.at!.y}`), `${at.x},${at.y}`].join(" ")} fill="none" stroke={C.warm} strokeWidth={0.18} />
      <circle cx={shown.at!.x} cy={shown.at!.y} r={2.4} fill="none" stroke={C.warm} strokeWidth={0.28} />
    </svg>
  );
  return (
    <AbsoluteFill style={{ background: "#000" }}>
      <Sky src={frames[i].image} zoom={zoom} y={at.y} />
      {mix > 0 && <Sky src={frames[next].image} zoom={zoom} y={at.y} opacity={mix} />}
      <Sky src={"data:image/gif;base64,R0lGODlhAQABAIAAAP///wAAACH5BAEAAAAALAAAAAABAAEAAAICRAEAOw=="} zoom={zoom} y={at.y} opacity={1}>{mark}</Sky>
      <AbsoluteFill style={{ background: "linear-gradient(rgba(0,0,0,0.85), rgba(0,0,0,0) 24%)" }} />
      <Headline text="76 YEARS. ONE STAR." at={6} top={54} size={70} />
      <div style={{ ...text, right: 80, bottom: 150, fontSize: 190, fontWeight: 700, textShadow: "0 4px 30px #000" }}>{shown.date.slice(0, 4)}</div>
      <Tag style={{ left: 80, bottom: 176 }} color={C.fg}>{shown.telescope}</Tag>
    </AbsoluteFill>
  );
};

// 10-17 s: two pictures, their difference, and the answer with its cause.
const Panel: React.FC<{ src: string; left: number; label: string; opacity: number; zoom: number }> = ({ src, left, label, opacity, zoom }) => (
  <div style={{ position: "absolute", left, top: 230, width: 560, opacity }}>
    <div style={{ width: 560, height: 560, overflow: "hidden", border: `1px solid ${C.line}` }}>
      <Img src={src} style={{ width: 560, height: 560, transform: `scale(${zoom})`, imageRendering: "pixelated" }} />
    </div>
    <div style={{ ...text, position: "static", textAlign: "center", fontSize: 28, fontWeight: 500, color: C.muted, marginTop: 14 }}>{label}</div>
  </div>
);
const IsItReal: React.FC = () => {
  const f = useCurrentFrame();
  const zoom = interpolate(f, [0, 220], [1, 1.14]);
  const no = ramp(f, 112, 128);
  return (
    <Space seed="r1">
      <Headline text="IS IT REAL?" at={4} top={70} size={76} />
      <Panel src={pairA} left={80} label="SPHEREx · 0.819 µm" opacity={ramp(f, 8, 22)} zoom={zoom} />
      <Panel src={pairB} left={680} label="SPHEREx · 0.838 µm" opacity={ramp(f, 24, 38)} zoom={zoom} />
      <Panel src={pairDiff} left={1280} label="Second minus first" opacity={ramp(f, 55, 70)} zoom={zoom} />
      <div style={{ ...text, left: 0, right: 0, top: 850, textAlign: "center", fontSize: 72, fontWeight: 700, color: C.red, opacity: no, transform: `scale(${0.96 + 0.04 * no})` }}>
        NO. <span style={{ color: C.fg, fontWeight: 600, fontSize: 52 }}>Two different infrared colours.</span>
      </div>
    </Space>
  );
};

// 17-22 s: our number beside Gaia's, and the line of the measured places.
const Measured: React.FC = () => {
  const f = useCurrentFrame();
  const p = found.study.points, last = p[p.length - 1];
  const X = (year: number) => 260 + ((year - 1950) / (2027 - 1950)) * 1400;
  const Y = (moved: number) => 830 - (moved / (last.moved * 1.05)) * 310;
  const drawn = ramp(f, 12, 100);
  const ours = found.stars[1];
  return (
    <Space seed="m1">
      <Headline text="WE MEASURED IT." at={2} top={60} size={76} />
      <div style={{ ...text, left: 0, right: 0, top: 190, textAlign: "center", fontSize: 118, fontWeight: 700, opacity: ramp(f, 10, 26) }}>{ours.ours} <span style={{ fontSize: 52, color: C.muted }}>″/year</span></div>
      <div style={{ ...text, left: 0, right: 0, top: 350, textAlign: "center", fontSize: 48, fontWeight: 500, color: C.acc, opacity: ramp(f, 40, 56) }}>ESA Gaia DR3: {ours.published} ″/year</div>
      <Tag color={C.warm} style={{ right: 90, top: 210 }}>experimental</Tag>
      <svg width={1920} height={1080} style={{ position: "absolute" }}>
        <line x1={250} y1={840} x2={1670} y2={840} stroke={C.line} strokeWidth={2} />
        <line x1={X(p[0].year)} y1={Y(0)} x2={X(p[0].year) + (X(last.year) - X(p[0].year)) * drawn} y2={Y(0) + (Y(last.moved) - Y(0)) * drawn} stroke={C.acc} strokeWidth={4} />
        {p.map((q, i) => (X(q.year) - X(p[0].year) <= (X(last.year) - X(p[0].year)) * drawn + 1 ? <circle key={i} cx={X(q.year)} cy={Y(q.moved)} r={9} fill={C.warm} /> : null))}
        {[1950, 1970, 1990, 2010, 2026].map((y) => <text key={y} x={X(y)} y={880} textAnchor="middle" fill={C.muted} fontFamily="Inter" fontSize={26}>{y}</text>)}
        <text x={260} y={545} fill={C.muted} fontFamily="Inter" fontSize={26}>arcseconds moved north, measured on real pictures</text>
      </svg>
    </Space>
  );
};

// 22-26 s: three more stars, then the app itself.
const Quick: React.FC<{ frames: { src: string; label: string }[]; title: string; note?: string }> = ({ frames, title, note }) => {
  const f = useCurrentFrame();
  const i = Math.min(frames.length - 1, Math.floor((f / 30) * frames.length));
  return (
    <AbsoluteFill style={{ background: "#000" }}>
      <Sky src={frames[i].src} zoom={1.25 + f * 0.003} />
      <div style={{ ...text, left: 80, bottom: 150, fontSize: 72, fontWeight: 700, textShadow: "0 3px 24px #000" }}>{title}</div>
      {note && <Tag color={C.warm} style={{ right: 80, bottom: 176 }}>{note}</Tag>}
    </AbsoluteFill>
  );
};
// A star with wide spikes: the whole picture is shown between the headline and the caption, with no words on it.
const Whole: React.FC<{ frames: { src: string }[]; title: string }> = ({ frames, title }) => {
  const f = useCurrentFrame();
  const i = Math.min(frames.length - 1, Math.floor((f / 30) * frames.length));
  return (
    <AbsoluteFill style={{ background: "#000" }}>
      <Img src={frames[i].src} style={{ position: "absolute", left: 570, top: 160, width: 780, height: 780 }} />
      <div style={{ ...text, left: 60, top: 505, width: 470, textAlign: "right", fontSize: 60, fontWeight: 700 }}>{title}</div>
    </AbsoluteFill>
  );
};
const pick = (film: Film, n: number) => Array.from({ length: n }, (_, i) => film.frames[Math.round((i * (film.frames.length - 1)) / (n - 1))]).map((k) => ({ src: k.image, label: k.date }));
const Anywhere: React.FC = () => {
  const f = useCurrentFrame();
  return (
    <AbsoluteFill style={{ background: "#000" }}>
      <Sequence durationInFrames={24}><Quick frames={pick(eps as Film, 4)} title="Epsilon Indi B" /></Sequence>
      <Sequence from={48} durationInFrames={24}><Quick frames={["rw_aur_a", "rw_aur_b", "rw_aur_a", "rw_aur_b"].map((k) => ({ src: staticFile(`img/${k}.png`), label: k }))} title="RW Aurigae" note="likely, not confirmed" /></Sequence>
      <Sequence from={72}>
        <Space seed="a1">
          <div style={{ position: "absolute", left: 0, right: 0, top: 170, display: "flex", justifyContent: "center", transform: `scale(${1 + Math.max(0, f - 72) * 0.001})` }}>
            <Img src={staticFile("moved/app.png")} style={{ maxWidth: 1600, maxHeight: 730, border: `1px solid ${C.line}` }} />
          </div>
        </Space>
      </Sequence>
      <AbsoluteFill style={{ background: "linear-gradient(rgba(0,0,0,0.85), rgba(0,0,0,0) 24%)" }} />
      <Sequence from={24} durationInFrames={24}><Whole frames={pick(kapteyn as Film, 4)} title="Kapteyn’s Star" /></Sequence>
      <Headline text="ANY PLACE IN THE SKY." at={2} top={54} size={70} />
    </AbsoluteFill>
  );
};

// 26-30 s: the end card of the original, with the new line, the link and "Not NASA".
const Identity: React.FC = () => {
  const f = useCurrentFrame();
  const a = ramp(f, 0, 14), b = ramp(f, 12, 26), out = 1 - ramp(f, 108, 120);
  const line: React.CSSProperties = { ...text, left: 0, right: 0, textAlign: "center", letterSpacing: "0.04em" };
  return (
    <AbsoluteFill style={{ background: "#000", opacity: out }}>
      <Img src={staticFile("brand/hipparchus_mark_light_watermarked.png")} style={{ position: "absolute", left: 640, top: 50, width: 320, opacity: a }} />
      <Img src={staticFile("brand/hipparchus_wordmark_light.png")} style={{ position: "absolute", left: 1000, top: 125, width: 300, opacity: a }} />
      <div style={{ ...line, top: 330, fontSize: 46, fontWeight: 600, opacity: a }}>See what moved. Learn whether to believe it.</div>
      <Img src={staticFile("brand/aethenova_wordmark_light.png")} style={{ position: "absolute", left: 660, top: 450, width: 600, opacity: b }} />
      <div style={{ ...line, top: 705, fontSize: 40, fontWeight: 600, color: C.acc, opacity: b }}>{LINK}</div>
      <div style={{ ...line, top: 762, fontSize: 46, fontWeight: 700, opacity: b }}>Not NASA.</div>
      <div style={{ ...line, top: 830, fontSize: 22, color: C.muted, opacity: b }}>A student project, not endorsed by NASA. The symbol is AI-generated (watermarked).</div>
    </AbsoluteFill>
  );
};

export const Moved: React.FC = () => (
  <AbsoluteFill style={{ background: "#000" }}>
    <Sequence name="76 years" from={T.star} durationInFrames={len(T.star, T.real)}><SceneFade inF={1}><OneStar /></SceneFade></Sequence>
    <Sequence name="Is it real" from={T.real} durationInFrames={len(T.real, T.measured)}><SceneFade><IsItReal /></SceneFade></Sequence>
    <Sequence name="We measured it" from={T.measured} durationInFrames={len(T.measured, T.anywhere)}><SceneFade><Measured /></SceneFade></Sequence>
    <Sequence name="Any place" from={T.anywhere} durationInFrames={len(T.anywhere, T.identity)}><SceneFade><Anywhere /></SceneFade></Sequence>
    <Sequence name="Identity" from={T.identity} durationInFrames={MOVED_DURATION - T.identity}><SceneFade outF={1}><Identity /></SceneFade></Sequence>
    <Captions cues={CUES} />
    <Audio src={staticFile("audio/ambient_moved.wav")} />
  </AbsoluteFill>
);
