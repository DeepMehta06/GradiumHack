import React from "react";
import { AbsoluteFill, Img, staticFile } from "remotion";
import { C, display, mono } from "./theme";

/** YouTube thumbnail 1280x720: two real crops of the notebook output (live demo + round-3 report). */
const Shot: React.FC<{ src: string; rotate: number; left: number; top: number; w: number }> = ({ src, rotate, left, top, w }) => (
  <div
    style={{
      position: "absolute",
      left,
      top,
      width: w,
      borderRadius: 18,
      overflow: "hidden",
      transform: `rotate(${rotate}deg)`,
      boxShadow: "0 30px 70px rgba(0,0,0,0.65), 0 0 0 2px #24323c",
      background: "#0b0f14",
    }}
  >
    <div style={{ height: 30, display: "flex", alignItems: "center", gap: 8, padding: "0 14px", background: "#121a21" }}>
      {["#ff5f57", "#febc2e", "#28c840"].map((c) => (
        <div key={c} style={{ width: 10, height: 10, borderRadius: "50%", background: c }} />
      ))}
    </div>
    <Img src={staticFile(src)} style={{ width: w, display: "block" }} />
  </div>
);

export const Thumbnail: React.FC = () => (
  <AbsoluteFill style={{ background: `radial-gradient(circle at 80% 45%, #0f3a33 0%, ${C.bg} 58%)`, overflow: "hidden" }}>
    <div style={{ position: "absolute", left: 56, top: 54, width: 600 }}>
      <div
        style={{
          display: "inline-block",
          fontFamily: mono,
          fontWeight: 700,
          fontSize: 23,
          letterSpacing: "0.12em",
          color: C.bg,
          background: C.mint,
          padding: "8px 16px",
          borderRadius: 10,
        }}
      >
        LIVE ON GRADIUM TTS + STT
      </div>
      <div style={{ fontFamily: display, fontWeight: 800, fontSize: 118, lineHeight: 0.9, letterSpacing: "-0.045em", color: C.text, marginTop: 28 }}>
        Every
        <br />
        number.
      </div>
      <div style={{ fontFamily: display, fontWeight: 800, fontSize: 118, lineHeight: 0.95, letterSpacing: "-0.045em", color: C.mint, marginTop: 4 }}>
        Verified.
      </div>
      <div style={{ fontFamily: display, fontWeight: 800, fontSize: 46, color: C.text, marginTop: 30 }}>
        <span style={{ color: C.red }}>84%</span> → <span style={{ color: C.mint }}>98.7%</span>
      </div>
    </div>
    <Shot src="thumb/round3.png" rotate={-6} left={640} top={330} w={560} />
    <Shot src="thumb/live.png" rotate={5} left={700} top={60} w={540} />
    <div
      style={{
        position: "absolute",
        right: 34,
        bottom: 28,
        fontFamily: display,
        fontWeight: 800,
        fontSize: 36,
        color: C.text,
        background: "rgba(7,9,13,0.88)",
        padding: "10px 22px",
        borderRadius: 14,
        border: `2px solid ${C.mint}`,
      }}
    >
      Vox<span style={{ color: C.mint }}>Sure</span>
    </div>
  </AbsoluteFill>
);
