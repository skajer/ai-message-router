"""Mierzy trafność routingu na działającym API. Tylko biblioteka standardowa.

python eval/run_eval.py [dev|test] [adres API]
"""

import json
import statistics
import sys
import time
import urllib.request
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
split = sys.argv[1] if len(sys.argv) > 1 else "test"
api = sys.argv[2] if len(sys.argv) > 2 else "http://localhost:8000"
cases = json.loads((Path(__file__).parent / "cases.json").read_text(encoding="utf-8"))[split]

hits, fallbacks, times = 0, 0, []
for case in cases:
    request = urllib.request.Request(
        f"{api}/api/v1/messages",
        data=json.dumps({"email": "eval@example.com", "message": case["message"]}).encode(),
        headers={"Content-Type": "application/json"},
    )
    start = time.perf_counter()
    with urllib.request.urlopen(request, timeout=600) as response:
        result = json.load(response)
    times.append(time.perf_counter() - start)
    fallbacks += result["routed_by"] == "fallback"
    if result["department"] == case["expected"]:
        hits += 1
    else:
        print(f"BŁĄD  {case['message']}\n      jest {result['department']}, miało być {case['expected']}")

print(f"{split}: {hits}/{len(cases)} trafnych, fallback {fallbacks}, "
      f"mediana {statistics.median(times):.1f} s, maks. {max(times):.1f} s")
