#!/usr/bin/env bash
# Regenerate every file in this folder from the example inputs. Run from the repo root.
set -euo pipefail
cd "$(dirname "$0")"
S=../../skills
F=../../tests/fixtures
rm -rf seed && mkdir -p seed
cp $S/seed-model/assumptions.example.json seed/assumptions.json
cp $S/seed-market/market.example.json seed/market.json
cp $S/seed-plan/company.example.json seed/company.json
cp $S/seed-updates/metrics.example.json seed/metrics.json
python3 $S/seed-scout/scout.py analyze --from-file $F/scout-reviews.json > scout-report.md
python3 $S/seed-model/model.py run --assumptions seed/assumptions.json --write > model-summary.txt
python3 $S/seed-model/model.py scenarios --assumptions seed/assumptions.json > scenarios.txt
python3 $S/seed-model/model.py sensitivity --assumptions seed/assumptions.json > sensitivity.txt
python3 $S/seed-market/market.py size --file seed/market.json --write > /dev/null
python3 $S/seed-plan/plan.py build --dir seed --write > /dev/null 2>&1
python3 $S/seed-deck/deck.py build --dir seed --out deck.html > /dev/null
python3 $S/seed-terms/terms.py round --pre 8m --raise 2m --pool 10 --shares 9m --safe Angel=500k@10m:20 > round.txt
python3 $S/seed-terms/terms.py waterfall --cap-table $F/cap-table.json --exit 5m --exit 50m > waterfall.txt
python3 $S/seed-terms/terms.py scan $F/term-sheet-tough.txt > term-sheet-scan.txt || true
python3 $S/seed-updates/update.py write --metrics seed/metrics.json > investor-update.md
python3 $S/seed-yc/yc.py review $S/seed-yc/yc.example.md > yc-review.txt
mv seed/plan.md plan.md && mv seed/market.md market.md && rm -rf seed
echo "regenerated examples/tiffinly"
