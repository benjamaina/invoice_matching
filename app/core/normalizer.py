import pandas as pd
import os
import re
from rapidfuzz import fuzz
from datetime import datetime


# ── 1. CANONICAL COLUMN ALIASES ─────────────────────────────────────────────
# Maps whatever the file calls things → our internal names
COLUMN_ALIASES = {
    "invoice_number": ["invoice", "invoice #", "invoice no", "inv #", "inv no",
                       "invoice_number", "inv_num", "reference", "ref", "ref #",
                       "transaction ref", "payment ref", "order id"],
    "amount":         ["amount", "total", "balance due", "payment amount",
                       "amount due", "value", "sum", "paid", "payment"],
    "name":           ["name", "bill to", "customer", "client", "payer",
                       "account name", "beneficiary", "sender", "from"],
    "date":           ["date", "invoice date", "payment date", "transaction date",
                       "value date", "posted date"],
}


def normalize_columns(df):
    """Rename columns to canonical names based on aliases."""
    rename_map = {}
    for canonical, aliases in COLUMN_ALIASES.items():
        for col in df.columns:
            if col.lower().strip() in aliases:
                rename_map[col] = canonical
                break
    return df.rename(columns=rename_map)


# ── 2. FIELD NORMALIZERS ─────────────────────────────────────────────────────

def normalize_amount(val):
    """'$1,234.50' → 1234.50"""
    if pd.isna(val):
        return None
    cleaned = re.sub(r"[^\d.]", "", str(val))
    try:
        return round(float(cleaned), 2)
    except ValueError:
        return None


def normalize_name(val):
    """'AARON BERGMAN  ' → 'aaron bergman'"""
    if pd.isna(val) or str(val).strip() == "":
        return None
    # strip address fragments that sometimes leak in (digits, commas after name)
    name = re.sub(r"\d.*$", "", str(val))
    return re.sub(r"\s+", " ", name).strip().lower()


def normalize_invoice_number(val):
    """Strips spaces/dashes/prefixes → comparable string. 'INV-36258' → '36258'"""
    if pd.isna(val):
        return None
    digits = re.sub(r"\D", "", str(val))
    return digits if digits else str(val).strip().lower()


def normalize_date(val):
    """Try multiple date formats → datetime or None."""
    if pd.isna(val):
        return None
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%d/%m/%Y", "%b %d %Y",
                "%d-%m-%Y", "%Y%m%d", "%m-%d-%Y"):
        try:
            return datetime.strptime(str(val).strip(), fmt)
        except ValueError:
            continue
    return None


def clean_dataframe(df):
    df = normalize_columns(df)
    if "amount" in df.columns:
        df["amount"] = df["amount"].apply(normalize_amount)
    if "name" in df.columns:
        df["name"] = df["name"].apply(normalize_name)
    if "invoice_number" in df.columns:
        df["invoice_number"] = df["invoice_number"].apply(normalize_invoice_number)
    if "date" in df.columns:
        df["date"] = df["date"].apply(normalize_date)
    return df


# ── 3. LOADER (your existing code, extended) ─────────────────────────────────

# def load_structured_data(file_path):
#     if not os.path.exists(file_path):
#         raise FileNotFoundError(file_path)
#     ext = os.path.splitext(file_path)[1].lower()
#     if ext == ".csv":
#         df = pd.read_csv(file_path)
#     elif ext in [".xls", ".xlsx"]:
#         sheets = pd.read_excel(file_path, sheet_name=None)
#         df = pd.concat(sheets.values(), ignore_index=True)
#     else:
#         raise ValueError(f"Unsupported format: {ext}")
#     df.columns = df.columns.str.lower().str.strip()
#     df = df.dropna(how="all")
#     return clean_dataframe(df)


