from gr_data import generate
from gr_eval import extraction_score, verifier_controls
for split, seed in (("dev", 1001), ("val", 2002)):
    recs = generate(split, 60 if split == "dev" else 40, seed)
    es = extraction_score(recs)
    print(split, {k: v for k, v in es.items() if k != "detail"})
    for d in es["detail"][:12]:
        print("  ", d)
    vc = verifier_controls(recs[:30], 0)
    print(split, "clean", vc["clean_total"], "false_alarms", vc["clean_false_alarms"], "collateral", vc["collateral_flags"], "swap", vc["swap"])
    for k, v in vc["detection"].items():
        print("   ", k, v)
    for p in vc["problems"][:12]:
        print("   PROBLEM", p)
print("---- collateral examples")
from gr_eval import *
import gr_eval, random
from gr_data import generate
recs = generate("dev", 30, 1001)
rng = random.Random(0)
shown = 0
from gr_align import Aligner
for r in recs:
    d = extract(r.text, r.config)
    for ch in plan_chunks(d):
        al = Aligner()
        for e in ch.entities:
            if e.type in (EntityType.NAME, EntityType.ABBREV) or e.canonical is None: continue
            for kind in SEED_KINDS:
                p = perturb(e.canonical, kind, rng)
                if p is None or p == e.canonical: continue
                t = gr_eval._render_with(ch, d, r.config, {e.id: p})
                res = {x.entity_id: x for x in al.align(ch.entities, parse_spoken(t)).results}
                bad = [(o.role, res[o.id].status.value, res[o.id].codes) for o in ch.entities if o.id != e.id and o.canonical is not None and o.type not in (EntityType.NAME, EntityType.ABBREV) and res[o.id].status != Status.VERIFIED]
                if bad and shown < 6:
                    shown += 1
                    print(r.id, e.role, kind, "->", bad); print("   ", t)
