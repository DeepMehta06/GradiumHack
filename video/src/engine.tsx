import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame } from "remotion";
import { Bg, H, Kicker, Pop, SourceTag, Status, Steps } from "./ui";
import { C, display, mono, s } from "./theme";

const NODES = [
  { name: "Document", sub: "as written" },
  { name: "Extract", sub: "typed values" },
  { name: "Verbalize", sub: "speakable words" },
  { name: "Gradium TTS", sub: "live speech", hot: true },
  { name: "Gradium STT", sub: "live transcript", hot: true },
  { name: "Blind parser", sub: "never sees the answer" },
  { name: "Compare", sub: "field by field" },
];

const X0 = 110;
const GAP = 248;
const NODE_W = 212;
const nx = (i: number) => X0 + i * GAP;

/* One value through the loop. Attempt 1 uses a real raw-STT form from the live run; attempt 2 shows how repair works. */
const TRACK1 = ["21.5487° N", "NUMBER 21.5487", "twenty-one point five four eight seven", "🔊", "21.5,487 degrees N", "malformed decimal"];
const TRACK2 = ["", "", "two one point five four eight seven", "🔊", "21.5487 degrees N", "21.5487"];

const Track: React.FC<{ cells: string[]; at: number; y: number; result: React.ReactNode }> = ({ cells, at, y, result }) => {
  const frame = useCurrentFrame();
  return (
    <>
      {cells.map((c, i) => {
        if (!c) return null;
        const p = spring({ frame: frame - s(at + i * 0.42), fps: 30, config: { damping: 14 } });
        return (
          <div
            key={i}
            style={{
              position: "absolute",
              left: nx(i),
              top: y,
              width: NODE_W,
              opacity: p,
              transform: `translateY(${(1 - p) * 24}px)`,
              fontFamily: c === "🔊" ? undefined : mono,
              fontSize: c === "🔊" ? 40 : c.length > 22 ? 17 : 21,
              lineHeight: 1.3,
              color: i === 4 ? C.mintSoft : C.text,
              textAlign: "center",
            }}
          >
            {c}
          </div>
        );
      })}
      <div style={{ position: "absolute", left: nx(6), top: y - 4, width: NODE_W, display: "flex", justifyContent: "center" }}>
        <Pop at={at + 6 * 0.42}>{result}</Pop>
      </div>
    </>
  );
};

export const Engine: React.FC = () => {
  const frame = useCurrentFrame();
  const loop = spring({ frame: frame - s(6.9), fps: 30, config: { damping: 18 } });
  return (
    <AbsoluteFill>
      <Bg />
      <div style={{ position: "absolute", left: 110, top: 70 }}>
        <Kicker>How it works</Kicker>
        <H size={66} style={{ marginTop: 12 }}>
          The checker <span style={{ color: C.mint }}>never sees the answer.</span>
        </H>
      </div>

      {/* pipeline */}
      {NODES.map((n, i) => {
        const p = spring({ frame: frame - s(0.3 + i * 0.32), fps: 30, config: { damping: 13 } });
        return (
          <React.Fragment key={n.name}>
            <div
              style={{
                position: "absolute",
                left: nx(i),
                top: 250,
                width: NODE_W,
                height: 112,
                borderRadius: 18,
                background: n.hot ? `linear-gradient(140deg, ${C.mint}, #18a58c)` : C.panel,
                border: `1.5px solid ${n.hot ? "transparent" : C.line}`,
                display: "flex",
                flexDirection: "column",
                justifyContent: "center",
                alignItems: "center",
                opacity: p,
                transform: `scale(${interpolate(p, [0, 1], [0.7, 1])})`,
              }}
            >
              <div style={{ fontFamily: display, fontWeight: 800, fontSize: 27, color: n.hot ? C.bg : C.text }}>{n.name}</div>
              <div style={{ fontFamily: mono, fontSize: 15, color: n.hot ? "#06322a" : C.muted, marginTop: 4 }}>{n.sub}</div>
            </div>
            {i < NODES.length - 1 ? (
              <div style={{ position: "absolute", left: nx(i) + NODE_W + 6, top: 296, width: GAP - NODE_W - 12, height: 3, background: C.line, opacity: p }}>
                <div style={{ position: "absolute", right: -2, top: -6, width: 0, height: 0, borderLeft: `10px solid ${C.line}`, borderTop: "7px solid transparent", borderBottom: "7px solid transparent" }} />
              </div>
            ) : null}
          </React.Fragment>
        );
      })}

      {/* attempt rows */}
      <div style={{ position: "absolute", left: 30, top: 432, fontFamily: mono, fontSize: 16, color: C.muted, width: 70 }}>try 1</div>
      <Track cells={TRACK1} at={3.0} y={420} result={<Status kind="REVIEW" size={15} />} />

      {/* repair loop: Compare → back to Verbalize */}
      <svg width={1920} height={1080} style={{ position: "absolute", inset: 0, pointerEvents: "none" }}>
        <path
          d={`M ${nx(6) + NODE_W / 2} 520 C ${nx(6) + NODE_W / 2} 600, ${nx(2) + NODE_W / 2} 600, ${nx(2) + NODE_W / 2} 548`}
          fill="none"
          stroke={C.mint}
          strokeWidth={4}
          strokeDasharray="1400"
          strokeDashoffset={1400 * (1 - loop)}
          strokeLinecap="round"
        />
      </svg>
      <div style={{ position: "absolute", left: nx(3) + 40, top: 586, opacity: loop }}>
        <div style={{ fontFamily: display, fontWeight: 700, fontSize: 24, color: C.mint, background: C.bg, padding: "4px 14px", borderRadius: 10, border: `1.5px solid ${C.mint}` }}>
          repair: re-speak only this value, new style
        </div>
      </div>

      <div style={{ position: "absolute", left: 30, top: 672, fontFamily: mono, fontSize: 16, color: C.muted, width: 70 }}>try 2</div>
      <Track cells={TRACK2} at={8.0} y={660} result={<Status kind="VERIFIED" size={15} />} />

      {/* style ladder */}
      <div style={{ position: "absolute", left: 110, top: 800, display: "flex", gap: 16, alignItems: "center" }}>
        <Pop at={11.4}>
          <div style={{ fontFamily: mono, fontSize: 19, color: C.muted, letterSpacing: "0.1em", textTransform: "uppercase" }}>repair styles</div>
        </Pop>
        {["WORDS", "SPELLED", "DIGITS", "≤ 4 attempts", "STT garbled? → human review, never a pass"].map((t, i) => (
          <Pop key={t} at={11.8 + i * 0.4}>
            <div
              style={{
                fontFamily: mono,
                fontWeight: 700,
                fontSize: 21,
                padding: "9px 16px",
                borderRadius: 10,
                color: i === 4 ? C.amber : i < 3 ? C.bg : C.text,
                background: i < 3 ? C.mint : "transparent",
                border: `1.5px solid ${i < 3 ? C.mint : i === 4 ? C.amber : C.line}`,
              }}
            >
              {t}
            </div>
          </Pop>
        ))}
      </div>

      <div style={{ position: "absolute", right: 70, top: 76 }}>
        <SourceTag kind="anim" text="animation · try 1 uses a real raw transcript" />
      </div>
      <Steps active={3} />
    </AbsoluteFill>
  );
};
