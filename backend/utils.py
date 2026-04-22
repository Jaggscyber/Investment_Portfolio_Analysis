import math
import pandas as pd
from typing import Tuple, Dict, Any, List
from pathlib import Path

# given date to the 1st day of that month to help the SIP calendar find holiday details.
def get_month_start(date: pd.Timestamp) -> pd.Timestamp:
    return date.replace(day=1)

def get_next_business_date(target_date: pd.Timestamp, df: pd.DataFrame) -> pd.Timestamp:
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
    

# Get the closing price of the stock for a specific trading day.
def get_price(price_lookup: Dict[pd.Timestamp, float], date: pd.Timestamp) -> float:
    if date not in price_lookup:
        raise KeyError(
            f"Price not found for {date.date()}. "
            f"Ensure get_next_business_date() was called first."
        )
    return price_lookup[date]

# Convert price column into a fast dictionary so the loop can look up prices instantly.
def build_price_lookup(df: pd.DataFrame) -> Dict[pd.Timestamp, float]:
    return df["Price"].to_dict()

# SIP amount + balance amount
def calculate_total_money(current_deposit: float, pocket_balance: float) -> float:
    return round(current_deposit + pocket_balance, 2)

# Share Calculation
def calculate_trade(total_available: float, share_price: float) -> Tuple[int, float]:
    if share_price <= 0:
        raise ValueError(f"Share price must be positive, got: {share_price}")
    shares_bought = math.floor(total_available / share_price)
    money_spent = shares_bought * share_price
    pocket_remaining = round(total_available - money_spent, 2)
    return shares_bought, pocket_remaining

# Check anniversery date and update step-up amount for next year
def update_investment(
    current_amount: float,
    txn_date: pd.Timestamp,
    start_date: pd.Timestamp,
    step_amount: float,
    cycle_years: int
) -> float:
    years_elapsed = (txn_date.year - start_date.year) + (txn_date.month - start_date.month) / 12
    is_anniversary_month = (txn_date.month == start_date.month)
    is_after_first_cycle = (years_elapsed >= cycle_years) and (txn_date.year != start_date.year)
    
    if is_anniversary_month and is_after_first_cycle:
        new_amount = float(current_amount + step_amount)
        return round(new_amount, 2)

    return current_amount

# Calculate if bonus shares given this month by company
def apply_bonus_events(
    current_date: pd.Timestamp,
    total_shares_held: int,
    bonus_events: List[Dict[str, Any]],
    processed_bonus_dates: set
) -> Tuple[int, List[Dict[str, Any]]]:
    
    total_bonus_this_month = 0
    bonus_records_this_month = []
 
    for event in bonus_events:
        record_date = event["record_date"]  

        if record_date <= current_date and record_date not in processed_bonus_dates:

            bonus_shares = _calculate_bonus_shares_internal(
                shares_held=total_shares_held + total_bonus_this_month,
                bonus_num=event["bonus_num"],
                bonus_den=event["bonus_den"]
            )

            total_bonus_this_month += bonus_shares

            bonus_records_this_month.append({
                "record_date":  str(record_date.date()),
                "ratio":        event["ratio"],
                "bonus_shares": bonus_shares,
                "note":         event["note"],
            })

            processed_bonus_dates.add(record_date)

    return total_bonus_this_month, bonus_records_this_month

# Finds exactly how many free shares you got based on the company's ratio.    
def _calculate_bonus_shares_internal(shares_held: int, bonus_num: int, bonus_den: int) -> int:
    """
    calculate bonus shares from ratio.
    """
    if shares_held <= 0 or bonus_den <= 0:
        return 0
    return math.floor(shares_held * (bonus_num / bonus_den))
 
# for frontend {user} shows profit percentage,balance,current stock price etc.. 
def calculate_portfolio_gains(
    total_invested: float,
    portfolio_value: float,
    pocket_balance: float,
    total_sip_shares: int,
    total_bonus_shares: int,
    current_price: float,
) -> Dict[str, Any]:
    """
    Calculate all profit/loss and gain metrics for the portfolio.
    """
    total_wealth = portfolio_value + pocket_balance

    absolute_gain = round(total_wealth - total_invested, 2)
 
    gain_pct = round(
        (absolute_gain / total_invested * 100) if total_invested > 0 else 0.0,
        2
    )

    bonus_value = round(total_bonus_shares * current_price, 2)
 
    bonus_gain_pct = round(
        (bonus_value / total_invested * 100) if total_invested > 0 else 0.0,
        2
    )

    effective_cost_per_share = round(
        total_invested / total_sip_shares if total_sip_shares > 0 else 0.0,
        2
    )

    wealth_multiple = round(
        total_wealth / total_invested if total_invested > 0 else 1.0,
        2
    )
 
    total_shares_all = total_sip_shares + total_bonus_shares
 
    return {
        "absolute_gain":            absolute_gain,
        "gain_pct":                 gain_pct,
        "bonus_value":              bonus_value,
        "bonus_gain_pct":           bonus_gain_pct,
        "effective_cost_per_share": effective_cost_per_share,
        "current_value_per_share":  round(current_price, 2),
        "wealth_multiple":          wealth_multiple,
        "total_sip_shares":         total_sip_shares,
        "total_bonus_shares":       total_bonus_shares,
        "total_shares_all":         total_shares_all,
    }
 
# Tracks monthly transaction and show final amount in frontend 
def calculate_portfolio_summary(
    ledger_rows: List[Dict[str, Any]],
    current_live_price: float
) -> Dict[str, Any]:
    """
    Compute the final portfolio summary after all months are simulated.
    """
    if not ledger_rows:
        return {
            "total_invested_amount":    0.0,
            "total_sip_shares":         0,
            "total_bonus_shares":       0,
            "total_shares_acquired":    0,
            "current_live_share_price": current_live_price,
            "total_portfolio_value":    0.0,
            "final_pocket_balance":     0.0,
        }
 
    total_invested = sum(row["deposit_amount"] for row in ledger_rows)
 
    last_row = ledger_rows[-1]
    total_sip_shares   = last_row["total_shares_acquired"]  # SIP shares only
    total_bonus_shares = last_row.get("total_bonus_shares", 0)  # bonus shares (default 0 for backward compat)
    total_all_shares   = total_sip_shares + total_bonus_shares
 
    final_pocket = last_row["pocket_remaining"]

    portfolio_value = round(total_all_shares * current_live_price, 2)
 
    return {
        "total_invested_amount":    round(total_invested, 2),
        "total_sip_shares":         total_sip_shares,
        "total_bonus_shares":       total_bonus_shares,
        "total_shares_acquired":    total_all_shares,
        "current_live_share_price": current_live_price,
        "total_portfolio_value":    portfolio_value,
        "final_pocket_balance":     round(final_pocket, 2),
    }