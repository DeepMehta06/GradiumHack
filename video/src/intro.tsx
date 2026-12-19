import React from "react";
import { AbsoluteFill, interpolate, random, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { Bg, H, Kicker, P, Pop, Slam, SourceTag } from "./ui";
import { C, display, mono, s } from "./theme";

/** A live-looking voice waveform. */
const Wave: React.FC<{ width: number; height: number; color?: string; amp?: number; bars?: number; seed?: string }> = ({
  width,
  height,
  color = C.mint,
  amp = 1,
  bars = 64,
  seed = "w",
}) => {
  const frame = useCurrentFrame();
  return (
    <div style={{ width, height, display: "flex", alignItems: "center", gap: width / bars / 3 }}>
      {Array.from({ length: bars }).map((_, i) => {
        const base = 0.25 + 0.75 * random(`${seed}${i}`);
        const v = (0.35 + 0.65 * Math.abs(Math.sin(frame / 5 + i * 0.55 + random(`${seed}p${i}`) * 6))) * base * amp;
        return <div key={i} style={{ flex: 1, height: Math.max(4, v * height), borderRadius: 99, background: color, opacity: 0.9 }} />;
      })}
    </div>
  );
};

/* Real pairs from today's live run (raw arm): written → what Gradium STT wrote back. */
const PAIRS = [
  { said: "10:30", heard: "10.30", what: "time" },
  { said: "21.5487° N", heard: "21.5,487 degrees N", what: "coordinate" },
  { said: "148 − 10 = 138", heard: "148, 10 equals 138", what: "equation" },
];

/** 0–6 s: three numbers go in, three come back wrong. */
export const ColdOpen: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const freeze = s(3.7);
  const dim = interpolate(frame, [freeze, freeze + 10], [1, 0.14], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  return (
    <AbsoluteFill style={{ overflow: "hidden" }}>
      <Bg />
      <AbsoluteFill style={{ opacity: dim }}>
        <div style={{ position: "absolute", left: 160, right: 160, top: 110, display: "flex", justifyContent: "center" }}>
          <Wave width={1600} height={120} amp={frame < freeze ? 1 : 0.2} bars={90} />
        </div>
        <div style={{ position: "absolute", left: 160, right: 160, top: 300, display: "flex", flexDirection: "column", gap: 34 }}>
          {PAIRS.map((p, i) => {
            const a = spring({ frame: frame - s(0.25 + i * 0.85), fps, config: { damping: 14 } });
            const b = spring({ frame: frame - s(0.75 + i * 0.85), fps, config: { damping: 12 } });
            return (
              <div key={p.what} style={{ display: "flex", alignItems: "center", gap: 40, opacity: a, transform: `translateX(${(1 - a) * -80}px)` }}>
                <div style={{ width: 200, fontFamily: mono, fontSize: 22, color: C.muted, letterSpacing: "0.12em", textTransform: "uppercase" }}>{p.what}</div>
                <div style={{ fontFamily: mono, fontWeight: 700, fontSize: 64, color: C.text, minWidth: 560 }}>{p.said}</div>
                <div style={{ fontFamily: mono, fontSize: 44, color: C.muted }}>→</div>
                <div
                  style={{
                    fontFamily: mono,
                    fontWeight: 700,
                    fontSize: 54,
                    color: C.red,
                    opacity: b,
                    transform: `scale(${interpolate(b, [0, 1], [1.4, 1])})`,
                    textDecoration: "line-through",
                    textDecorationThickness: 4,
                  }}
                >
                  {p.heard}
                </div>
              </div>
            );
          })}
        </div>
      </AbsoluteFill>
      <AbsoluteFill style={{ justifyContent: "center", alignItems: "center", gap: 6 }}>
        <Slam at={3.8} size={150}>1 in 6 hard numbers</Slam>
        <Slam at={4.4} size={150} color={C.red}>
          heard wrong.
        </Slam>
      </AbsoluteFill>
      <div style={{ position: "absolute", left: 60, bottom: 46 }}>
        <SourceTag kind="anim" text={frame < freeze ? "real transcripts · live run today" : "raw Gradium · 41 of 230 values · verifier-estimated"} />
      </div>
    </AbsoluteFill>
  );
};

/** 6–10.5 s: the waveform folds into a check → VoxSure. */
export const Logo: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const fold = spring({ frame, fps, config: { damping: 15, stiffness: 90 } });
  const tick = spring({ frame: frame - 12, fps, config: { damping: 12 } });
  const letters = "VoxSure".split("");
  return (
    <AbsoluteFill style={{ justifyContent: "center", alignItems: "center" }}>
      <Bg glow={1.6} />
      <div style={{ display: "flex", alignItems: "center", gap: 34 }}>
        <div style={{ position: "relative", width: 150, height: 150 }}>
          <div
            style={{
              position: "absolute",
              inset: 0,
              borderRadius: 40,
              background: `linear-gradient(140deg, ${C.mint}, #19a88f)`,
              transform: `scale(${interpolate(fold, [0, 1], [0.2, 1])}) rotate(${interpolate(fold, [0, 1], [-90, 0])}deg)`,
              boxShadow: `0 0 ${60 * tick}px rgba(46,230,197,0.55)`,
            }}
          />
          <svg width={150} height={150} viewBox="0 0 150 150" style={{ position: "absolute", inset: 0 }}>
            <path
              d="M40 78 L66 103 L112 50"
              fill="none"
              stroke={C.bg}
              strokeWidth={15}
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeDasharray={120}
              strokeDashoffset={120 * (1 - tick)}
            />
          </svg>
        </div>
        <div style={{ display: "flex" }}>
          {letters.map((ch, i) => {
            const p = spring({ frame: frame - 14 - i * 2, fps, config: { damping: 12 } });
            return (
              <span
                key={i}
                style={{
                  fontFamily: display,
                  fontWeight: 800,
                  fontSize: 210,
                  letterSpacing: "-0.045em",
                  color: i >= 3 ? C.mint : C.text,
                  opacity: p,
                  transform: `translateY(${interpolate(p, [0, 1], [90, 0])}px)`,
                  display: "inline-block",
                }}
              >
                {ch}
              </span>
            );
          })}
        </div>
      </div>
      <div style={{ position: "absolute", top: 720 }}>
        <Pop at={1.3}>
          <P size={44} style={{ color: C.text, textAlign: "center" }}>
            Every number spoken right. <span style={{ color: C.mint, fontWeight: 600 }}>Or flagged.</span>
          </P>
        </Pop>
      </div>
      <div style={{ position: "absolute", top: 800 }}>
        <Pop at={2.0}>
          <div style={{ fontFamily: mono, fontSize: 22, color: C.muted, letterSpacing: "0.14em", textTransform: "uppercase" }}>
            closed-loop verification for Gradium TTS + STT
          </div>
        </Pop>
      </div>
    </AbsoluteFill>
  );
};

