import pdfplumber

import re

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

        # Invoice number
        if re.search(r"#\s*\d+", line):
            match = re.search(r"#\s*(\d+)", line)
            if match:
                invoice_number = match.group(1)

        # Bill To — label and name are on SEPARATE lines but label has trailing content
        # e.g. "Bill To: Ship To:" then "Aaron Bergman 98103, Seattle,"
        if "bill to" in line.lower():
            for j in range(i + 1, min(i + 4, len(lines))):
                candidate = lines[j]
                # Name line starts with a letter, not a digit/symbol (filters addresses)
                if re.match(r"^[A-Za-z]", candidate) and "ship" not in candidate.lower():
                    bill_to = candidate.split("  ")[0].strip()  # trim inline address if any
                    break

        # Balance Due — value is on the SAME line: "Balance Due: $50.10"
        if "balance due" in line.lower():
            match = re.search(r"\$?([\d,]+\.\d{2})", line)
            if match:
                amount_due = match.group(1).replace(",", "")

    return {
        "bill_to": bill_to,
        "amount_due": float(amount_due) if amount_due else None,
        "invoice_number": invoice_number,
    }


if __name__ == "__main__":
    FILE_PATH = "/home/ben/invoice_matching/invoice_Aaron Bergman_36258.pdf"
    result = parse_invoice_pdf(FILE_PATH)
    print("result:", result)