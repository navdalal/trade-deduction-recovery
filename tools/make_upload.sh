#!/usr/bin/env bash
# Build the scored upload copy from the committed HEAD (never the working tree) and check the scorer limits.
set -euo pipefail
OUT=${1:-../upload}
FILES="README.md evidence/HEADLINES.md evidence/01_data_pipeline.md evidence/02_governance.md evidence/03_ml_genai.md
evidence/04_ops_genie_app.md DECISIONS.md EVAL_PROTOCOL.md BUILD_LOG.md CLAUDE.md databricks.yml resources/job.yml
resources/pipeline.yml resources/app.yml src/pipeline/gold.sql src/governance/governance.sql src/ai/draft_disputes.sql
src/ai/evaluate_drafts.py src/serve/lakebase_sync.py"
rm -rf "$OUT"; mkdir -p "$OUT"
git archive HEAD $FILES | tar -x -C "$OUT"
python3 - "$OUT" <<'PY'
import os, sys
root = sys.argv[1]; files = [os.path.join(d, f) for d, _, fs in os.walk(root) for f in fs]
sizes = {os.path.relpath(f, root): len(open(f, encoding="utf-8").read()) for f in files}
for f, n in sorted(sizes.items()): print(f"{n:6d}  {f}")
total, big = sum(sizes.values()), [f for f, n in sizes.items() if n > 9000]
print(f"{len(sizes)} files, {total} chars; over 9k: {big or 'none'}")
sys.exit(0 if len(sizes) <= 30 and total <= 90000 and not big else 1)
PY
