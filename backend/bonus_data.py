import pandas as pd
import math
from pathlib import Path
from typing import List, Dict, Any

def get_bonus_events_for_stock(stock_name: str, filepath: str = "data/Bonus.csv") -> List[Dict[str, Any]]:
    path = Path(filepath)
    if not path.exists():
        return []

    if path.suffix.lower() in (".xlsx", ".xls"):
        df = pd.read_excel(filepath)
    else:
        df = pd.read_csv(filepath)

    key = stock_name.upper()
    
    if 'Stock_Name' not in df.columns:
        return []

    df_stock = df[df['Stock_Name'].str.upper() == key]

    parsed = []
    for _, row in df_stock.iterrows():
        raw_ratio = str(row["Ratio"]).strip()
        parts = raw_ratio.split(":")

        if len(parts) == 2:
            num = int(parts[0])
            den = int(parts[1])
        else:
            num, den = 1, 1 

        parsed.append({
            "record_date": pd.Timestamp(row["Date"]),
            "ratio": f"{num}:{den}",
            "bonus_num": num,
            "bonus_den": den,
            "note": f"{key} {num}:{den} Bonus"
        })

    parsed.sort(key=lambda e: e["record_date"])
    return parsed


def calculate_bonus_shares(shares_held: int, bonus_num: int, bonus_den: int) -> int:
    if shares_held <= 0:
        return 0
    return math.floor(shares_held * (bonus_num / bonus_den))