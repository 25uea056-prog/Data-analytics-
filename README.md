# Task 1 – Clean Transaction Records
**Project:** Retail profitability (simulated) · **Program:** Swynex Data Analyst Internship · **Input:** `retail-sales-raw.csv` (fictional practice data, 525 rows × 8 fields)

All files are in one folder (flat layout) so they can be uploaded to GitHub in one step.

## 1. Workflow (original → output)
```
retail-sales-raw.csv   (never modified)
        │  clean_transactions.py
        ▼
 1. Remove exact duplicate rows (keep first copy)          → 25 removed
 2. Strict date parse (YYYY-MM-DD), price/qty/cost/ID/etc. checks
    Trim + standardise category labels                      → 8 labels fixed
    Quarantine rows that fail any check                     → 17 quarantined
 3. line_revenue = quantity × unit_price (non-returned; 0 if returned)
        ▼
clean_transactions.csv   483 rows  (the Clean CSV)
quarantine_rows.csv      17 rows + reject_reason
quality_log.csv          50 entries (one per change, with source row number)
reconciliation.csv       525 = 25 + 17 + 483  ✔
```

## 2. What was found (duplicate IDs, invalid dates, missing prices)
| Issue | Count | Treatment |
|---|---|---|
| Exact duplicate rows (same order_id **and** all fields) | 25 | Removed, first copy kept |
| order_ids with conflicting content (same ID, different data) | 0 | Rule built in & tested on synthetic data (T04) |
| Invalid dates (`invalid-date`) | 12 in raw (10 after dedupe) | Quarantined |
| Missing `unit_price` | 10 in raw (8 after dedupe) | Quarantined (price NOT guessed) |
| Rows with both problems | 1 (ORD-0086) | Quarantined once, both reasons listed |
| Category labels with trailing space / lower case (`home `, `electronics `…) | 8 | Trimmed and title-cased |

Totals: 525 raw − 25 duplicates − 17 quarantined = **483 clean rows**. Valid non-returned revenue = **699,180.00** (39 returned rows kept with line_revenue = 0).

## 3. Validation (see `validation-results.csv`)
| ID | Case | Result | Evidence file(s) |
|---|---|---|---|
| T01 | Normal input – counts cross-checked with an independent `csv`-module count | PASS | `T01_normal_run.txt`, `reconciliation.csv` |
| T02 | Missing file / empty file / header-only file → clean error, exit code 1 | PASS | `T02_missing_empty_input.txt`, `empty_file.csv`, `header_only.csv` |
| T03 | Constraint violation – synthetic file with 7 rule-breaking rows → all quarantined with correct reason | PASS | `synthetic_constraint_violation.csv`, `T03_*.csv` |
| T04 | Same order_id with different content (synthetic) → both quarantined, exact copy removed | PASS | `synthetic_id_conflict.csv`, `T04_*.csv` |
| T05 | Output integrity – 4 clean category labels, unique IDs, revenue formula, no blanks | PASS | `clean_transactions.csv`, `quality_log.csv` |

All results come from running `run_validation.py` (log: `run_validation_log.txt`). Synthetic inputs (`synthetic_*.csv`, `empty_file.csv`, `header_only.csv`) are labelled synthetic and contain no real data.

## 4. How to reproduce
Put all files in one folder, then:
```bash
pip install pandas          # Python 3.9+
python clean_transactions.py retail-sales-raw.csv .
python run_validation.py
```

## 5. Assumptions & decisions
- Raw file is read as text (`dtype=str`) so IDs/blank prices are not silently converted.
- "Duplicate" = all 8 fields identical. Rows with equal amounts but different order IDs are distinct transactions and are kept.
- Only `YYYY-MM-DD` is accepted as a valid date; anything else (including impossible dates like 2026-02-30) is quarantined.
- Missing prices are quarantined, not imputed – the real price is unknown.
- Allowed values (from the practice data): regions North/South/East/West; categories Electronics/Home/Accessories/Office; quantity positive integer; unit_cost ≥ 0; returned ∈ {0,1}; order_id format `ORD-####`.
- Returned orders are kept in the clean CSV with `line_revenue = 0` so they can still be analysed later.

## 6. Limitations
- Quarantined rows (17) are excluded, not repaired; a business owner would need to supply correct dates/prices.
- Allowed-value lists are inferred from this practice file; new categories/regions would be quarantined until added.
- Data is fictional; no personal or confidential information is included.
