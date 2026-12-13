"""Credit-budget model for the Gradium voice challenge plan. Every input is an assumption until replaced by spike measurements (see 15-spike-test.md)."""
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Params:
    chars_per_sec: float = 12.5     # credits doc: ~750 chars/min of TTS audio
    stt_credits_per_sec: float = 3  # contest FAQ; credits doc says 2 (conflict, be conservative)
    raw_chars: float = 110          # assumed mean chars per raw chunk
    verbal_factor: float = 1.35     # assumed char inflation after verbalization
    twin_factor: float = 2.0        # assumed spelled-twin chars vs raw chars
    entity_frac: float = 0.8        # chunks that carry verifiable entities
    p_fail: float = 0.25            # assumed first-pass chunk failure rate (unknown)
    attempts: float = 1.8           # assumed mean repair attempts per failing chunk
    retry_overhead: float = 0.05    # transient-failure overhead on subtotal
    n_dev: int = 60
    n_val: int = 40
    n_test: int = 40
    total_credits: int = 145_000


def unit(p, chars):
    return chars * (1 + p.stt_credits_per_sec / p.chars_per_sec)


def model(p: Params):
    raw = unit(p, p.raw_chars)
    ver = unit(p, p.raw_chars * p.verbal_factor)
    twin = unit(p, p.raw_chars * p.twin_factor) * p.entity_frac
    repair = p.p_fail * p.attempts * ver
    secs = p.raw_chars * p.verbal_factor / p.chars_per_sec
    rows = []

    def add(name, v):
        rows.append((name, round(v)))

    add("Spike (measured later)", 10_000)
    add("Dev: A raw default x1", p.n_dev * raw)
    add("Dev: B raw rewrite-off x1", p.n_dev * raw)
    add("Dev: C verbalized x4 passes", 4 * p.n_dev * ver)
    add("Dev: D repairs x3 passes", 3 * p.n_dev * repair)
    add("Dev: twins on 30 chunks x1", 30 * twin)
    add("Val: A x1", p.n_val * raw)
    add("Val: B x1", p.n_val * raw)
    add("Val: C x2", 2 * p.n_val * ver)
    add("Val: D repairs x2", 2 * p.n_val * repair)
    add("Val: seeded-error clips (20) x1", 20 * ver)
    add("Val: twins x1", p.n_val * twin)
    add("Test: A x1", p.n_test * raw)
    add("Test: B x1", p.n_test * raw)
    add("Test: C x1", p.n_test * ver)
    add("Test: D repairs x1", p.n_test * repair)
    add("Test: D-retry control (blind retries) x1", p.n_test * repair)
    add("Test: twins x1", p.n_test * twin)
    add("Test: seeded-error clips (20)", 20 * ver)
    add("Test: human-recorded STT control (20 clips, 8 s)", 20 * 8 * p.stt_credits_per_sec)
    add("Test: boosted-STT diagnostic (30 chunks, STT only)", 30 * secs * p.stt_credits_per_sec)
    add("Ablation: dictionary (20 chunks x 2 arms), P1", 40 * ver)
    add("Demo rehearsals x6 (600 raw chars, repairs 30%)", 6 * unit(p, 600 * p.verbal_factor) * 1.3)
    add("Findings reproduction (5 x 3 calls x 150 chars)", 15 * unit(p, 150))
    add("Final submission reruns x3 (live demo + 20-chunk live slice)", 3 * (unit(p, 600 * p.verbal_factor) * 1.3 + 20 * ver))
    sub = sum(v for _, v in rows)
    add("Retry overhead", sub * p.retry_overhead)
    total = sum(v for _, v in rows)
    return rows, total, dict(raw=raw, ver=ver, twin=twin, repair=repair)


def lean(p: Params, n_dev=40, n_val=30, n_test=40):
    ver = unit(p, p.raw_chars * p.verbal_factor)
    raw = unit(p, p.raw_chars)
    twin = unit(p, p.raw_chars * p.twin_factor) * p.entity_frac
    repair = p.p_fail * p.attempts * ver
    secs = p.raw_chars * p.verbal_factor / p.chars_per_sec
    rows = []

    def add(name, v):
        rows.append((name, round(v)))

    add("Spike (capped)", 10_000)
    add("Dev: A,B on 20-chunk subset", 2 * 20 * raw)
    add("Dev: C live checkpoints x2 (logic iterated with mock STT, 0 credits)", 2 * n_dev * ver)
    add("Dev: D repairs x2", 2 * n_dev * repair)
    add("Dev: twins on 20 chunks", 20 * twin)
    add("Val: C x1 (+ A,B on 15-chunk subset)", n_val * ver + 2 * 15 * raw)
    add("Val: D repairs x1", n_val * repair)
    add("Val: seeded-error clips (15)", 15 * ver)
    add("Test: A x1", n_test * raw)
    add("Test: B x1", n_test * raw)
    add("Test: C x1", n_test * ver)
    add("Test: D repairs x1", n_test * repair)
    add("Test: D-retry control x1", n_test * repair)
    add("Test: twins, failing + 10 pass chunks only", (n_test * p.p_fail + 10) * twin)
    add("Test: seeded-error clips (20)", 20 * ver)
    add("Test: human-recorded STT control (20 clips, 8 s)", 20 * 8 * p.stt_credits_per_sec)
    add("Test: boosted-STT diagnostic (20 chunks, STT only)", 20 * secs * p.stt_credits_per_sec)
    add("Demo rehearsals x4", 4 * unit(p, 600 * p.verbal_factor) * 1.3)
    add("Findings reproduction (5 x 3 calls x 150 chars)", 15 * unit(p, 150))
    add("Final submission reruns x2 (live demo + 10-chunk slice)", 2 * (unit(p, 600 * p.verbal_factor) * 1.3 + 10 * ver))
    sub = sum(v for _, v in rows)
    add("Retry overhead", sub * p.retry_overhead)
    return rows, sum(v for _, v in rows)


if __name__ == "__main__":
    p = Params()
    for label, q in [("BASE", p),
                     ("PESSIMISTIC (p_fail .5, attempts 2.5, factor 1.6)", replace(p, p_fail=0.5, attempts=2.5, verbal_factor=1.6)),
                     ("STT at 2 credits/s", replace(p, stt_credits_per_sec=2))]:
        rows, total, u = model(p if label == "BASE" else q)
        print(f"== {label}  unit costs/chunk: {({k: round(v,1) for k,v in u.items()})}")
        if label == "BASE":
            for n, v in rows:
                print(f"{v:>8,}  {n}")
        print(f"TOTAL {total:,} of {p.total_credits:,}; remaining {p.total_credits-total:,}\n")
    for label, q in [("LEAN base", p), ("LEAN pessimistic", replace(p, p_fail=0.5, attempts=2.5, verbal_factor=1.6)), ("LEAN stt=2", replace(p, stt_credits_per_sec=2))]:
        rows, total = lean(q)
        if label == "LEAN base":
            for n, v in rows:
                print(f"{v:>8,}  {n}")
        print(f"{label}: TOTAL {total:,}; remaining {p.total_credits-total:,}")
