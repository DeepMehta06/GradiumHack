import React from "react";
import { interpolate, spring, useCurrentFrame } from "remotion";
import { Chip, Footage, H, Kicker, P, Pop, Slam, Status } from "./ui";
import { C, display, mono, s } from "./theme";

/* Clip times below are seconds inside each sped-up clip; box coordinates are pixels of the 1544x740 cropped recording.
   Source ranges and speeds are in video/cut_clips.sh. */

const Bullet: React.FC<{ at: number; children: React.ReactNode; color?: string }> = ({ at, children, color = C.mint }) => (
  <Pop at={at} from="right">
    <div style={{ display: "flex", alignItems: "flex-start", gap: 16 }}>
      <div style={{ width: 12, height: 12, borderRadius: 4, background: color, marginTop: 12, flexShrink: 0 }} />
      <div style={{ fontFamily: display, fontSize: 28, fontWeight: 600, color: C.text, lineHeight: 1.3 }}>{children}</div>
    </div>
  </Pop>
);

export const NotebookScene: React.FC = () => (
  <Footage clip="clips/c1_notebook.mp4" step={0} tag={{ kind: "live", text: "live recording · 19 Dec · 2× then 16×" }}>
    <Kicker>Built where it's judged</Kicker>
    <H size={60} style={{ marginTop: 14 }}>
      Runs live in the <span style={{ color: C.mint }}>contest notebook.</span>
    </H>
    <div style={{ marginTop: 44, display: "flex", flexDirection: "column", gap: 24 }}>
      <Bullet at={1.2}>34 implementation cells, loaded in order</Bullet>
      <Bullet at={3.0}>Live Gradium TTS in, live Gradium STT out</Bullet>
      <Bullet at={4.8}>No pre-recorded audio. Ever.</Bullet>
      <Bullet at={6.6}>Every call budget-capped and logged with its session ID</Bullet>
    </div>
  </Footage>
);

export const SelfTestScene: React.FC = () => (
  <Footage
    clip="clips/c2_selftest.mp4"
    step={1}
    tag={{ kind: "live", text: "live recording · 2×" }}
    cams={[
      { t: 3.2, x: 772, y: 370, z: 1 },
      { t: 3.9, x: 470, y: 240, z: 1.3 },
      { t: 5.3, x: 470, y: 240, z: 1.3 },
      { t: 6.0, x: 772, y: 370, z: 1 },
    ]}
    marks={[
      { from: 3.6, to: 5.6, x: 98, y: 224, w: 740, h: 28, label: "24/24 offline self-tests" },
      { from: 6.9, to: 8.0, x: 98, y: 4, w: 640, h: 248, label: "every injected error caught", labelBelow: true },
    ]}
  >
    <Kicker>Zero credits spent</Kicker>
    <H size={60} style={{ marginTop: 14 }}>
      It tests itself <span style={{ color: C.mint }}>first.</span>
    </H>
    <div style={{ marginTop: 44, display: "flex", flexDirection: "column", gap: 22 }}>
      <Bullet at={0.8}>24/24 offline fault cases pass</Bullet>
      <Bullet at={2.2}>70/70 injected digit changes caught</Bullet>
      <Bullet at={3.6}>0 false alarms on clean values</Bullet>
      <Bullet at={5.0}>Sealed test split: hash matches, never opened</Bullet>
    </div>
  </Footage>
);

const INVOICE = [
  { k: "invoice_total", v: "₹12,50,000", st: "VERIFIED" as const },
  { k: "amount_due", v: "₹12,40,000", st: "VERIFIED" as const },
  { k: "amount_paid", v: "₹10,000", st: "VERIFIED" as const },
  { k: "interest_rate", v: "8.75%", st: "VERIFIED" as const },
  { k: "issue_date", v: "14/09/2026", st: "VERIFIED" as const },
  { k: "account_number", v: "001234", st: "VERIFIED" as const },
  { k: "invoice_number", v: "INV-2026-00457", st: "UNRESOLVED" as const },
];

