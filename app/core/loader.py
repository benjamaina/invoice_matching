import pandas as pd
import os


def load_structured_data(file_path):
    if not os.path.exists(file_path):
        raise FileNotFoundError(file_path)

    ext = os.path.splitext(file_path)[1].lower()

    if ext == ".csv":
        df = pd.read_csv(file_path)

    elif ext in [".xls", ".xlsx"]:
        sheets = pd.read_excel(file_path, sheet_name=None)
        df = pd.concat(sheets.values(), ignore_index=True)

    else:
        raise ValueError(f"Unsupported format: {ext}")

    df.columns = df.columns.str.lower().str.strip()
    df = df.dropna(how="all")

    return df