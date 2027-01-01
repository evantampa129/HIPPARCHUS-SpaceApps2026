import React from "react";
import { Composition } from "remotion";
import { DURATION, FPS, Hipparchus } from "./hipparchus";
import { EXTENDED_DURATION, Extended } from "./extended";
import { VERTICAL_DURATION, Vertical } from "./vertical";
import { MOVED_DURATION, Moved } from "./moved";

export const RemotionRoot: React.FC = () => (
  <>
  <Composition id="Hipparchus" component={Hipparchus} durationInFrames={DURATION} fps={FPS} width={1920} height={1080} />
  {/* 80.8 s scientific cut and 18 s vertical cut: same scenes, same numbers, no frontier image */}
  <Composition id="Extended" component={Extended} durationInFrames={EXTENDED_DURATION} fps={FPS} width={1920} height={1080} />
  <Composition id="Vertical" component={Vertical} durationInFrames={VERTICAL_DURATION} fps={FPS} width={1080} height={1920} />
  <Composition id="Moved" component={Moved} durationInFrames={MOVED_DURATION} fps={FPS} width={1920} height={1080} />
  </>
);
