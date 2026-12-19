import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame } from "remotion";
import { Bg, Chip, H, Kicker, P, Pop, Slam, SourceTag } from "./ui";
import { C, display, mono, s } from "./theme";

/* Numbers: round 3 (18 Dec, 116 sentences, 152 values) and rounds 2+3 pooled (230 values), from
   hackathon-research/gradium-voice-challenge/20-benchmark-status.md sections 11-12. */

const Bar: React.FC<{ label: string; value: number; color: string; at: number; y: number }> = ({ label, value, color, at, y }) => {
  const frame = useCurrentFrame();
  const p = spring({ frame: frame - s(at), fps: 30, config: { damping: 22, stiffness: 70 } });
  const W = 1100;
  const shown = (value * p).toFixed(1);
  return (
    <div style={{ position: "absolute", left: 150, top: y }}>
      <div style={{ fontFamily: mono, fontSize: 22, color: C.muted, letterSpacing: "0.1em", textTransform: "uppercase", marginBottom: 12 }}>{label}</div>
      <div style={{ display: "flex", alignItems: "center", gap: 30 }}>
        <div style={{ width: W, height: 74, borderRadius: 16, background: "#0f161c", border: `1.5px solid ${C.line}`, overflow: "hidden" }}>
          <div style={{ width: (W * value * p) / 100, height: "100%", background: color, borderRadius: 14, boxShadow: `0 0 40px ${color}55` }} />
        </div>
        <div style={{ fontFamily: display, fontWeight: 800, fontSize: 92, color, minWidth: 300, letterSpacing: "-0.03em" }}>{shown}%</div>
      </div>
    </div>
  );
};

export const Results: React.FC = () => (
  <AbsoluteFill>
    <Bg />
    <div style={{ position: "absolute", left: 150, top: 80 }}>
      <Kicker>Round 3 · 152 fresh values · live</Kicker>
      <H size={66} style={{ marginTop: 12 }}>
        Values heard exactly right
      </H>
    </div>
    <Bar label="Raw Gradium" value={84.2} color={C.red} at={0.6} y={300} />
    <Bar label="With VoxSure" value={98.7} color={C.mint} at={2.0} y={490} />
    <div style={{ position: "absolute", left: 150, top: 720, display: "flex", gap: 18, flexWrap: "wrap", width: 1640 }}>
      <Pop at={4.2}>
        <Chip size={30} color={C.bg} bg={C.green} style={{ border: "none" }}>
          0 wrong values passed as right
        </Chip>
      </Pop>
      <Pop at={5.2}>
        <Chip size={30}>
          last 2 → <span style={{ color: C.amber }}>flagged for a human</span>
        </Chip>
      </Pop>
      <Pop at={6.2}>
        <Chip size={30}>+14 pts · 95% CI +8 to +22</Chip>
      </Pop>
      <Pop at={7.0}>
        <Chip size={30}>rounds 2+3: 82.2% → 98.7% (230 values)</Chip>
      </Pop>
    </div>
    <Pop at={7.8}>
      <P size={21} style={{ position: "absolute", left: 150, top: 880, width: 1600 }}>
        Verifier-estimated from Gradium STT transcripts, not a human listening test. Sentences from gradium/tts-hard-sentences-202610 and
        DograhAI-hq/tts-verbalization-audio, chosen before the code was frozen.
      </P>
    </Pop>
    <div style={{ position: "absolute", right: 70, top: 86 }}>
      <SourceTag kind="anim" text="chart of the live round-3 results" />
    </div>
  </AbsoluteFill>
);

const STATS = [
  { n: 205, label: "automated tests", pre: "", suf: "" },
  { n: 60215, label: "injected mistakes. 0 certified as correct", pre: "", suf: "" },
  { n: 230, label: "fresh values in frozen live rounds", pre: "", suf: "" },
  { n: 0, label: "pre-recorded audio clips", pre: "", suf: "" },
];

export const Stats: React.FC = () => {
  const frame = useCurrentFrame();
  return (
    <AbsoluteFill>
      <Bg />
      <div style={{ position: "absolute", left: 150, top: 90 }}>
        <Kicker>Engineering, not AI slop</Kicker>
        <H size={66} style={{ marginTop: 12 }}>Built like it ships to a bank.</H>
      </div>
      <div style={{ position: "absolute", left: 150, top: 300, display: "grid", gridTemplateColumns: "1fr 1fr", columnGap: 80, rowGap: 46, width: 1640 }}>
        {STATS.map((st, i) => {
          const p = spring({ frame: frame - s(0.4 + i * 0.45), fps: 30, config: { damping: 14, stiffness: 80 } });
          const val = Math.round(interpolate(p, [0, 1], [0, st.n]));
          return (
            <div key={st.label} style={{ display: "flex", alignItems: "baseline", gap: 26, opacity: Math.min(1, p * 1.5) }}>
              <div style={{ fontFamily: display, fontWeight: 800, fontSize: 104, color: i === 1 ? C.mint : C.text, minWidth: 360, letterSpacing: "-0.04em" }}>
                {val.toLocaleString("en-US")}
              </div>
              <div style={{ fontFamily: display, fontSize: 30, color: C.muted, maxWidth: 380 }}>{st.label}</div>
            </div>
          );
        })}
      </div>
      <div style={{ position: "absolute", left: 150, bottom: 110, display: "flex", gap: 14, flexWrap: "wrap", width: 1640 }}>
        {["Answer-blind parser", "Pre-registered test sets", "Field-aware alignment", "Budget guard + ledger", "Fork-isolated live runner", "STT faults → human review"].map(
          (t, i) => (
            <Pop key={t} at={2.6 + i * 0.28}>
              <Chip size={24}>{t}</Chip>
            </Pop>
          ),
        )}
      </div>
    </AbsoluteFill>
  );
};

export const End: React.FC = () => {
  const frame = useCurrentFrame();
  const fade = interpolate(frame, [s(6.6), s(8)], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  return (
    <AbsoluteFill style={{ opacity: fade }}>
      <Bg glow={1.5} />
      <AbsoluteFill style={{ justifyContent: "center", alignItems: "center", gap: 14 }}>
        <Slam at={0.2} size={116}>Every number spoken right.</Slam>
        <Slam at={0.8} size={116} color={C.mint}>
          Or flagged.
        </Slam>
        <Pop at={1.8}>
          <div style={{ display: "flex", alignItems: "center", gap: 20, marginTop: 46 }}>
            <div style={{ width: 54, height: 54, borderRadius: 15, background: `linear-gradient(140deg, ${C.mint}, #19a88f)`, display: "grid", placeItems: "center" }}>
              <svg width={34} height={34} viewBox="0 0 150 150">
                <path d="M40 78 L66 103 L112 50" fill="none" stroke={C.bg} strokeWidth={18} strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </div>
            <div style={{ fontFamily: display, fontWeight: 800, fontSize: 68, color: C.text }}>
              Vox<span style={{ color: C.mint }}>Sure</span>
            </div>
          </div>
        </Pop>
        <Pop at={2.4}>
          <P size={30} style={{ color: C.text, textAlign: "center" }}>
            Team ConsoleLog · Harsh Patil · Deep Mehta · Aayush Kolte
          </P>
        </Pop>
        <Pop at={2.9}>
          <P size={25} style={{ textAlign: "center" }}>
            Built on Gradium TTS + STT · TensorTonic × Gradium Voice Challenge
          </P>
        </Pop>
        <Pop at={3.4}>
          <div style={{ fontFamily: mono, fontSize: 30, color: C.mintSoft, marginTop: 10 }}>github.com/DeepMehta06/VoxSure</div>
        </Pop>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
