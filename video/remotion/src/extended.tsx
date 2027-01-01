/*
 * HIPPARCHUS · extended scientific film (80.8 s, 1920x1080, 30 fps). Same parts as the 29.4 s
 * film (src/hipparchus.tsx), but every Manim scene plays in full and the method is shown step by
 * step: wavelength compatibility, WCS, aperture and PSF photometry, the real app, uncertainty,
 * robustness, refusal, the compatibility graph, the Kleopatra check and the simulated Planet X idea.
 * Render: ./scripts/build_cut.sh extended   (captions: src/captions_extended.ts)
 * v1.0: shots m12, m04, m05, m09 were replaced at equal length by M19, M18, M16, M17 (all EXPERIMENTAL or SIMULATED, labelled in the clips).
 * Later: the M18 shot was replaced at equal length (183 frames) by M20, the proper motion of Barnard's Star against Gaia DR3 (EXPERIMENTAL).
 * Timeline generated from the clip lengths; each scene overlaps the next by 10 frames.
 * Opening slot (v1.2): the first 3.5 s (SLOT_FRAMES) are reserved for an OPTIONAL ILLUSTRATION and are filled for now with the app's hero and the title. Any
 * illustration placed there must carry "AI-generated illustration" (see ../credits.txt). The slot was paid for by cutting the held last frames of the m16 and m17
 * shots (84 and 21 frames), so the total duration is unchanged.
 * Ambient cut times (s): 3.5 9.3 15.3 21.1 27.1 32.8 40.5 48.1 52.4 59.2 64.9 71.3 77.4
 */
import React from "react";
import { AbsoluteFill, Audio, Freeze, Sequence, staticFile, useCurrentFrame } from "remotion";
import { Captions, SceneFade } from "./ui";
import { SceneAction, SceneIdentity, SceneManim, SceneSlot } from "./scenes";
import { CUES_EXTENDED } from "./captions_extended";

export const EXTENDED_DURATION = 2424;
export const SLOT_FRAMES = 105; // 3.5 s, reserved for an optional illustration (filled with the hero + title)
const OVERLAP = 10;

// The v1.0 clips are shorter than the shots they replace, so after the clip ends we hold its last
// frame (which carries the EXPERIMENTAL / SIMULATED label and the source line) for the rest of the shot.
const Held: React.FC<{ clipFrames: number; children: React.ReactNode }> = ({ clipFrames, children }) => {
  const f = useCurrentFrame();
  return <Freeze frame={Math.min(f, clipFrames - 2)}>{children}</Freeze>;
};

export const Extended: React.FC = () => (
  <AbsoluteFill style={{ background: "#000" }}>
    <Sequence name="SLOT optional illustration (3.5 s, filled with hero + title)" from={0} durationInFrames={SLOT_FRAMES + OVERLAP}>
      <SceneFade inF={1}><SceneSlot /></SceneFade>
    </Sequence>
    <Sequence name="m11" from={105} durationInFrames={183}>
      <SceneFade><SceneManim src="manim/m11_change_real.mp4" headline="TWO REAL SPHEREx IMAGES, ONE YEAR APART" /></SceneFade>
    </Sequence>
    <Sequence name="m02" from={278} durationInFrames={192}>
      <SceneFade><SceneManim src="manim/m02_filters.mp4" headline="A DIFFERENT WAVELENGTH CAN FAKE A CHANGE" /></SceneFade>
    </Sequence>
    <Sequence name="m19" from={460} durationInFrames={183}>
      <SceneFade><Held clipFrames={162}><SceneManim src="manim/m19_registration_diagnostic.mp4" headline="HOW FAR APART DO TWO EPOCHS SIT?" note="experimental" /></Held></SceneFade>
    </Sequence>
    <Sequence name="m03" from={633} durationInFrames={189}>
      <SceneFade><SceneManim src="manim/m03_aperture.mp4" headline="MEASURING THE STAR" /></SceneFade>
    </Sequence>
    <Sequence name="m20" from={812} durationInFrames={183}>
      <SceneFade><Held clipFrames={162}><SceneManim src="manim/m20_proper_motion.mp4" headline="DOES IT MOVE THE WAY GAIA SAYS?" note="experimental" /></Held></SceneFade>
    </Sequence>
    <Sequence name="app" from={985} durationInFrames={240}>
      <SceneFade><SceneAction lens={[45, 90, 60, 45]} /></SceneFade>
    </Sequence>
    <Sequence name="m13" from={1215} durationInFrames={237}>
      <SceneFade><SceneManim src="manim/m13_uncertainty.mp4" headline="IS IT BIGGER THAN THE ERRORS?" /></SceneFade>
    </Sequence>
    <Sequence name="m16" from={1442} durationInFrames={141}>
      <SceneFade><SceneManim src="manim/m16_eps_ind_bayes.mp4" headline="DOES THE MOTION EXPLAIN THE POSITIONS?" note="experimental" /></SceneFade>
    </Sequence>
    <Sequence name="m14" from={1573} durationInFrames={213}>
      <SceneFade><SceneManim src="manim/m14_barnard_refusal.mp4" headline="WHEN THE DATA CANNOT ANSWER, WE SAY SO" /></SceneFade>
    </Sequence>
    <Sequence name="m17" from={1776} durationInFrames={180}>
      <SceneFade><Held clipFrames={162}><SceneManim src="manim/m17_injection_recovery.mp4" headline="HOW FAINT CAN THE APERTURE STILL SEE?" tag="SIMULATED INJECTION TEST" /></Held></SceneFade>
    </Sequence>
    <Sequence name="m06" from={1946} durationInFrames={204}>
      <SceneFade><SceneManim src="manim/m06_kleopatra.mp4" headline="FROM CHANGING STARS TO MOVING WORLDS" tag="KNOWN ASTEROID, NOT PLANET X" /></SceneFade>
    </Sequence>
    <Sequence name="m07" from={2140} durationInFrames={192}>
      <SceneFade><SceneManim src="manim/m07_shift_stack.mp4" headline="THE PLANET X IDEA" /></SceneFade>
    </Sequence>
    <Sequence name="identity" from={2322} durationInFrames={102}>
      <SceneFade outF={1}><SceneIdentity /></SceneFade>
    </Sequence>
    <Captions cues={CUES_EXTENDED} />
    <Audio src={staticFile("audio/ambient_extended.wav")} />
  </AbsoluteFill>
);
