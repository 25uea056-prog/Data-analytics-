#!/usr/bin/env python3
"""Runs validation cases and writes validation-results.csv with observed results + evidence."""
import os, sys, csv, subprocess, io, contextlib
sys.path.insert(0, os.path.dirname(__file__))
import pandas as pd
from clean_transactions import clean

SYN = "."; EV = "."
os.makedirs(SYN, exist_ok=True); os.makedirs(EV, exist_ok=True)
HDR = "order_id,date,region,category,quantity,unit_price,unit_cost,returned\n"
results = []
def rec(i, case, exp, obs, ok, ev):
    results.append(dict(test_id=i, test_case=case, expected=exp, observed=obs, pass_fail="PASS" if ok else "FAIL", evidence=ev))

# ---- T01 normal input: real practice file
c, q, d, r = clean("retail-sales-raw.csv", ".")
# independent cross-check using python csv module (no pandas)
rows = list(csv.DictReader(open("retail-sales-raw.csv", newline="")))
seen, exact = set(), 0
for x in rows:
    k = tuple(x.values())
    exact += k in seen; seen.add(k)
import datetime
def okdate(s):
    try: datetime.datetime.strptime(s, "%Y-%m-%d"); return True
    except ValueError: return False
uniq = {}
for x in rows: uniq.setdefault(tuple(x.values()), x)
bad_independent = sum(1 for x in uniq.values() if not okdate(x["date"]) or x["unit_price"].strip() == "")
exp = f"525 raw = 25 exact dups removed + 17 quarantined + 483 clean (independent csv-module count: {exact} dups, {bad_independent} bad rows)"
obs = f"{len(d)} dups removed, {len(q)} quarantined, {len(c)} clean; reconciliation={r.value[4]}"
ok = (len(d)==exact==25 and len(q)==bad_independent==17 and len(c)==483 and r.value[4]=="PASS")
rec("T01","Normal input (retail-sales-raw.csv)",exp,obs,ok,"T01_normal_run.txt; reconciliation.csv; quality_log.csv")

# ---- T02 missing / empty input (3 sub-cases)
open(f"{SYN}/empty_file.csv","w").close()
open(f"{SYN}/header_only.csv","w").write(HDR)
sub = []
for f in ["does_not_exist.csv", "empty_file.csv", "header_only.csv"]:
    p = subprocess.run([sys.executable,"clean_transactions.py",f,"tmp_out"],capture_output=True,text=True)
    sub.append((f, p.returncode, p.stdout.strip()))
open(f"{EV}/T02_missing_empty_input.txt","w").write("\n".join(f"{f} -> exit {rc} | {o}" for f,rc,o in sub))
ok = all(rc==1 and o.startswith("ERROR:") for _,rc,o in sub)
rec("T02","Missing / empty / header-only input","Script stops cleanly: exit code 1 and a readable ERROR message, no crash/traceback, no output files written",
    " ; ".join(f"{os.path.basename(f)} -> exit {rc}, {o}" for f,rc,o in sub), ok, "T02_missing_empty_input.txt")

# ---- T03 constraint violation (synthetic, labelled synthetic)
open(f"{SYN}/synthetic_constraint_violation.csv","w").write(HDR + "\n".join([
 "ORD-9001,2026-02-01,North,Office,3,80,50.00,0",       # valid
 "ORD-9002,2026-02-02,North,Office,-2,80,50.00,0",       # negative quantity
 "ORD-9003,2026-02-03,East,Home,2.5,120,60.00,0",        # fractional quantity
 "BAD-ID,2026-02-04,West,Home,1,120,60.00,0",            # malformed id
 "ORD-9005,2026-02-05,South,Moon,1,120,60.00,0",         # unknown category
 "ORD-9006,2026-02-06,South,Home,1,120,60.00,7",         # returned not 0/1
 "ORD-9007,2026-02-30,South,Home,1,120,60.00,0",         # impossible date
 "ORD-9008,2026-02-08,South,Home,1,-5,60.00,0",          # negative price
]) + "\n")
c3,q3,d3,r3 = clean(f"{SYN}/synthetic_constraint_violation.csv",".",prefix="T03_")
ok = len(c3)==1 and len(q3)==7 and c3.order_id.iloc[0]=="ORD-9001"
rec("T03","Constraint violation (synthetic file: 1 valid + 7 rows each breaking one rule)","1 row accepted (ORD-9001), 7 quarantined with the matching reason",
    f"{len(c3)} accepted ({', '.join(c3.order_id)}), {len(q3)} quarantined: " + " | ".join(f"{a}: {b}" for a,b in zip(q3.order_id,q3.reject_reason)), ok,
    "synthetic_constraint_violation.csv; T03_quarantine_rows.csv")

# ---- T04 same order_id, different content (synthetic)
open(f"{SYN}/synthetic_id_conflict.csv","w").write(HDR + "\n".join([
 "ORD-9101,2026-03-01,North,Office,3,80,50.00,0",
 "ORD-9101,2026-03-01,North,Office,3,80,50.00,0",   # exact dup -> removed
 "ORD-9102,2026-03-02,East,Home,2,120,60.00,0",
 "ORD-9102,2026-03-02,East,Home,9,120,60.00,0",     # same id, different qty -> quarantine both
]) + "\n")
c4,q4,d4,_ = clean(f"{SYN}/synthetic_id_conflict.csv",".",prefix="T04_")
ok = len(d4)==1 and len(c4)==1 and len(q4)==2
rec("T04","Duplicate order_id handling (synthetic): exact copy vs. conflicting copy","1 exact duplicate removed; both conflicting ORD-9102 rows quarantined (not silently deleted); ORD-9101 kept once",
    f"{len(d4)} removed, {len(c4)} clean ({', '.join(c4.order_id)}), {len(q4)} quarantined ({', '.join(q4.order_id)})", ok, "synthetic_id_conflict.csv; T04_quarantine_rows.csv; T04_quality_log.csv")

# ---- T05 category trimming + revenue formula
cc = pd.read_csv("clean_transactions.csv")
labels_ok = set(cc.category)=={"Electronics","Home","Accessories","Office"}
rev_ok = ((cc.quantity*cc.unit_price).where(cc.returned==0,0)-cc.line_revenue).abs().max()==0
ids_ok = cc.order_id.is_unique
rec("T05","Output integrity checks on clean_transactions.csv","4 clean category labels; line_revenue = qty x price (0 if returned); order_id unique; no blanks",
    f"categories={sorted(set(cc.category))}; revenue_formula_ok={rev_ok}; unique_ids={ids_ok}; blank_cells={int(cc.isna().sum().sum())}", labels_ok and rev_ok and ids_ok and cc.isna().sum().sum()==0,
    "clean_transactions.csv; quality_log.csv (8 category-trim entries)")

pd.DataFrame(results).to_csv("validation-results.csv", index=False)
print(pd.DataFrame(results)[["test_id","pass_fail","observed"]].to_string(index=False, max_colwidth=110))
