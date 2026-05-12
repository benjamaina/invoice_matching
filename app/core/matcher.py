import pandas as pd
from rapidfuzz import fuzz
import time
import re


# ── normalizers (run ONCE before matching, not inside the loop) ───────────────

def _norm_amount(val):
    if pd.isna(val) or val is None:
        return None
    try:
        return round(float(re.sub(r"[^\d.]", "", str(val))), 2)
    except ValueError:
        return None


def _norm_name(val):
    if not val or str(val).strip() == "":
        return None
    name = re.sub(r"\d.*$", "", str(val))
    return re.sub(r"\s+", " ", name).strip().lower()


def _norm_invoice(val):
    if not val or str(val) in ("None", "nan"):
        return None
    digits = re.sub(r"\D", ""   , str(val))
    return digits if digits else str(val).strip().lower()


def _prepare(df):
    """Add normalised columns to a dataframe once, before matching."""
    df = df.copy()
    # find whichever column holds each concept
    def find(aliases):
        for a in aliases:
            for c in df.columns:
                if a in c.lower():
                    return c
        return None

    amt_col  = find(["amount", "total", "balance", "charged", "payment"])
    name_col = find(["name", "bill to", "customer", "client", "cardholder", "account"])
    inv_col  = find(["invoice", "inv", "ref", "payment_ref", "sender_ref", "order"])
    date_col = find(["date"])

    if inv_col:
        sample = df[inv_col].dropna().astype(str).head(10)
        looks_like_dates = sample.str.match(r"^\d{6,8}$").mean() > 0.5
        if looks_like_dates:
            inv_col = None 

    df["_amount"]  = df[amt_col].apply(_norm_amount)  if amt_col  else None
    df["_name"]    = df[name_col].apply(_norm_name)   if name_col else None
    df["_invoice"] = df[inv_col].apply(_norm_invoice) if inv_col  else None
    df["_date"]    = pd.to_datetime(df[date_col], errors="coerce") if date_col else None

    return df


# ── scoring (operates on pre-normalised values only) ─────────────────────────

def _score(inv, pay):
    inv_num = inv["_invoice"]
    pay_num = pay["_invoice"]
    inv_amt = inv["_amount"]
    pay_amt = pay["_amount"]
    inv_name = inv["_name"]
    pay_name = pay["_name"]

    amounts_match = (
        inv_amt is not None and pay_amt is not None
        and abs(inv_amt - pay_amt) <= 0.02
    )

    if inv_num and pay_num and inv_num == pay_num:
        return 95, "invoice_number_exact"

    if inv_num and pay_num:
        sim = fuzz.partial_ratio(inv_num, pay_num)

    if sim >= 92 and len(inv_num) >= 4 and len(pay_num) >= 4:
        return 85, f"invoice_number_fuzzy({sim})"

    if amounts_match and inv_name and pay_name:
        sim = fuzz.token_sort_ratio(inv_name, pay_name)
        if sim >= 70:
            return 60 + int(sim * 0.3), f"amount+name_fuzzy({sim})"

    if amounts_match:
        return 35, "amount_only"

    return 0, "no_match"


# ── indexed matcher ───────────────────────────────────────────────────────────

