import pandas as pd
import os


# ----------------------------
# LOADERS
# ----------------------------

def load_csv(path):
    return pd.read_csv(path)


def load_excel(path):
    return pd.read_excel(path, engine="openpyxl")


# ----------------------------
# SAVERS
# ----------------------------

def save_csv(df, path):
    df.to_csv(path, index=False)


def save_excel(df, path):
    df.to_excel(path, index=False)


# ----------------------------
# CONVERTER (clean version)
# ----------------------------

def convert_file(input_path, output_path):
    _, in_ext = os.path.splitext(input_path)
    _, out_ext = os.path.splitext(output_path)

    in_ext = in_ext.lower()
    out_ext = out_ext.lower()

    if in_ext == ".csv":
        df = load_csv(input_path)
    elif in_ext in [".xls", ".xlsx"]:
        df = load_excel(input_path)
    else:
        raise ValueError("Unsupported input format")

    if out_ext == ".csv":
        save_csv(df, output_path)
    elif out_ext in [".xls", ".xlsx"]:
        save_excel(df, output_path)
    else:
        raise ValueError("Unsupported output format")

    return df