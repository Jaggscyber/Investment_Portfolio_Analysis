import pandas as pd
from pathlib import Path


def load_share_data(filepath: str) -> pd.DataFrame:
    """
    Loads a stock CSV file, cleans the price data, and sets the Date as a DatetimeIndex.
    The resulting DataFrame is sorted chronologically for O(1) time-series slicing.

    Check file exists
        2. Read raw CSV
        3. Find & parse the Date column
        4. Find & parse the Price column (remove commas)
        5. Rename columns to standard names
        6. Set Date as index, sort oldest → newest


    """
    path = Path(filepath)
    if not path.exists():
        raise FileNotFoundError(
            f"Stock file not found: {filepath}\n"
            f"Ensure '{path.name}' exists inside the 'data/' directory."
        )

    # Read the raw CSV file into a DataFrame
    df = pd.read_csv(filepath)

    # Find the "Date" column
    date_col = next((c for c in df.columns if c.strip().lower() == "date"), None)
    if date_col is None:
        raise ValueError(f"No 'Date' column found in {filepath}. Available: {df.columns.tolist()}")

    df[date_col] = pd.to_datetime(df[date_col], dayfirst=False, errors="coerce")
    
    bad_dates = df[df[date_col].isna()]
    if not bad_dates.empty:
        print(f"[ingest] Warning: Dropped {len(bad_dates)} rows with invalid dates in {filepath}")
    df = df.dropna(subset=[date_col])

    # 2. Identify and parse the Price column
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

    # 3. Standardize and Index
    df = df.rename(columns={date_col: "Date", price_col: "Price"})
    df = df.set_index("Date").sort_index()

    print(f"[ingest] Loaded {filepath}: {len(df)} trading days ({df.index[0].date()} to {df.index[-1].date()})")
    return df


def load_holidays(filepath: str) -> set:
    """
    Loads the NSE holiday list from an Excel or CSV file.
    Returns a set of pd.Timestamp objects for O(1) lookup operations.

    The investment_calculator.xlsx has a sheet named "Holiday".
        That sheet has a "Date" column with all NSE holidays.
        The function reads that column, parses the dates, and returns them as a set.
    """

    # Verify the file exists
    path = Path(filepath)
    if not path.exists():
        raise FileNotFoundError(
            f"Holiday file not found: {filepath}\n"
            f"Ensure the holiday Excel/CSV is in the 'data/' directory."
        )

    # Detect file type and read
    if path.suffix.lower() in (".xlsx", ".xls"):
        try:
            df = pd.read_excel(filepath, sheet_name="Holiday")
        except Exception:
            df = pd.read_excel(filepath)  # Fallback to first sheet
    else:
        df = pd.read_csv(filepath, encoding='latin1')

    # Find the "Date" column
    date_col = next((c for c in df.columns if c.strip().lower() == "date"), None)
    if date_col is None:
        raise ValueError(f"No 'Date' column in holiday file {filepath}. Available: {df.columns.tolist()}")

    # Parse date strings into pd.Timestamp objects (set)
    holiday_dates = pd.to_datetime(df[date_col], errors="coerce").dropna()
    holidays_set = set(holiday_dates)

    print(f"[ingest] Loaded {len(holidays_set)} NSE holidays from {filepath}")
    return holidays_set