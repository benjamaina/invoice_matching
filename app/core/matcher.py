# main matching logic
# rule engine
# fuzzy matching
import pandas as pd
from rapidfuzz import fuzz
import time


def score_match(invoice_row, payment_row):
    """
    Returns (score 0-100, method string).
    Higher = more confident match.
    """
    inv_num_i = invoice_row.get("invoice_number")
    inv_num_p = payment_row.get("invoice_number")
    amount_i  = invoice_row.get("amount")
    amount_p  = payment_row.get("amount")
    name_i    = invoice_row.get("name")
    name_p    = payment_row.get("name")
    date_i    = invoice_row.get("date")
    date_p    = payment_row.get("date")

    # Amounts must be within $0.02 to count at all (rounding tolerance)
    amounts_match = (
        amount_i is not None and amount_p is not None
        and abs(amount_i - amount_p) <= 0.02
    )

    # Invoice number exact match → very high confidence
    if inv_num_i and inv_num_p and inv_num_i == inv_num_p:
        return 95, "invoice_number_exact"

    # Invoice number fuzzy (handles 'INV36258' vs '36258')
    if inv_num_i and inv_num_p:
        inv_sim = fuzz.partial_ratio(inv_num_i, inv_num_p)
        if inv_sim >= 85:
            return 85, f"invoice_number_fuzzy({inv_sim})"

    # Amount + name fuzzy
    if amounts_match and name_i and name_p:
        name_sim = fuzz.token_sort_ratio(name_i, name_p)
        if name_sim >= 70:
            score = 60 + int(name_sim * 0.3)  # 60–90 range
            return score, f"amount+name_fuzzy({name_sim})"

    # Amount + date proximity (within 30 days)
    if amounts_match and date_i and date_p:
        day_diff = abs((date_i - date_p).days)
        if day_diff <= 30:
            date_score = max(0, 30 - day_diff)   # closer = better
            score = 50 + date_score               # 50–80 range
            return score, f"amount+date(±{day_diff}d)"

    # Amount only — low confidence, flag for review
    if amounts_match:
        return 35, "amount_only"

    return 0, "no_match"


def match_invoices(invoices_df, payments_df, threshold=80):
    """
    Match every invoice row against all payment rows.
    Returns a DataFrame of matches above threshold.
    """
    results = []

    for _, inv in invoices_df.iterrows():
        best_score = 0
        best_method = "no_match"
        best_payment = None

        for _, pay in payments_df.iterrows():
            score, method = score_match(inv.to_dict(), pay.to_dict())
            if score > best_score:
                best_score = score
                best_method = method
                best_payment = pay

        results.append({
            "invoice_number":     inv.get("invoice_number"),
            "invoice_name":       inv.get("name"),
            "invoice_amount":     inv.get("amount"),
            "invoice_date":       inv.get("date"),
            "matched_payment_ref": best_payment.get("invoice_number") if best_payment is not None else None,
            "matched_name":       best_payment.get("name") if best_payment is not None else None,
            "matched_amount":     best_payment.get("amount") if best_payment is not None else None,
            "score":              best_score,
            "method":             best_method,
            "status":             "matched" if best_score >= threshold else "review" if best_score > 0 else "unmatched",
        })

    return pd.DataFrame(results).sort_values("score", ascending=False)

# data paths
invoices_path = "/home/ben/Desktop/pdfs/Sample-Pdf-invoices-main/1000+ PDF_Invoice_Folder"
payments_paths = "/home/ben/invoice_matching/data/invoices/payments_accounting.csv"
customer_data_pah = "/home/ben/invoice_matching/data/invoices/invoices.xlsx"

# time the matching process
start_time = time.time()
invoices_df = pd.read_excel(customer_data_pah)
payments_df = pd.read_csv(payments_paths)
matches_df = match_invoices(invoices_df, payments_df)
end_time = time.time()
print(f"Matching completed in {end_time - start_time:.2f} seconds")
# # test
# if __name__ == "__main__":
#     invoices_df = pd.read_excel(customer_data_pah)
#     payments_df = pd.read_csv(payments_paths)

#     matches_df = match_invoices(invoices_df, payments_df)
#     print(matches_df.head(20))