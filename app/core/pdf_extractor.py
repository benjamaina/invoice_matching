import pdfplumber
import re
import json
import os
from multiprocessing import Pool, cpu_count


def extract_pdf_text(file_path):
    text = ""
    with pdfplumber.open(file_path) as pdf:
        for page in pdf.pages:
            text += page.extract_text() or ""
    return text


def parse_invoice_pdf(file_path):
    text = extract_pdf_text(file_path)
    lines = [line.strip() for line in text.split("\n") if line.strip()]

    bill_to = None
    invoice_number = None
    amount_due = None

    for i, line in enumerate(lines):
        if re.search(r"#\s*\d+", line):
            match = re.search(r"#\s*(\d+)", line)
            if match:
                invoice_number = match.group(1)

        if "bill to" in line.lower():
            for j in range(i + 1, min(i + 4, len(lines))):
                candidate = lines[j]
                if re.match(r"^[A-Za-z]", candidate) and "ship" not in candidate.lower():
                    bill_to = candidate.split("  ")[0].strip()
                    break

        if "balance due" in line.lower():
            match = re.search(r"\$?([\d,]+\.\d{2})", line)
            if match:
                amount_due = match.group(1).replace(",", "")

    return {
        "bill_to":        bill_to,
        "amount_due":     float(amount_due) if amount_due else None,
        "invoice_number": invoice_number,
    }


def _safe_parse(file_path):
    """Wrapper so multiprocessing can handle individual failures gracefully."""
    try:
        result = parse_invoice_pdf(file_path)
        result["_source_file"] = os.path.basename(file_path)
        return result
    except Exception as e:
        return {"_source_file": os.path.basename(file_path), "_error": str(e)}


def parse_pdf_folder(folder_path, cache_path=None):
    """
    Parse all PDFs in a folder. If cache_path is given:
      - Load from cache if it exists (instant)
      - Otherwise parse all PDFs in parallel and save cache

    Usage:
        records = parse_pdf_folder("/path/to/pdfs", cache_path="data/invoices_cache.json")
    """
    # ── serve from cache if available ────────────────────────────────────────
    if cache_path and os.path.exists(cache_path):
        print(f"  Loading from cache: {cache_path}")
        with open(cache_path) as f:
            records = json.load(f)
        print(f"  → {len(records)} records (cached)\n")
        return records

    # ── find all PDFs ─────────────────────────────────────────────────────────
    pdf_files = [
        os.path.join(folder_path, f)
        for f in os.listdir(folder_path)
        if f.lower().endswith(".pdf")
    ]
    if not pdf_files:
        raise ValueError(f"No PDFs found in: {folder_path}")

    print(f"  Parsing {len(pdf_files)} PDFs across {cpu_count()} CPU cores...")

    # ── parallel parse ────────────────────────────────────────────────────────
    with Pool(processes=cpu_count()) as pool:
        results = pool.map(_safe_parse, pdf_files)

    # ── filter out failures ───────────────────────────────────────────────────
    failed  = [r for r in results if "_error" in r]
    records = [r for r in results if "_error" not in r and r.get("amount_due")]

    if failed:
        print(f"  ✗ {len(failed)} failed (no amount extracted or parse error)")
    print(f"  → {len(records)} records parsed OK\n")

    # ── save cache ────────────────────────────────────────────────────────────
    if cache_path:
        os.makedirs(os.path.dirname(cache_path) or ".", exist_ok=True)
        with open(cache_path, "w") as f:
            json.dump(records, f, indent=2)
        print(f"  Cache saved → {cache_path}")
        print(f"  (future runs will skip PDF parsing entirely)\n")

    return records