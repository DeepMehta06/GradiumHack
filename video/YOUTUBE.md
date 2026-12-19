# YouTube / X post

**Title**

VoxSure: every number Gradium speaks, verified live (84% → 98.7%) | TensorTonic × Gradium Voice Challenge

**Description**

Voice AI now reads invoices, prescriptions and bookings out loud, but nobody checks what the voice actually said.
VoxSure closes the loop on Gradium: it speaks a document with Gradium TTS, transcribes the audio with Gradium STT, parses the
transcript without ever seeing the expected values, and checks every number field by field. When a value fails, it re-speaks only
that value in a new style (words, spelled digits, numerals; up to four tries). Values whose transcript is garbled go to a human,
never through as a pass.

Results (live, in the TensorTonic contest notebook, verifier-estimated from Gradium STT transcripts, not a human listening test):
• Round 3, 116 fresh sentences / 152 values chosen before the code was frozen: raw Gradium 84.2% → VoxSure 98.7%
• 0 wrong values passed as right; the last 2 were flagged for review
• Rounds 2 + 3 (230 values): 82.2% → 98.7%
• 205 automated tests; 0 of 60,215 injected mistakes certified as correct

Everything in the browser frames is the unedited screen recording of the notebook, only sped up. Each scene is labelled live
recording, saved output or animation.

Team ConsoleLog: Harsh Patil, Deep Mehta, Aayush Kolte
Code: https://github.com/DeepMehta06/VoxSure
Datasets: gradium/tts-hard-sentences-202610, DograhAI-hq/tts-verbalization-audio
@TensorTonic @GradiumAI

**Chapters**

0:00 Intro: numbers that matter
0:18 Runs live in the contest notebook + self-test
0:37 Live: a real invoice, read and checked
0:55 How it works: the checker never sees the answer
1:11 Live: raw Gradium vs VoxSure
1:38 Round 3: 152 fresh values, results
2:01 Engineering + team
