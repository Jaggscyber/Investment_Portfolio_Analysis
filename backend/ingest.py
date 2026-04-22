import pandas as pd
from pathlib import Path

def load_share_data(filepath: str) -> pd.DataFrame:
    path = Path(filepath)
    if not path.exists():
        raise FileNotFoundError(
            f"Stock file not found: {filepath}\n"
            f"Ensure '{path.name}' exists inside the 'data/' directory."
        )

    df = pd.read_csv(filepath)

    date_col = next((c for c in df.columns if c.strip().lower() == "date"), None)
    if date_col is None:
        raise ValueError(f"No 'Date' column found in {filepath}. Available: {df.columns.tolist()}")

    df[date_col] = pd.to_datetime(df[date_col], dayfirst=False, errors="coerce")
    
    bad_dates = df[df[date_col].isna()]
    if not bad_dates.empty:
        print(f"[ingest] Warning: Dropped {len(bad_dates)} rows with invalid dates in {filepath}")
    df = df.dropna(subset=[date_col])

    price_col = next((c for c in df.columns if c.strip().lower() == "price"), None)
    if price_col is None:
        raise ValueError(f"No 'Price' column found in {filepath}. Available: {df.columns.tolist()}")

    df[price_col] = (
        df[price_col]
        .astype(str)
        .str.replace(",", "", regex=False)
        .pipe(pd.to_numeric, errors="coerce")
    )
    df = df.dropna(subset=[price_col])

    df = df.rename(columns={date_col: "Date", price_col: "Price"})
    df = df.set_index("Date").sort_index()

    print(f"[ingest] Loaded {filepath}: {len(df)} trading days ({df.index[0].date()} to {df.index[-1].date()})")
    return df


def load_holidays(filepath: str) -> set:
    path = Path(filepath)
    if not path.exists():
        raise FileNotFoundError(
            f"Holiday file not found: {filepath}\n"
            f"Ensure the holiday Excel/CSV is in the 'data/' directory."
        )

    if path.suffix.lower() in (".xlsx", ".xls"):
        try:
            df = pd.read_excel(filepath, sheet_name="Holiday")
        except Exception:
            df = pd.read_excel(filepath) 
    else:
        df = pd.read_csv(filepath, encoding='latin1')

    date_col = next((c for c in df.columns if c.strip().lower() == "date"), None)
    if date_col is None:
        raise ValueError(f"No 'Date' column in holiday file {filepath}. Available: {df.columns.tolist()}")

    holiday_dates = pd.to_datetime(df[date_col], errors="coerce").dropna()
    holidays_set = set(holiday_dates)

    print(f"[ingest] Loaded {len(holidays_set)} NSE holidays from {filepath}")
    return holidays_set