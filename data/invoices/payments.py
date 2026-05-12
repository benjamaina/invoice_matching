"""
generate_test_payments.py

Can read invoices from:
  - A folder of PDF invoices  (--invoices path/to/pdfs/)
  - A CSV or Excel file       (--invoices path/to/invoices.csv)

Usage:
    python generate_test_payments.py --invoices /path/to/pdf/folder --out ./data
    python generate_test_payments.py --invoices ./data/invoices.csv  --out ./data
"""

import argparse
import os
import random
import re
import string
from datetime import timedelta
# import perse_
import pandas as pd
import os
import sys

# Add project root to Python path
PROJECT_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "../..")
)

sys.path.append(PROJECT_ROOT)

from app.core.pdf_extractor import parse_invoice_pdf
# ── loaders ───────────────────────────────────────────────────────────────────

def _load_from_pdfs(folder_path):
    """Walk a folder, parse every .pdf, return list of record dicts."""
    records = []
    pdf_files = [f for f in os.listdir(folder_path) if f.lower().endswith(".pdf")]

    if not pdf_files:
        raise ValueError(f"No PDF files found in: {folder_path}")

    print(f"  Found {len(pdf_files)} PDFs — parsing...")
    failed = 0
    for fname in pdf_files:
        fpath = os.path.join(folder_path, fname)
        try:
            r = parse_invoice_pdf(fpath)
            if r.get("amount_due"):          # skip if we couldn't get an amount
                records.append({
                    "invoice_number": r.get("invoice_number"),
                    "name":           r.get("bill_to"),
                    "amount":         r.get("amount_due"),
                    "date":           None,  # add date parsing to normalizer if needed
                })
        except Exception as e:
            failed += 1
            print(f"    ✗ {fname}: {e}")

    print(f"  → {len(records)} parsed OK, {failed} failed\n")
    return records


def _load_from_file(file_path):
    """Load invoices from CSV or Excel."""
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".csv":
        df = pd.read_csv(file_path)
    elif ext in (".xls", ".xlsx"):
        sheets = pd.read_excel(file_path, sheet_name=None)
        df = pd.concat(sheets.values(), ignore_index=True)
    else:
        raise ValueError(f"Unsupported format: {ext}")

    df.columns = df.columns.str.lower().str.strip()
    df = df.dropna(how="all")
    return _parse_structured(df)


def _find_col(df, aliases):
    for a in aliases:
        for c in df.columns:
            if a in c.lower():
                return c
    return None


def _normalize_amount(val):
    if pd.isna(val):
        return None
    try:
        return round(float(re.sub(r"[^\d.]", "", str(val))), 2)
    except ValueError:
        return None


def _parse_structured(df):
    inv_col    = _find_col(df, ["invoice", "inv #", "inv_num", "reference", "order id"])
    name_col   = _find_col(df, ["name", "bill to", "customer", "client"])
    amount_col = _find_col(df, ["amount", "total", "balance due", "payment"])
    date_col   = _find_col(df, ["date"])

    records = []
    for _, row in df.iterrows():
        amt = _normalize_amount(row[amount_col]) if amount_col else None
        if not amt:
            continue
        records.append({
            "invoice_number": str(row[inv_col]).strip() if inv_col else None,
            "name":           str(row[name_col]).strip() if name_col else None,
            "amount":         amt,
            "date":           row[date_col] if date_col else None,
        })
    return records


# ── noise helpers ─────────────────────────────────────────────────────────────

def _rand_date_offset(date, max_days=14):
    if pd.isna(date) or date is None:
        return None
    try:
        d = pd.to_datetime(date)
        delta = timedelta(days=random.randint(0, max_days) * random.choice([-1, 1]))
        return (d + delta).strftime("%Y-%m-%d")
    except Exception:
        return None


def _typo(name):
    if not name or random.random() > 0.4:
        return name
    words = name.split()
    if not words:
        return name
    w = random.choice(words)
    if len(w) < 2:
        return name
    chars = list(w)
    i = random.randint(0, len(w) - 2)
    chars[i], chars[i + 1] = chars[i + 1], chars[i]
    words[words.index(w)] = "".join(chars)
    return " ".join(words)