export const InvoiceScene: React.FC = () => {
  const frame = useCurrentFrame();
  const t = frame / 30;
  return (
    <Footage
      clip="clips/c3_invoice.mp4"
      step={2}
      tag={{ kind: "live", text: t < 7.6 ? "live Gradium calls · 12×" : "live Gradium calls · 1.4×" }}
      cams={[
        { t: 10.4, x: 772, y: 370, z: 1 },
        { t: 11.3, x: 560, y: 330, z: 1.35 },
        { t: 17.6, x: 560, y: 330, z: 1.35 },
      ]}
      marks={[
        { from: 10.8, to: 17.5, x: 140, y: 222, w: 300, h: 30, label: "STT heard: I-N-V 202-600-457", color: C.amber },
        { from: 13.0, to: 17.5, x: 140, y: 420, w: 860, h: 30, label: "spoken → heard → compared", color: C.mint },
      ]}
    >
      <Kicker>Live · real Gradium calls</Kicker>
      <H size={54} style={{ marginTop: 14 }}>
        A real invoice, <span style={{ color: C.mint }}>read aloud.</span>
      </H>
      <P size={23} style={{ marginTop: 16 }}>
        Gradium speaks it, Gradium transcribes it, VoxSure checks every value against the transcript.
      </P>
      <div style={{ marginTop: 24, display: "flex", flexDirection: "column", gap: 10 }}>
        {INVOICE.map((r, i) => {
          const p = spring({ frame: frame - s(3.0 + i * 0.55), fps: 30, config: { damping: 14 } });
          return (
            <div
              key={r.k}
              style={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                gap: 12,
                padding: "9px 14px",
                borderRadius: 12,
                background: r.st === "VERIFIED" ? C.panel : "rgba(255,181,71,0.1)",
                border: `1.5px solid ${r.st === "VERIFIED" ? C.line : C.amber}`,
                opacity: p,
                transform: `translateX(${(1 - p) * 50}px)`,
              }}
            >
              <div>
                <div style={{ fontFamily: mono, fontSize: 15, color: C.muted }}>{r.k}</div>
                <div style={{ fontFamily: mono, fontWeight: 700, fontSize: 23, color: C.text }}>{r.v}</div>
              </div>
              <Status kind={r.st} size={17} />
            </div>
          );
        })}
      </div>
      <Pop at={8.2}>
        <P size={21} style={{ marginTop: 16, color: C.text }}>
          STT dropped "INV" → the number <b style={{ color: C.amber }}>is not passed.</b>
        </P>
        <div style={{ fontFamily: mono, fontSize: 15, color: C.muted, marginTop: 8 }}>values from this run's report · ≈1,515 credits</div>
      </Pop>
    </Footage>
  );
};

export const LiveScene: React.FC = () => {
  const frame = useCurrentFrame();
  const t = frame / 30;
  const reveal = (at: number) => spring({ frame: frame - s(at), fps: 30, config: { damping: 12 } });
  const a = reveal(6.6);
  const d = reveal(7.6);
  const nA = Math.round(interpolate(a, [0, 1], [0, 2]));
  const nD = Math.round(interpolate(d, [0, 1], [0, 8]));
  return (
    <Footage
      clip="clips/c5_live.mp4"
      step={4}
      tag={{ kind: "live", text: t < 5.75 ? "live Gradium calls · 8×" : "live Gradium calls · 2.5×" }}
      cams={[
        { t: 7.0, x: 772, y: 370, z: 1 },
        { t: 7.8, x: 430, y: 560, z: 1.4 },
        { t: 15.0, x: 430, y: 560, z: 1.4 },
        { t: 16.0, x: 430, y: 470, z: 1.35 },
      ]}
      marks={[
        { from: 7.6, to: 11.2, x: 98, y: 506, w: 420, h: 56, label: "raw 2/8 · VoxSure 8/8" },
        { from: 11.2, to: 15.0, x: 140, y: 680, w: 470, h: 28, label: "raw heard 10:30 as 10.30", color: C.red },
      ]}
    >
      <Kicker>Live · hardest sentences</Kicker>
      <H size={56} style={{ marginTop: 14 }}>
        Raw Gradium <span style={{ color: C.muted }}>vs</span> <span style={{ color: C.mint }}>VoxSure.</span>
      </H>
      <div style={{ display: "flex", gap: 22, marginTop: 40 }}>
        {[
          { name: "Raw Gradium", n: nA, col: C.red, p: a },
          { name: "VoxSure", n: nD, col: C.green, p: d },
        ].map((x) => (
          <div
            key={x.name}
            style={{
              flex: 1,
              padding: "24px 22px",
              borderRadius: 20,
              background: C.panel,
              border: `2px solid ${x.p > 0.5 ? x.col : C.line}`,
              opacity: Math.max(0.25, x.p),
            }}
          >
            <div style={{ fontFamily: mono, fontSize: 18, color: C.muted, letterSpacing: "0.08em", textTransform: "uppercase" }}>{x.name}</div>
            <div style={{ fontFamily: display, fontWeight: 800, fontSize: 104, color: x.col, lineHeight: 1, marginTop: 8 }}>
              {x.n}
              <span style={{ fontSize: 50, color: C.muted }}>/8</span>
            </div>
          </div>
        ))}
      </div>
      <div style={{ marginTop: 30, display: "flex", flexDirection: "column", gap: 14, alignItems: "flex-start" }}>
        <Pop at={11.4} from="right">
          <Chip size={22}>
            <span style={{ fontFamily: mono }}>10:30</span> → raw: <span style={{ fontFamily: mono, color: C.red }}>10.30</span>
          </Chip>
        </Pop>
        <Pop at={12.4} from="right">
          <Chip size={22} style={{ flexDirection: "column", alignItems: "flex-start", gap: 4 }}>
            <span style={{ fontFamily: mono }}>148 − 10 = 138</span>
            <span>
              raw: <span style={{ fontFamily: mono, color: C.red }}>148, 10 equals 138</span>
            </span>
          </Chip>
        </Pop>
        <Pop at={13.4} from="right">
          <Chip size={22} color={C.bg} bg={C.green} style={{ border: "none" }}>
            VoxSure re-speaks only what failed → all verified
          </Chip>
        </Pop>
      </div>
    </Footage>
  );
};

