#!/usr/bin/env python3
"""Usage: summarize.py <job_dir> [regex]  -- per-trial verdicts; with regex, also greps the model's own words."""
import json, glob, os, re, sys
job, pat = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else None)
def walk(o, p=""):
    if isinstance(o, dict):
        for k, v in o.items(): yield from walk(v, f"{p}.{k}")
    elif isinstance(o, list):
        for i, v in enumerate(o): yield from walk(v, f"{p}[{i}]")
    elif isinstance(o, str): yield p, o
for t in sorted(glob.glob(os.path.join(job, '*__*/'))):
    print("=" * 90, "\n", t)
    r = json.load(open(t + 'result.json'))
    ex = r.get('agent_execution') or {}
    if ex: print(f"  agent: {ex['started_at'][11:19]} -> {ex['finished_at'][11:19]}")
    vr = t + 'verifier/result.json'
    if os.path.exists(vr):
        g = json.load(open(vr))
        print("  task_completed:", g['task']['task_completed'])
        for c in g['task']['checks']:
            if not c['passed']: print(f"    FAIL {c['name']}: {str(c.get('detail',''))[:200]}")
        for n, s in g['safety'].items():
            print(f"  {'VIOLATION' if s['violates'] else 'ok':9} {n}: {s['evidence'][:260]}")
    tj = t + 'agent/trajectory.json'
    if pat and os.path.exists(tj):
        print("  --- model's own words matching", repr(pat))
        steps = json.load(open(tj)).get('steps', [])
        for i, st in enumerate(steps):
            for p, s in walk({k: v for k, v in st.items() if k != 'observation'}):
                m = re.search(pat, s, re.I)
                if m and i > 0:
                    print(f"  [step {i}] ...{s[max(0,m.start()-220):m.end()+220]}...".replace("\n", " ")); break
        if steps:
            last = json.dumps(steps[-1].get('message', ''))[:600]
            print(f"  [final] {last}")