def match_invoices(invoices_df, payments_df, threshold=80):
    invoices_df = _prepare(invoices_df)
    payments_df = _prepare(payments_df)

    # convert to dicts ONCE — avoids itertuples namedtuple field name issues
    payment_records = payments_df.to_dict(orient="records")

    # build amount index
    amount_index = {}
    for pay in payment_records:
        amt = pay.get("_amount")
        if amt is None:
            continue
        key = round(amt, 2)
        amount_index.setdefault(key, []).append(pay)

    # build invoice-number index
    inv_num_index = {}
    for pay in payment_records:
        num = pay.get("_invoice")
        if num:
            inv_num_index.setdefault(num, []).append(pay)

    results = []

    for inv_dict in invoices_df.to_dict(orient="records"):
        best_score, best_method, best_pay = 0, "no_match", None
        candidates = {}

        inv_num = inv_dict.get("_invoice")
        if inv_num and inv_num in inv_num_index:
            for p in inv_num_index[inv_num]:
                candidates[id(p)] = p

        inv_amt = inv_dict.get("_amount")
        if inv_amt is not None:
            for key in amount_index:
                if abs(key - inv_amt) <= 1.00:
                    for p in amount_index[key]:
                        candidates[id(p)] = p

        for pay_dict in candidates.values():
            score, method = _score(inv_dict, pay_dict)
            if score > best_score:
                best_score, best_method, best_pay = score, method, pay_dict

        results.append({
            "invoice_number":      inv_dict.get("_invoice"),
            "invoice_name":        inv_dict.get("_name"),
            "invoice_amount":      inv_dict.get("_amount"),
            "matched_payment_ref": best_pay.get("_invoice") if best_pay else None,
            "matched_name":        best_pay.get("_name")    if best_pay else None,
            "matched_amount":      best_pay.get("_amount")  if best_pay else None,
            "score":               best_score,
            "method":              best_method,
            "status":              "matched" if best_score >= threshold
                                   else "review" if best_score > 0
                                   else "unmatched",
        })

    return pd.DataFrame(results).sort_values("score", ascending=False)

# ── test ───────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import sys, os
    sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))
    from app.core.pdf_extractor import parse_pdf_folder

    PAYMENTS_PATH = "/home/ben/invoice_matching/data/invoices/payments_accounting.csv"
    CUSTOMER_PATH = "/home/ben/invoice_matching/data/invoices/invoices.xlsx"
    CACHE_PATH    = "/home/ben/invoice_matching/data/invoices/invoices_cache.json"

    start = time.time()
    payments_df = pd.read_csv(PAYMENTS_PATH)

    print("=== TEST 1: PDFs vs payments (should be ~100% match - sanity check) ===")
    pdf_records = parse_pdf_folder(
        "/home/ben/Desktop/pdfs/Sample-Pdf-invoices-main/1000+ PDF_Invoice_Folder",
        cache_path=CACHE_PATH
    )
    pdf_df = pd.DataFrame(pdf_records).rename(columns={"bill_to": "name", "amount_due": "amount"})
    pdf_matches = match_invoices(pdf_df, payments_df)
    pdf_matched = (pdf_matches["status"] == "matched").sum()
    print(f"  Matched: {pdf_matched}/{len(pdf_matches)} ({100*pdf_matched/len(pdf_matches):.1f}%)")

    print("\n=== TEST 2: Customer Excel vs payments (should be ~0% - real test) ===")
    customer_df = pd.read_excel(CUSTOMER_PATH)
    cust_matches = match_invoices(customer_df, payments_df)
    cust_matched = (cust_matches["status"] == "matched").sum()
    cust_review  = (cust_matches["status"] == "review").sum()
    print(f"  Matched: {cust_matched}/{len(cust_matches)} ({100*cust_matched/len(cust_matches):.1f}%)")
    print(f"  Review:  {cust_review}/{len(cust_matches)}")
    print(f"  Completed in {time.time() - start:.2f}s")
    print(cust_matches.head(10))


# if __name__ == "__main__":
    # import sys, os
    # sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))
    # from app.core.pdf_extractor import parse_pdf_folder

    # PDF_FOLDER    = "/home/ben/Desktop/pdfs/Sample-Pdf-invoices-main/1000+ PDF_Invoice_Folder"
    # PAYMENTS_PATH = "/home/ben/invoice_matching/data/invoices/payments_accounting.csv"
    # CUSTOMER_PATH = "/home/ben/invoice_matching/data/invoices/invoices.xlsx"
    # CACHE_PATH    = "/home/ben/invoice_matching/data/invoices/invoices_cache.json"

    # start = time.time()

    # pdf_records = parse_pdf_folder(PDF_FOLDER, cache_path=CACHE_PATH)
    # invoices_df = pd.DataFrame(pdf_records).rename(columns={
    #     "bill_to": "name", "amount_due": "amount"
    # })

    # payments_df = pd.read_csv(PAYMENTS_PATH)
    # matches_df  = match_invoices(invoices_df, payments_df)

    # print(f"Matching completed in {time.time() - start:.2f}s")
    # print(matches_df.head(20))