const DOCS = [
  { k: "Invoice total", v: "₹12,50,000" },
  { k: "Dose", v: "5 mg, twice daily" },
  { k: "Train · seat", v: "2163 · B4 · 37" },
];

/** 10.5–18.5 s: precision documents go out as speech, and nothing checks what arrived. */
export const Problem: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const q = spring({ frame: frame - s(3.4), fps, config: { damping: 10 } });
  return (
    <AbsoluteFill>
      <Bg />
      <div style={{ position: "absolute", left: 130, top: 120 }}>
        <Kicker color={C.muted}>Where voice AI is going</Kicker>
        <H size={68} style={{ marginTop: 14, width: 1200 }}>
          Banks. Clinics. Bookings. <span style={{ color: C.mint }}>Numbers that matter.</span>
        </H>
      </div>
      <div style={{ position: "absolute", left: 130, top: 360, display: "flex", flexDirection: "column", gap: 26 }}>
        {DOCS.map((d, i) => (
          <Pop key={d.k} at={0.6 + i * 0.45} from="left">
            <div style={{ width: 560, padding: "22px 28px", borderRadius: 18, background: C.panel, border: `1.5px solid ${C.line}` }}>
              <div style={{ fontFamily: mono, fontSize: 20, color: C.muted, letterSpacing: "0.1em", textTransform: "uppercase" }}>{d.k}</div>
              <div style={{ fontFamily: mono, fontWeight: 700, fontSize: 44, color: C.text, marginTop: 6 }}>{d.v}</div>
            </div>
          </Pop>
        ))}
      </div>
      <div style={{ position: "absolute", left: 780, top: 470 }}>
        <Pop at={2.0}>
          <div style={{ display: "flex", alignItems: "center", gap: 24 }}>
            <div style={{ fontFamily: mono, fontSize: 60, color: C.muted }}>→</div>
            <div style={{ width: 420 }}>
              <Wave width={420} height={110} seed="p" />
            </div>
            <div style={{ fontFamily: mono, fontSize: 60, color: C.muted }}>→</div>
          </div>
          <div style={{ fontFamily: mono, fontSize: 22, color: C.muted, marginTop: 14, letterSpacing: "0.1em", textAlign: "center", width: 640 }}>
            TEXT-TO-SPEECH
          </div>
        </Pop>
      </div>
      <div
        style={{
          position: "absolute",
          left: 1480,
          top: 410,
          width: 260,
          height: 260,
          borderRadius: "50%",
          border: `4px dashed ${C.red}`,
          display: "grid",
          placeItems: "center",
          opacity: q,
          transform: `scale(${interpolate(q, [0, 1], [0.4, 1])})`,
        }}
      >
        <div style={{ fontFamily: display, fontWeight: 800, fontSize: 170, color: C.red, lineHeight: 1 }}>?</div>
      </div>
      <div style={{ position: "absolute", left: 780, top: 760, width: 1000 }}>
        <Slam at={4.4} size={92}>
          TTS speaks. <span style={{ color: C.red }}>Nobody checks.</span>
        </Slam>
      </div>
      <div style={{ position: "absolute", left: 60, bottom: 46 }}>
        <SourceTag kind="anim" text="animation" />
      </div>
    </AbsoluteFill>
  );
};
