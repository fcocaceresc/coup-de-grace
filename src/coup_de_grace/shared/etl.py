import pandas as pd


def is_missing(value):
    if pd.isna(value):
        return True
    if isinstance(value, str):
        return value.strip() == ""
    return False
