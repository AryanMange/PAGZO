"""Fill questions.csv (question,file,page), then run: python evaluate.py"""
import csv, engine

tests = list(csv.DictReader(open("questions.csv", encoding="utf-8-sig")))
for mode in ("keyword", "meaning", "hybrid"):
    found, rr = 0, 0.0
    for t in tests:
        hits, _ = engine.search(t["question"], 5, mode)
        for rank, h in enumerate(hits, 1):
            if h["file"] == t["file"] and h["page"] == int(t["page"]):
                found += 1; rr += 1 / rank
                break
    print(f"{mode:8} Recall@5={found/len(tests):.2f}  MRR@5={rr/len(tests):.2f}")
