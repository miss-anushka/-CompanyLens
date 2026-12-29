"""Load and validate company records from a CSV file using Pandas."""

from pathlib import Path
import argparse
import pandas as pd

# Default location: CompanyLens/data/companies.csv
DEFAULT_CSV = Path(__file__).resolve().parent.parent / "data" / "companies.csv"

REQUIRED_COLUMNS = [
    "company_number", "name", "old_name", "state",
    "incorporated", "status", "paid_up_capital_inr"
]


def load_companies(csv_path=DEFAULT_CSV):
    """Return a list of validated company dictionaries."""
    # Keep identifiers as strings and read empty CSV cells as empty strings.
    df = pd.read_csv(csv_path, dtype=str, keep_default_na=False,
                     encoding="utf-8-sig")

    df.columns = df.columns.str.strip()
    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]

    if missing:
        raise ValueError(f"Missing required columns: {', '.join(missing)}")

    if df.empty:
        raise ValueError("The CSV contains no company records.")

    df = df[REQUIRED_COLUMNS].copy()

    # Trim whitespace, but preserve legal names and their capitalization.
    for col in REQUIRED_COLUMNS:
        df[col] = df[col].str.strip()

    df["company_number"] = df["company_number"].str.upper()

    # Former names may be empty. All other fields are required.
    for col in REQUIRED_COLUMNS:
        if col != "old_name" and df[col].eq("").any():
            raise ValueError(f"Missing values in required column: {col}")

    # Only company numbers must be unique. Company names can repeat.
    duplicates = df["company_number"].duplicated(keep=False)

    if duplicates.any():
        ids = df.loc[duplicates, "company_number"].unique()
        raise ValueError(f"Duplicate company numbers: {', '.join(ids)}")

    # Validate incorporation dates and preserve the ISO date format.
    dates = pd.to_datetime(df["incorporated"], format="%Y-%m-%d",
                           errors="coerce")

    if dates.isna().any():
        raise ValueError("Invalid incorporation date; expected YYYY-MM-DD.")

    df["incorporated"] = dates.dt.strftime("%Y-%m-%d")

    # Paid-up capital must be a non-negative, whole number of rupees.
    if not df["paid_up_capital_inr"].str.fullmatch(r"[0-9]+").all():
        raise ValueError("Paid-up capital must be a non-negative integer.")

    df["paid_up_capital_inr"] = df["paid_up_capital_inr"].map(int)

    # Each dictionary is a complete company record, not a search key.
    return df.to_dict(orient="records")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Validate a company CSV.")
    parser.add_argument("csv_path", nargs="?", default=DEFAULT_CSV)
    args = parser.parse_args()

    companies = load_companies(args.csv_path)
    print(f"Loaded {len(companies)} company records.")
    print(f"Unique company numbers: {len({r['company_number'] for r in companies})}")
    print(f"Former names available: {sum(bool(r['old_name']) for r in companies)}")
