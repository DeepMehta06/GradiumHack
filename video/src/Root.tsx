import React from "react";
import { AbsoluteFill, Composition, Series } from "remotion";
import { Engine } from "./engine";
import { BenchScene, InvoiceScene, LiveScene, NotebookScene, Round3Scene, SelfTestScene } from "./footage";
import { ColdOpen, Logo, Problem } from "./intro";
import { End, Results, Stats } from "./outro";
import { C, FPS } from "./theme";
import { Thumbnail } from "./thumbnail";

// Footage scenes last exactly as long as their clip (frames at 30 fps; clips cut by video/cut_clips.sh).
export const SCENES: { C: React.FC; d: number }[] = [
  { C: ColdOpen, d: 180 },
  { C: Logo, d: 135 },
  { C: Problem, d: 240 },
  { C: NotebookScene, d: 343 }, // c1_notebook 11.43 s
  { C: SelfTestScene, d: 240 }, // c2_selftest 8.0 s
  { C: InvoiceScene, d: 528 }, // c3_invoice 17.6 s
  { C: Engine, d: 480 },
  { C: LiveScene, d: 557 }, // c5_live 18.57 s
  { C: BenchScene, d: 240 }, // c4_bench 8.0 s
  { C: Round3Scene, d: 360 }, // c6_round3 12.0 s
  { C: Results, d: 330 },
  { C: Stats, d: 300 },
  { C: End, d: 240 },
];

export const TOTAL = SCENES.reduce((a, b) => a + b.d, 0);

const Main: React.FC = () => (
  <AbsoluteFill style={{ background: C.bg }}>
    <Series>
      {SCENES.map(({ C: Scene, d }, i) => (
        <Series.Sequence key={i} durationInFrames={d}>
          <Scene />
        </Series.Sequence>
      ))}
    </Series>
  </AbsoluteFill>
);

export const Root: React.FC = () => (
  <>
    <Composition id="Main" component={Main} durationInFrames={TOTAL} fps={FPS} width={1920} height={1080} />
    <Composition id="Thumbnail" component={Thumbnail} durationInFrames={1} fps={FPS} width={1280} height={720} />
  </>
);