def _rand_ref():
    styles = [
        lambda: f"TRF-{''.join(random.choices(string.digits, k=7))}",
        lambda: f"WIRE{''.join(random.choices(string.digits, k=8))}{''.join(random.choices(string.ascii_uppercase, k=3))}",
        lambda: f"PAY/{''.join(random.choices(string.digits, k=6))}/{random.choice(string.ascii_uppercase)}",
        lambda: f"{''.join(random.choices(string.ascii_uppercase, k=3))}{random.randint(100000,999999)}",
    ]
    return random.choice(styles)()


# ── generators ────────────────────────────────────────────────────────────────

def gen_accounting_export(records, noise_rate=0.15):
    rows = []
    for r in records:
        inv  = r["invoice_number"] or ""
        name = r["name"] or ""
        amt  = r["amount"]
        if random.random() < noise_rate:
            inv = random.choice([inv[-4:] if len(inv) >= 4 else inv, f"INV-{inv}", inv.replace("-", "")])
            amt = round(amt + random.choice([-0.50, -1.00, 0.50, 1.00]), 2)
        rows.append({
            "payment_ref":    inv,
            "account_name":   name,
            "payment_amount": amt,
            "payment_date":   _rand_date_offset(r["date"], max_days=5),
            "notes":          random.choice(["", "partial", "advance", "final", ""]),
        })
    return pd.DataFrame(rows)


def gen_credit_card(records, noise_rate=0.25):
    rows = []
    for r in records:
        name = r["name"] or "UNKNOWN"
        amt  = r["amount"]
        parts = name.split()
        variants = [name, _typo(name)]
        if len(parts) >= 2:
            variants += [parts[-1], f"{parts[0][0]}. {parts[-1]}", name.upper()]
        if random.random() < noise_rate:
            amt = round(amt * random.uniform(1.015, 1.03), 2)
        rows.append({
            "transaction_id":   f"CC-{''.join(random.choices(string.digits, k=10))}",
            "cardholder_name":  random.choice(variants),
            "charged_amount":   amt,
            "transaction_date": _rand_date_offset(r["date"], max_days=3),
            "card_last4":       "".join(random.choices(string.digits, k=4)),
        })
    return pd.DataFrame(rows)


def gen_bank_wire(records, noise_rate=0.20):
    rows = []
    for r in records:
        inv = r["invoice_number"] or ""
        amt = r["amount"]
        if random.random() < noise_rate:
            sender_ref = _rand_ref()
        else:
            sender_ref = random.choice([f"INV{inv}", f"PAY-{inv}", inv, f"RE: {inv}", f"Invoice #{inv}"])
        rows.append({
            "wire_ref":   _rand_ref(),
            "sender_ref": sender_ref,
            "amount":     amt,
            "value_date": _rand_date_offset(r["date"], max_days=2),
            "bank_code":  f"{''.join(random.choices(string.ascii_uppercase, k=4))}{random.randint(10,99)}",
        })
    return pd.DataFrame(rows)


# ── main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--invoices", required=True,
                        help="Path to a PDF folder OR a CSV/Excel invoice file")
    parser.add_argument("--out",  default=".", help="Output directory")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    random.seed(args.seed)
    os.makedirs(args.out, exist_ok=True)

    print(f"Loading invoices from: {args.invoices}")

    # Auto-detect: folder = PDFs, file = CSV/Excel
    if os.path.isdir(args.invoices):
        records = _load_from_pdfs(args.invoices)
    else:
        records = _load_from_file(args.invoices)
        print(f"  → {len(records)} invoice records found\n")

    outputs = {
        "payments_accounting.csv":  gen_accounting_export(records),
        "payments_credit_card.csv": gen_credit_card(records),
        "payments_bank_wire.csv":   gen_bank_wire(records),
    }

    for fname, out_df in outputs.items():
        path = os.path.join(args.out, fname)
        out_df.to_csv(path, index=False)
        print(f"✓ {fname:35s} {len(out_df):>4} rows  →  {path}")

    print("\nDone. You now have all 3 datasets ready for matching.")


if __name__ == "__main__":
    main()