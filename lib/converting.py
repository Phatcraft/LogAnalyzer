import gzip, json, random
from itertools import groupby

def converting(auth="auth.txt.gz", red="redteam.txt.gz", out="lanl.jsonl",
                start=150_000, end=237_000, window=300, keep=0.01):
    random.seed(42)

    # Open readteam file
    with gzip.open(red, "rt") as f:
        bad = {tuple(l.strip().split(",")) for l in f}

    # Open auth file
    with gzip.open(auth, "rt") as f, open(out, "w") as w:
        rows = (l.strip().split(",") for l in f)
        rows = (r for r in rows if int(r[0]) >= start)
        for win, group in groupby(rows, key=lambda r: int(r[0]) // window):
            if win * window >= end:
                break
            hosts = {}
            for r in group:
                hosts.setdefault(r[3], []).append(r)
            for host, ev in hosts.items():
                label = int(any((r[0], r[1], r[3], r[4]) in bad for r in ev))
                if label or random.random() < keep:
                    lines = dict.fromkeys(f"{r[1]} -> {r[4]} {r[5]} {r[6]} {r[7]} {r[8]}" for r in ev)
                    text = f"Host {host}, {len(ev)} auth events:\n" + "\n".join(list(lines)[:40])
                    w.write(json.dumps({"text": text, "label": label}) + "\n")
