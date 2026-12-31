"""Private local CLI. Never served by Streamlit."""
import csv
from pathlib import Path
from statistics import median
from math import ceil

folder=Path(__file__).parent/'.reports'
with (folder/'baseline.csv').open(encoding='utf-8-sig') as f:
    checks=list(csv.DictReader(f))
times=sorted(float(r['ms']) for r in checks)
passed=sum(r['status']=='PASS' for r in checks)
summary=f"""# LiveBeyond V3 · Guide checks

**{passed} / {len(checks)}** passed. Median {median(times):.1f} ms · P95 {times[ceil(.95*len(times))-1]:.1f} ms.

Sequential backend checks for response fragments and citations. This excludes browser time, load testing and model quality grading. The other 80 workflow scenarios remain specifications.

| ID | Destination | Result | Time (ms) | Review |
|---|---|---|---:|---|
"""
for x in checks:
    summary+='| '+' | '.join(x[k].replace('|','/') for k in ('id','destination','status','ms','issues'))+' |\n'
(folder/'report.md').write_text(summary)
print(summary.splitlines()[2])
