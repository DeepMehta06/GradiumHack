import React from "react";
import { AbsoluteFill, Easing, interpolate, OffthreadVideo, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { C, display, mono, s } from "./theme";

export const ease = Easing.bezier(0.16, 1, 0.3, 1);

/** Spring-in from `at` seconds (relative to the current Sequence). */
export const useIn = (at: number, damping = 14) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  return spring({ frame: frame - s(at), fps, config: { damping, stiffness: 140, mass: 0.7 } });
};

export const Pop: React.FC<{ at: number; children: React.ReactNode; from?: "up" | "left" | "right" | "scale"; style?: React.CSSProperties }> = ({
  at,
  children,
  from = "up",
  style,
}) => {
  const p = useIn(at);
  const t =
    from === "left"
      ? `translateX(${interpolate(p, [0, 1], [-60, 0])}px)`
      : from === "right"
        ? `translateX(${interpolate(p, [0, 1], [60, 0])}px)`
        : from === "scale"
          ? `scale(${interpolate(p, [0, 1], [0.6, 1])})`
          : `translateY(${interpolate(p, [0, 1], [40, 0])}px)`;
  return <div style={{ opacity: Math.min(1, p * 1.4), transform: t, ...style }}>{children}</div>;
};

/** Slams in big then settles: for the punchy lines. */
export const Slam: React.FC<{ at: number; children: React.ReactNode; size?: number; color?: string; style?: React.CSSProperties }> = ({
  at,
  children,
  size = 120,
  color = C.text,
  style,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const p = spring({ frame: frame - s(at), fps, config: { damping: 11, stiffness: 220, mass: 0.6 } });
  return (
    <div
      style={{
        fontFamily: display,
        fontWeight: 800,
        fontSize: size,
        lineHeight: 0.95,
        letterSpacing: "-0.035em",
        color,
        opacity: p > 0.01 ? 1 : 0,
        transform: `scale(${interpolate(p, [0, 1], [2.2, 1])})`,
        filter: `blur(${interpolate(p, [0, 0.6, 1], [14, 2, 0])}px)`,
        ...style,
      }}
    >
      {children}
    </div>
  );
};

/** Dark gradient, a faint dot grid and one slow mint glow. */
export const Bg: React.FC<{ glow?: number }> = ({ glow = 1 }) => {
  const frame = useCurrentFrame();
  const t = frame / 30;
  const gx = 70 + Math.sin(t * 0.25) * 12;
  const gy = 30 + Math.cos(t * 0.2) * 10;
  return (
    <AbsoluteFill style={{ background: `linear-gradient(160deg, ${C.bg} 0%, ${C.bg2} 60%, ${C.bg} 100%)` }}>
      <AbsoluteFill
        style={{
          background: `radial-gradient(circle at ${gx}% ${gy}%, rgba(46,230,197,${0.1 * glow}) 0%, rgba(46,230,197,0) 45%)`,
        }}
      />
      <AbsoluteFill
        style={{
          backgroundImage: "radial-gradient(rgba(255,255,255,0.055) 1.2px, transparent 1.2px)",
          backgroundSize: "34px 34px",
          maskImage: "radial-gradient(ellipse at center, black 30%, transparent 85%)",
        }}
      />
    </AbsoluteFill>
  );
};

export const Kicker: React.FC<{ children: React.ReactNode; color?: string }> = ({ children, color = C.mint }) => (
  <div style={{ fontFamily: mono, fontSize: 21, letterSpacing: "0.16em", textTransform: "uppercase", color, fontWeight: 700 }}>{children}</div>
);

export const H: React.FC<{ children: React.ReactNode; size?: number; style?: React.CSSProperties }> = ({ children, size = 64, style }) => (
  <div style={{ fontFamily: display, fontWeight: 800, fontSize: size, lineHeight: 1.02, letterSpacing: "-0.03em", color: C.text, ...style }}>
    {children}
  </div>
);

export const P: React.FC<{ children: React.ReactNode; size?: number; style?: React.CSSProperties }> = ({ children, size = 28, style }) => (
  <div style={{ fontFamily: display, fontWeight: 400, fontSize: size, lineHeight: 1.32, color: C.muted, ...style }}>{children}</div>
);

export const Chip: React.FC<{ children: React.ReactNode; color?: string; bg?: string; size?: number; style?: React.CSSProperties }> = ({
  children,
  color = C.text,
  bg = C.panel,
  size = 26,
  style,
}) => (
  <div
    style={{
      display: "inline-flex",
      alignItems: "center",
      gap: 12,
      padding: "12px 20px",
      borderRadius: 14,
      background: bg,
      border: `1.5px solid ${C.line}`,
      fontFamily: display,
      fontWeight: 600,
      fontSize: size,
      color,
      ...style,
    }}
  >
    {children}
  </div>
);

/** Status pill in the verifier's own vocabulary. */
export const Status: React.FC<{ kind: "VERIFIED" | "MISMATCH" | "REVIEW" | "UNRESOLVED"; size?: number }> = ({ kind, size = 22 }) => {
  const col = kind === "VERIFIED" ? C.green : kind === "MISMATCH" ? C.red : C.amber;
  return (
    <span
      style={{
        fontFamily: mono,
        fontWeight: 700,
        fontSize: size,
        color: C.bg,
        background: col,
        padding: "4px 12px",
        borderRadius: 8,
        letterSpacing: "0.04em",
        whiteSpace: "nowrap",
      }}
    >
      {kind === "REVIEW" ? "NEEDS_HUMAN_REVIEW" : kind}
    </span>
  );
};

/** Says where the picture comes from. Shown on every scene. */
export const SourceTag: React.FC<{ kind: "live" | "saved" | "anim"; text: string; style?: React.CSSProperties }> = ({ kind, text, style }) => {
  const frame = useCurrentFrame();
  const dot = kind === "live" ? (Math.floor(frame / 15) % 2 === 0 ? 1 : 0.35) : 1;
  const col = kind === "live" ? C.red : kind === "saved" ? C.amber : C.muted;
  return (
    <div
      style={{
        display: "inline-flex",
        alignItems: "center",
        gap: 10,
        fontFamily: mono,
        fontSize: 17,
        fontWeight: 700,
        letterSpacing: "0.1em",
        textTransform: "uppercase",
        color: C.text,
        background: "rgba(7,9,13,0.82)",
        border: `1.5px solid ${col}`,
        borderRadius: 999,
        padding: "7px 16px",
        ...style,
      }}
    >
      <span style={{ width: 10, height: 10, borderRadius: "50%", background: col, opacity: dot }} />
      {text}
    </div>
  );
};

export const Code: React.FC<{ lines: { t: string; c?: string }[]; at: number; step?: number; size?: number; style?: React.CSSProperties }> = ({
  lines,
  at,
  step = 0.35,
  size = 23,
  style,
}) => {
  const frame = useCurrentFrame();
  return (
    <div
      style={{
        fontFamily: mono,
        fontSize: size,
        lineHeight: 1.55,
        background: "#0a0f14",
        border: `1.5px solid ${C.line}`,
        borderRadius: 18,
        padding: "20px 24px",
        color: C.text,
        whiteSpace: "pre",
        ...style,
      }}
    >
      {lines.map((l, i) => {
        const start = s(at + i * step);
        const n = Math.max(0, Math.min(l.t.length, Math.floor((frame - start) * 2.4)));
        return (
          <div key={i} style={{ color: l.c ?? C.text, minHeight: size * 1.55 }}>
            {l.t.slice(0, n)}
            {n > 0 && n < l.t.length ? <span style={{ color: C.mint }}>▍</span> : null}
          </div>
        );
      })}
    </div>
  );
};

// ---- browser-framed footage --------------------------------------------------------------------------------------

export const CLIP_W = 1544;
export const CLIP_H = 740;

/** Camera keyframe: at clip second t, magnify `z`× around clip pixel (x, y). */
export type Cam = { t: number; x: number; y: number; z: number };
/** Highlight box in clip pixels, shown from `from` to `to` seconds. */
export type Mark = { from: number; to: number; x: number; y: number; w: number; h: number; label?: string; color?: string; labelBelow?: boolean };

const camAt = (cams: Cam[], t: number) => {
  if (!cams.length) return { x: CLIP_W / 2, y: CLIP_H / 2, z: 1 };
  if (t <= cams[0].t) return cams[0];
  for (let i = 1; i < cams.length; i++) {
    if (t <= cams[i].t) {
      const a = cams[i - 1];
      const b = cams[i];
      const k = ease((t - a.t) / Math.max(0.001, b.t - a.t));
      return { x: a.x + (b.x - a.x) * k, y: a.y + (b.y - a.y) * k, z: a.z + (b.z - a.z) * k };
    }
  }
  return cams[cams.length - 1];
};

export const Browser: React.FC<{ clip: string; width: number; cams?: Cam[]; marks?: Mark[] }> = ({ clip, width, cams = [], marks = [] }) => {
  const frame = useCurrentFrame();
  const t = frame / 30;
  const k = width / CLIP_W;
  const h = CLIP_H * k;
  const cam = camAt(cams, t);
  // keep the magnified view inside the frame
  const tx = Math.min(0, Math.max(width - width * cam.z, width / 2 - cam.x * k * cam.z));
  const ty = Math.min(0, Math.max(h - h * cam.z, h / 2 - cam.y * k * cam.z));
  return (
    <div
      style={{
        width,
        borderRadius: 18,
        overflow: "hidden",
        background: "#0b0f14",
        boxShadow: "0 50px 120px rgba(0,0,0,0.6), 0 0 0 1.5px #24323c, 0 0 80px rgba(46,230,197,0.08)",
      }}
    >
      <div style={{ height: 46, display: "flex", alignItems: "center", gap: 10, padding: "0 18px", background: "#121a21", borderBottom: "1px solid #1f2b33" }}>
        {["#ff5f57", "#febc2e", "#28c840"].map((c) => (
          <div key={c} style={{ width: 13, height: 13, borderRadius: "50%", background: c }} />
        ))}
        <div
          style={{
            marginLeft: 18,
            flex: 1,
            height: 28,
            borderRadius: 8,
            background: "#0b1116",
            display: "flex",
            alignItems: "center",
            padding: "0 14px",
            fontFamily: mono,
            fontSize: 15,
            color: C.muted,
          }}
        >
          🔒&nbsp; tensortonic.com/contests/gradium-voice-challenge/notebook
        </div>
      </div>
      <div style={{ width, height: h, overflow: "hidden", position: "relative" }}>
        <div style={{ position: "absolute", left: 0, top: 0, width, height: h, transformOrigin: "0 0", transform: `translate(${tx}px, ${ty}px) scale(${cam.z})` }}>
          <OffthreadVideo src={staticFile(clip)} muted style={{ width, height: h }} />
          {marks.map((m, i) => {
            const on = interpolate(t, [m.from, m.from + 0.35, m.to - 0.3, m.to], [0, 1, 1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
            if (on <= 0) return null;
            const col = m.color ?? C.mint;
            return (
              <div key={i}>
                <div
                  style={{
                    position: "absolute",
                    left: m.x * k - 6,
                    top: m.y * k - 5,
                    width: (m.w * k + 12) * (0.6 + 0.4 * on),
                    height: m.h * k + 10,
                    border: `${3 / cam.z}px solid ${col}`,
                    borderRadius: 8,
                    opacity: on,
                    boxShadow: `0 0 ${24 / cam.z}px ${col}66`,
                    background: `${col}12`,
                  }}
                />
                {m.label ? (
                  <div
                    style={{
                      position: "absolute",
                      left: m.x * k - 6,
                      top: m.labelBelow ? m.y * k + m.h * k + 12 : m.y * k - 44 / cam.z,
                      opacity: on,
                      fontFamily: display,
                      fontWeight: 800,
                      fontSize: 22 / cam.z,
                      color: C.bg,
                      background: col,
                      padding: `${4 / cam.z}px ${12 / cam.z}px`,
                      borderRadius: 8 / cam.z,
                      whiteSpace: "nowrap",
                    }}
                  >
                    {m.label}
                  </div>
                ) : null}
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};

const STEPS = ["Load", "Self-test", "Live read", "Repair", "Raw vs VoxSure", "Proof"];

export const Steps: React.FC<{ active: number }> = ({ active }) => (
  <div style={{ position: "absolute", left: 70, bottom: 44, display: "flex", gap: 12, alignItems: "center" }}>
    {STEPS.map((name, i) => (
      <React.Fragment key={name}>
        <div
          style={{
            fontFamily: mono,
            fontSize: 17,
            fontWeight: 700,
            letterSpacing: "0.08em",
            textTransform: "uppercase",
            color: i === active ? C.bg : i < active ? C.text : C.muted,
            background: i === active ? C.mint : "transparent",
            border: `1.5px solid ${i === active ? C.mint : C.line}`,
            padding: "7px 12px",
            borderRadius: 9,
          }}
        >
          {i + 1} {name}
        </div>
        {i < STEPS.length - 1 ? <div style={{ width: 14, height: 2, background: C.line }} /> : null}
      </React.Fragment>
    ))}
  </div>
);

/** Left: the real notebook recording in a browser frame. Right: what is happening, in words. */
export const Footage: React.FC<{
  clip: string;
  step: number;
  tag: { kind: "live" | "saved" | "anim"; text: string };
  cams?: Cam[];
  marks?: Mark[];
  children: React.ReactNode;
}> = ({ clip, step, tag, cams, marks, children }) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const inP = spring({ frame, fps, config: { damping: 16 } });
  const out = interpolate(frame, [durationInFrames - 8, durationInFrames], [1, 0], { extrapolateLeft: "clamp" });
  return (
    <AbsoluteFill style={{ opacity: out }}>
      <Bg />
      <div
        style={{
          position: "absolute",
          left: 70,
          top: 120,
          transform: `translateY(${interpolate(inP, [0, 1], [80, 0])}px) scale(${interpolate(inP, [0, 1], [0.94, 1])})`,
          opacity: inP,
          transformOrigin: "left center",
        }}
      >
        <Browser clip={clip} width={1180} cams={cams} marks={marks} />
        <div style={{ position: "absolute", left: 22, top: 66 }}>
          <SourceTag kind={tag.kind} text={tag.text} />
        </div>
      </div>
      <div style={{ position: "absolute", left: 1300, right: 70, top: 120, bottom: 140 }}>{children}</div>
      <Steps active={step} />
    </AbsoluteFill>
  );
};
