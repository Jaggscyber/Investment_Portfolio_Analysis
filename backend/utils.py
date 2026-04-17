import math
import pandas as pd
from typing import Tuple, Dict, Any, List

def get_month_start(date: pd.Timestamp) -> pd.Timestamp:
    """Returns the 1st day of the given month, maintaining the same year/month."""
    return date.replace(day=1)


def get_next_business_date(target_date: pd.Timestamp, df: pd.DataFrame) -> pd.Timestamp:
    """
    Finds the next valid NSE trading day on or after the target_date.
    """
    try:
        future_data = df.loc[target_date:]
        if future_data.empty:
            raise ValueError(
                f"No trading data found on or after {target_date.date()}. "
                f"Last available date in dataset: {df.index[-1].date()}"
            )
        return future_data.index[0]
    except KeyError:
        raise ValueError(f"Date {target_date} not found in stock data index.")


def get_price(price_lookup: Dict[pd.Timestamp, float], date: pd.Timestamp) -> float:
    """ price lookup using the pre-built memory dictionary."""
    if date not in price_lookup:
        raise KeyError(
            f"Price not found for {date.date()}. "
            f"Ensure get_next_business_date() was called first."
        )
    return price_lookup[date]


def build_price_lookup(df: pd.DataFrame) -> Dict[pd.Timestamp, float]:
    """Converts the stock DataFrame into a fast {date: price} hash map."""
    return df["Price"].to_dict()

def calculate_total_money(current_deposit: float, pocket_balance: float) -> float:
    """ Calculate the total money available to invest this month."""
    return round(current_deposit + pocket_balance, 2)


def calculate_trade(total_available: float, share_price: float) -> Tuple[int, float]:
    """
    Calculates the maximum whole shares that can be bought and the remaining unspent cash.
    """
    if share_price <= 0:
        raise ValueError(f"Share price must be positive, got: {share_price}")

    shares_bought = math.floor(total_available / share_price)
    money_spent = shares_bought * share_price
    pocket_remaining = round(total_available - money_spent, 2)

    return shares_bought, pocket_remaining


def update_investment(
    current_amount: float,
    txn_date: pd.Timestamp,
    start_date: pd.Timestamp,
    step_amount: float,
    cycle_years: int
) -> float:
    """
    Steps up the SIP deposit amount based on the anniversary cycle.
    """
    years_elapsed = (txn_date.year - start_date.year) + (txn_date.month - start_date.month) / 12

    is_anniversary_month = (txn_date.month == start_date.month)
    is_after_first_cycle = (years_elapsed >= cycle_years) and (txn_date.year != start_date.year)
    
    # Check if a step-up is due this specific month
    if is_anniversary_month and is_after_first_cycle:
        new_amount = float(current_amount + step_amount)
        return round(new_amount, 2)

    return current_amount

def calculate_portfolio_summary(
    ledger_rows: List[Dict[str, Any]],
    current_live_price: float
) -> Dict[str, Any]:
    """
    Computes the final portfolio summary from the completed transaction ledger.
    """
    if not ledger_rows:
        return {
            "total_invested_amount": 0.0,
            "total_shares_acquired": 0,
            "current_live_share_price": current_live_price,
            "total_portfolio_value": 0.0,
            "final_pocket_balance": 0.0
        }

    total_invested = sum(row["deposit_amount"] for row in ledger_rows)
    total_shares = ledger_rows[-1]["total_shares_acquired"]
    final_pocket = ledger_rows[-1]["pocket_remaining"]
    portfolio_value = round(total_shares * current_live_price, 2)

    return {
        "total_invested_amount": round(total_invested, 2),
        "total_shares_acquired": total_shares,
        "current_live_share_price": current_live_price,
        "total_portfolio_value": portfolio_value,
        "final_pocket_balance": round(final_pocket, 2)
    }