#!/usr/bin/env python3
"""Task 1 - Clean transaction records (Swynex Data Analyst Internship).

Usage: python clean_transactions.py [input_csv] [output_dir]
Raw input is never modified. Only pandas is required.
"""
import sys, os, re
import pandas as pd

EXPECTED_COLS = ["order_id","date","region","category","quantity","unit_price","unit_cost","returned"]
ID_PATTERN = re.compile(r"^ORD-\d{4}$")
VALID_REGIONS = {"North","South","East","West"}
VALID_CATEGORIES = {"Electronics","Home","Accessories","Office"}


def clean(input_path, output_dir, prefix=""):
    if not os.path.isfile(input_path):
        raise FileNotFoundError(f"Input file not found: {input_path}")
    if os.path.getsize(input_path) == 0:
        raise ValueError("Input file is empty (0 bytes)")
    raw = pd.read_csv(input_path, dtype=str, keep_default_na=False)
    if raw.empty:
        raise ValueError("Input file has a header but no data rows")
    missing_cols = [c for c in EXPECTED_COLS if c not in raw.columns]
    if missing_cols:
        raise ValueError(f"Missing required columns: {missing_cols}")
    raw = raw[EXPECTED_COLS].copy()
    raw.insert(0, "source_row", range(2, len(raw) + 2))  # row number in the CSV file (header = row 1)

    log = []  # quality log entries
    def add(step, rows, issue, action, detail=""):
        for _, r in rows.iterrows():
            log.append({"source_row": r.source_row, "order_id": r.order_id, "step": step,
                        "issue": issue, "action": action, "detail": detail})

    # STEP 1 - exact duplicates (keep first copy)
    content_cols = EXPECTED_COLS
    dup_mask = raw.duplicated(subset=content_cols, keep="first")
    dups = raw[dup_mask]
    add("1_exact_duplicate", dups, "Exact duplicate of an earlier row", "Removed (kept first copy)")
    work = raw[~dup_mask].copy()

    # STEP 1b - same order_id but different content (NOT removed - flagged)
    conflict = work[work.order_id.duplicated(keep=False)]
    add("1b_id_conflict", conflict, "Same order_id with different content", "Quarantined for review")

    # STEP 2 - strict checks / trimming
    work["category"] = work["category"].str.strip().str.title()
    work["region"] = work["region"].str.strip().str.title()
    work["order_id"] = work["order_id"].str.strip()
    parsed = pd.to_datetime(work["date"].str.strip(), format="%Y-%m-%d", errors="coerce")
    price = pd.to_numeric(work["unit_price"].str.strip(), errors="coerce")
    qty = pd.to_numeric(work["quantity"].str.strip(), errors="coerce")
    cost = pd.to_numeric(work["unit_cost"].str.strip(), errors="coerce")

    reasons = {i: [] for i in work.index}
    def flag(mask, text):
        for i in work.index[mask]:
            reasons[i].append(text)
    flag(work.order_id.isin(conflict.order_id), "conflicting duplicate order_id")
    flag(~work.order_id.str.match(ID_PATTERN), "malformed order_id")
    flag(parsed.isna(), "invalid date")
    flag(price.isna() | (price <= 0), "missing or non-positive unit_price")
    flag(qty.isna() | (qty <= 0) | (qty % 1 != 0), "invalid quantity")
    flag(cost.isna() | (cost < 0), "invalid unit_cost")
    flag(~work.returned.str.strip().isin(["0","1"]), "returned not 0/1")
    flag(~work.region.isin(VALID_REGIONS), "unknown region")
    flag(~work.category.isin(VALID_CATEGORIES), "unknown category")

    bad = pd.Series({i: bool(v) for i, v in reasons.items()})
    quarantine = work[bad].copy()
    quarantine["reject_reason"] = ["; ".join(reasons[i]) for i in quarantine.index]
    for _, r in quarantine.iterrows():
        log.append({"source_row": r.source_row, "order_id": r.order_id, "step": "2_quarantine",
                    "issue": r.reject_reason, "action": "Quarantined (excluded from clean CSV)", "detail": f"date='{r.date}' unit_price='{r.unit_price}'"})

    # category label fixes (logged only for accepted rows that actually changed)
    orig_cat = raw.set_index("source_row").category
    good = work[~bad].copy()
    changed = good[good.source_row.map(orig_cat) != good.category]
    for _, r in changed.iterrows():
        log.append({"source_row": r.source_row, "order_id": r.order_id, "step": "2_trim_category",
                    "issue": f"Category label '{orig_cat[r.source_row]}' had whitespace/case problem",
                    "action": f"Standardised to '{r.category}'", "detail": ""})

    # STEP 3 - clean output + revenue
    good["date"] = parsed[~bad].dt.strftime("%Y-%m-%d")
    good["quantity"] = qty[~bad].astype(int)
    good["unit_price"] = price[~bad]
    good["unit_cost"] = cost[~bad]
    good["returned"] = good["returned"].str.strip().astype(int)
    good["line_revenue"] = (good.quantity * good.unit_price).where(good.returned == 0, 0.0).round(2)
    clean_df = good[["order_id","date","region","category","quantity","unit_price","unit_cost","returned","line_revenue"]].reset_index(drop=True)

    # reconciliation
    rec = pd.DataFrame([
        ("raw rows read", len(raw)),
        ("exact duplicates removed", len(dups)),
        ("rows quarantined", len(quarantine)),
        ("clean rows accepted", len(clean_df)),
        ("check: duplicates + quarantined + clean == raw", "PASS" if len(dups)+len(quarantine)+len(clean_df)==len(raw) else "FAIL"),
        ("returned rows in clean (revenue = 0)", int((clean_df.returned==1).sum())),
        ("total line_revenue (valid, non-returned)", round(float(clean_df.line_revenue.sum()),2)),
    ], columns=["metric","value"])

    os.makedirs(output_dir, exist_ok=True)
    clean_df.to_csv(os.path.join(output_dir,prefix+"clean_transactions.csv"), index=False)
    quarantine.drop(columns=[]).to_csv(os.path.join(output_dir,prefix+"quarantine_rows.csv"), index=False)
    pd.DataFrame(log, columns=["source_row","order_id","step","issue","action","detail"]).sort_values(["source_row","step"]).to_csv(os.path.join(output_dir,prefix+"quality_log.csv"), index=False)
    rec.to_csv(os.path.join(output_dir,prefix+"reconciliation.csv"), index=False)
    return clean_df, quarantine, dups, rec


if __name__ == "__main__":
    inp = sys.argv[1] if len(sys.argv) > 1 else "retail-sales-raw.csv"
    out = sys.argv[2] if len(sys.argv) > 2 else "."
    try:
        c, q, d, rec = clean(inp, out)
    except (FileNotFoundError, ValueError) as e:
        print(f"ERROR: {e}")
        sys.exit(1)
    print(rec.to_string(index=False))