export const BenchScene: React.FC = () => (
  <Footage
    clip="clips/c4_bench.mp4"
    step={4}
    tag={{ kind: "saved", text: "saved output · earlier session · 1.5×" }}
    cams={[
      { t: 0.6, x: 772, y: 370, z: 1 },
      { t: 1.6, x: 420, y: 580, z: 1.35 },
    ]}
    marks={[
      { from: 1.8, to: 7.8, x: 98, y: 514, w: 520, h: 26, label: "raw: 77.3%", color: C.red },
      { from: 3.2, to: 7.8, x: 98, y: 614, w: 520, h: 26, label: "VoxSure: 100%", color: C.green },
    ]}
  >
    <Kicker color={C.amber}>Earlier run, same notebook</Kicker>
    <H size={60} style={{ marginTop: 14 }}>
      Same jump, <span style={{ color: C.mint }}>every time.</span>
    </H>
    <div style={{ marginTop: 44, display: "flex", alignItems: "baseline", gap: 18 }}>
      <Slam at={1.6} size={96} color={C.red}>
        77%
      </Slam>
      <div style={{ fontFamily: mono, fontSize: 50, color: C.muted }}>→</div>
      <Slam at={3.0} size={96} color={C.green}>
        100%
      </Slam>
    </div>
    <Pop at={4.2}>
      <P size={24} style={{ marginTop: 26 }}>
        22 values on development records: raw text (A) vs verbalized with repair (D). Small sample, labelled as such in the notebook.
      </P>
    </Pop>
  </Footage>
);

export const Round3Scene: React.FC = () => (
  <Footage
    clip="clips/c6_round3.mp4"
    step={5}
    tag={{ kind: "saved", text: "saved output · 18 Dec live run · 3×" }}
    cams={[
      { t: 6.2, x: 772, y: 370, z: 1 },
      { t: 7.0, x: 430, y: 530, z: 1.35 },
    ]}
    marks={[
      { from: 7.0, to: 11.9, x: 98, y: 488, w: 520, h: 52, label: "raw 84.2% → VoxSure 98.7%" },
      { from: 9.0, to: 11.9, x: 98, y: 566, w: 520, h: 24, label: "held-out stratum: 22/22", labelBelow: true, color: C.green },
    ]}
  >
    <Kicker>The real test</Kicker>
    <H size={60} style={{ marginTop: 14 }}>
      116 fresh sentences. <span style={{ color: C.mint }}>152 values.</span>
    </H>
    <div style={{ marginTop: 40, display: "flex", flexDirection: "column", gap: 22 }}>
      <Bullet at={1.0}>Chosen and committed before the code was frozen</Bullet>
      <Bullet at={2.6}>Never sent to Gradium before</Bullet>
      <Bullet at={4.2}>From Gradium's own hard-sentence set + Dograh</Bullet>
      <Bullet at={5.8}>One live run, no retakes</Bullet>
    </div>
  </Footage>
);
