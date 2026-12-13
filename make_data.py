import sys
from gr_data import generate, write_split
dev = generate("dev", 60, 1001)
val = generate("val", 40, 2002)
test = generate("test", 60, 3003)
for name, recs, path in (("dev", dev, "data/dev.jsonl"), ("val", val, "data/val.jsonl"), ("test(sealed)", test, "data/sealed/test.jsonl")):
    h = write_split(recs, path)
    print(name, len(recs), "records", sum(len(r.gold) for r in recs), "gold entities", "sha256", h[:16])
