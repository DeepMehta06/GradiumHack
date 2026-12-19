import { loadFont as loadDisplay } from "@remotion/google-fonts/BricolageGrotesque";
import { loadFont as loadMono } from "@remotion/google-fonts/JetBrainsMono";

export const display = loadDisplay("normal", { weights: ["400", "600", "800"], subsets: ["latin"] }).fontFamily;
export const mono = loadMono("normal", { weights: ["400", "700"], subsets: ["latin"] }).fontFamily;

export const C = {
  bg: "#07090d",
  bg2: "#0d1218",
  panel: "#111820",
  line: "#223039",
  text: "#eef6f4",
  muted: "#8c9ba3",
  mint: "#2ee6c5", // the one accent (Gradium's green family)
  mintSoft: "#8ff3df",
  green: "#4ade80", // VERIFIED
  red: "#ff5c6c", // MISMATCH / wrong
  amber: "#ffb547", // NEEDS_HUMAN_REVIEW
};

export const FPS = 30;
export const s = (seconds: number) => Math.round(seconds * FPS);
