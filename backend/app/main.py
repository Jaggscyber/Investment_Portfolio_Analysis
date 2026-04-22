import uuid
import csv
import io
from datetime import date
from typing import Optional, Tuple, List, Dict, Any
from pathlib import Path

import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, validator
from fastapi.middleware.cors import CORSMiddleware

import ingest
import utils
import bonus_data

app = FastAPI(
    title="Stock SIP Portfolio Microservice",
    description=(
        "Simulates a Systematic Investment Plan (SIP) on historical stock data. "
        "Supports step-up SIPs, NSE holiday skipping, bonus share events, "
        "and portfolio gain/loss analytics."
    ),
    version="2.1.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:3000", "http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)

DATA_DIR = Path("data")
_stock_cache: Dict[str, Tuple[pd.DataFrame, dict]] = {}
_holidays: set = set()

@app.on_event("startup")
async def startup_event():
    global _holidays
    holiday_path = DATA_DIR / "investment_calculator.xlsx"
    csv_path     = DATA_DIR / "holidays_list.csv"

    if holiday_path.exists():
        _holidays = ingest.load_holidays(str(holiday_path))
    elif csv_path.exists():
        _holidays = ingest.load_holidays(str(csv_path))
    else:
        print("[main] Warning: No holiday file found. Only weekends will be skipped.")

    print(f"[main] SIP Service v2.1 started. Holidays loaded: {len(_holidays)}")

def get_stock_data(stock_name: str) -> Tuple[pd.DataFrame, dict]:
    key = stock_name.upper()
    if key not in _stock_cache:
        filepath = DATA_DIR / f"{key}.csv"
        if not filepath.exists():
            raise HTTPException(
                status_code=404,
                detail=f"Stock data not found for '{stock_name}'. "
                       f"Add '{key}.csv' to the data/ directory."
            )
        df           = ingest.load_share_data(str(filepath))
        price_lookup = utils.build_price_lookup(df)
        _stock_cache[key] = (df, price_lookup)
    return _stock_cache[key]

def get_month_start(ts: pd.Timestamp) -> pd.Timestamp:
    return ts.replace(day=1)

class LedgerRequest(BaseModel):
    user_id:       Optional[str]  = Field(
        default=None,
        description="Unique investor ID. Auto-generated UUID if not provided."
    )
    investor_name: str = Field(
        default="Investor",
        description="Name shown in ledger and reports."
    )
    stock_name:    str = Field(
        ...,
        description="Stock ticker. Must match a CSV in the data/ folder.",
        example="TCS"
    )
    start_date:    date = Field(
        ...,
        description="First SIP investment date (YYYY-MM-DD).",
        example="2022-08-15"
    )
    end_date:      date = Field(
        ...,
        description="Last date to simulate (YYYY-MM-DD). Must be after start_date.",
        example="2026-04-10"
    )
    base_amount:   float = Field(
        ..., gt=0,
        description="Initial monthly SIP deposit in ₹. Must be positive.",
        example=1000.0
    )
    step_amount:   float = Field(
        default=1000.0, ge=0,
        description="Amount added to deposit on each anniversary (₹). 0 = no step-up."
    )
    cycle_years:   int = Field(
        default=1, ge=1,
        description="Number of years between step-up increases."
    )
    anchor_day:    int = Field(
        default=15, ge=1, le=28,
        description="Day of month to invest (1-28). Max 28 avoids Feb 29 issues."
    )

    @validator("end_date")
    def end_date_must_be_after_start(cls, end_date, values):
        if "start_date" in values and end_date <= values["start_date"]:
            raise ValueError("end_date must be strictly after start_date")
        return end_date

    class Config:
        schema_extra = {
            "example": {
                "user_id": "U001",
                "investor_name": "Jagadeesh",
                "stock_name": "TCS",
                "start_date": "2022-08-15",
                "end_date": "2026-04-10",
                "base_amount": 1000.0,
                "step_amount": 1000.0,
                "cycle_years": 1,
                "anchor_day": 15,
            }
        }

class BonusEventOut(BaseModel):
    record_date:  str   = Field(..., description="Bonus record date (YYYY-MM-DD).")
    ratio:        str   = Field(..., description="Bonus ratio e.g. '1:1', '1:2', '3:2'.")
    bonus_shares: int   = Field(..., description="Free shares received from this event.")
    note:         str   = Field(default="", description="Human-readable bonus description.")

class LedgerRow(BaseModel):
    txn_id:               int   = Field(..., description="Sequential transaction number.")
    user_id:              str   = Field(..., description="Investor user ID.")
    investor_name:        str   = Field(..., description="Investor name.")
    stock_name:           str   = Field(..., description="Stock ticker e.g. TCS.")
    target_date:          str   = Field(..., description="Ideal investment date (YYYY-MM-DD).")
    actual_invest_date:   str   = Field(..., description="Actual NSE trading date.")
    anchor_day:           int   = Field(..., description="Configured anchor day.")
    is_anniversary:       bool  = Field(..., description="True if deposit stepped up this month.")
    share_price:          float = Field(..., description="Closing price on actual_invest_date.")
    deposit_amount:       float = Field(..., description="SIP deposit this month (₹).")
    pocket_before:        float = Field(..., description="Leftover cash from previous month (₹).")
    total_available:      float = Field(..., description="pocket_before + deposit_amount (₹).")
    shares_bought:        int   = Field(..., description="Shares purchased via SIP this month.")
    money_spent:          float = Field(..., description="Total spent on SIP shares (₹).")
    pocket_remaining:     float = Field(..., description="Unspent cash carried forward (₹).")
    total_shares_acquired: int  = Field(..., description="Cumulative SIP shares owned.")
    bonus_shares_received: int  = Field(
        default=0,
        description="Free bonus shares received this month (0 if no bonus this month)."
    )
    bonus_events:          List[BonusEventOut] = Field(
        default=[],
        description="Bonus events triggered this month. Empty list in non-bonus months."
    )
    total_bonus_shares:    int  = Field(
        default=0,
        description="Cumulative free bonus shares owned after this month."
    )

class PortfolioGains(BaseModel):
    absolute_gain:             float = Field(..., description="Net gain or loss in ₹.")
    gain_pct:                  float = Field(..., description="Return on investment (%).")
    bonus_value:               float = Field(..., description="Market value of bonus shares (₹).")
    bonus_gain_pct:            float = Field(..., description="Return from bonus shares only (%).")
    effective_cost_per_share:  float = Field(..., description="Average cost per SIP share (₹).")
    current_value_per_share:   float = Field(..., description="Current market price per share (₹).")
    wealth_multiple:           float = Field(..., description="Total wealth / total invested.")
    total_sip_shares:          int   = Field(..., description="Shares bought via SIP.")
    total_bonus_shares:        int   = Field(..., description="Free bonus shares received.")
    total_shares_all:          int   = Field(..., description="SIP + bonus shares combined.")

class AppliedBonus(BaseModel):
    date:        str   = Field(..., description="Bonus record date.")
    ratio:       str   = Field(..., description="Bonus ratio.")
    shares_added: int  = Field(..., description="Bonus shares added.")

class PortfolioSummary(BaseModel):
    user_id:                  str   = Field(..., description="Investor user ID.")
    investor_name:            str   = Field(..., description="Investor name.")
    stock_name:               str   = Field(..., description="Stock ticker.")
    total_invested_amount:    float = Field(..., description="Total SIP deposits paid (₹).")
    total_sip_shares:         int   = Field(..., description="Shares bought via SIP only.")
    total_bonus_shares:       int   = Field(..., description="Free bonus shares received.")
    total_shares_acquired:    int   = Field(..., description="SIP + bonus shares combined.")
    current_live_share_price: float = Field(..., description="Latest share price in CSV (₹).")
    total_portfolio_value:    float = Field(..., description="All shares × current price (₹).")
    final_pocket_balance:     float = Field(..., description="Unspent cash remaining (₹).")
    profit_loss:              float = Field(..., description="Net gain/loss in ₹.")
    profit_loss_pct:          float = Field(..., description="Return percentage.")
    gains:                    PortfolioGains = Field(
        ...,
        description="Detailed gain analytics (bonus value, wealth multiple, cost basis, etc.)"
    )
    applied_bonuses:          List[AppliedBonus] = Field(
        default=[],
        description="Summary of all bonus events applied during simulation."
    )
    bonus_value:              float = Field(default=0.0, description="Total value of bonus shares (₹).")

class LedgerResponse(BaseModel):
    summary: PortfolioSummary = Field(..., description="Portfolio totals and P&L analytics.")
    ledger:  List[LedgerRow]  = Field(..., description="Monthly transaction rows (one per month).")

class BonusHistoryResponse(BaseModel):
    stock_name:    str                    = Field(..., description="Stock ticker.")
    event_count:   int                    = Field(..., description="Number of bonus events on record.")
    bonus_events:  List[Dict[str, Any]]   = Field(..., description="List of bonus event dicts.")

def _get_price_on_or_before(df: pd.DataFrame, target_ts: pd.Timestamp) -> Optional[float]:
    """
    Get the closing price on or before target_ts.
    Used to value the portfolio at the end_date using actual CSV data.
    """
    try:
        subset = df.loc[:target_ts]
        if subset.empty:
            return None
        return float(subset["Price"].iloc[-1])
    except Exception:
        return None

def run_simulation(req: LedgerRequest) -> Tuple[list, dict]:
    df, price_lookup = get_stock_data(req.stock_name)

    start_ts = pd.Timestamp(req.start_date)
    end_ts   = pd.Timestamp(req.end_date)

    stock_bonus_events    = bonus_data.get_bonus_events_for_stock(req.stock_name)
    processed_bonus_dates = set()

    pocket_balance         = 0.0
    total_sip_shares       = 0
    total_bonus_shares_cum = 0
    current_deposit        = req.base_amount
    ledger_rows            = []
    txn_id                 = 1
    user_id                = req.user_id or f"U-{str(uuid.uuid4())[:8].upper()}"
    share_price            = 0.0

    current_month = get_month_start(start_ts)

    while True:
        target_date = current_month.replace(day=req.anchor_day)

        if target_date > end_ts:
            break

        try:
            actual_invest_date = utils.get_next_business_date(target_date, df)
            share_price        = utils.get_price(price_lookup, actual_invest_date)
        except (ValueError, KeyError):
            break

        old_deposit     = current_deposit
        current_deposit = utils.update_investment(
            current_amount=current_deposit,
            txn_date=actual_invest_date,
            start_date=start_ts,
            step_amount=req.step_amount,
            cycle_years=req.cycle_years,
        )
        is_anniversary = (current_deposit != old_deposit)

        # Apply any bonus events that occurred on or before this transaction date
        bonus_this_month, bonus_records = utils.apply_bonus_events(
            current_date          = actual_invest_date,
            total_shares_held     = total_sip_shares + total_bonus_shares_cum,
            bonus_events          = stock_bonus_events,
            processed_bonus_dates = processed_bonus_dates,
        )
        total_bonus_shares_cum += bonus_this_month

        pocket_before   = pocket_balance
        total_available = utils.calculate_total_money(current_deposit, pocket_balance)
        shares_bought, pocket_balance = utils.calculate_trade(total_available, share_price)
        total_sip_shares += shares_bought
        money_spent = round(shares_bought * share_price, 2)

        ledger_rows.append({
            "txn_id":               txn_id,
            "user_id":              user_id,
            "investor_name":        req.investor_name,
            "stock_name":           req.stock_name.upper(),
            "target_date":          str(target_date.date()),
            "actual_invest_date":   str(actual_invest_date.date()),
            "anchor_day":           req.anchor_day,
            "is_anniversary":       is_anniversary,
            "share_price":          share_price,
            "deposit_amount":       current_deposit,
            "pocket_before":        round(pocket_before, 2),
            "total_available":      round(total_available, 2),
            "shares_bought":        shares_bought,
            "money_spent":          money_spent,
            "pocket_remaining":     round(pocket_balance, 2),
            "total_shares_acquired": total_sip_shares,
            "bonus_shares_received": bonus_this_month,
            "bonus_events":          bonus_records,
            "total_bonus_shares":    total_bonus_shares_cum,
        })
        txn_id        += 1
        current_month += pd.DateOffset(months=1)

    end_date_price = _get_price_on_or_before(df, end_ts)
    live_price = end_date_price if end_date_price is not None else (share_price if ledger_rows else 0.0)

    base_summary = utils.calculate_portfolio_summary(ledger_rows, live_price)

    total_invested   = base_summary["total_invested_amount"]
    portfolio_value  = base_summary["total_portfolio_value"]
    total_all_shares = base_summary["total_shares_acquired"]

    # Profit/Loss = (portfolio value + pocket) - total invested
    profit_loss     = round(portfolio_value + pocket_balance - total_invested, 2)
    profit_loss_pct = round(
        (profit_loss / total_invested * 100) if total_invested > 0 else 0,
        2
    )

    gains = utils.calculate_portfolio_gains(
        total_invested     = total_invested,
        portfolio_value    = portfolio_value,
        pocket_balance     = pocket_balance,
        total_sip_shares   = base_summary["total_sip_shares"],
        total_bonus_shares = base_summary["total_bonus_shares"],
        current_price      = live_price,
    )

    # Collect all applied bonus events for the summary card in the UI
    applied_bonuses = []
    for row in ledger_rows:
        for ev in row.get("bonus_events", []):
            applied_bonuses.append({
                "date":        ev["record_date"],
                "ratio":       ev["ratio"],
                "shares_added": ev["bonus_shares"],
            })

    bonus_value = round(base_summary["total_bonus_shares"] * live_price, 2)

    summary = {
        **base_summary,
        "user_id":        user_id,
        "investor_name":  req.investor_name,
        "stock_name":     req.stock_name.upper(),
        "profit_loss":    profit_loss,
        "profit_loss_pct": profit_loss_pct,
        "gains":          gains,
        "applied_bonuses": applied_bonuses,
        "bonus_value":    bonus_value,
    }

    return ledger_rows, summary

@app.get("/api/stocks", tags=["Stocks"])
def list_available_stocks():
    csv_files = list(DATA_DIR.glob("*.csv"))
    stocks    = [f.stem.upper() for f in csv_files
                 if f.stem.lower() not in ("holidays_list", "bonus_events")]
    return {"available_stocks": stocks, "count": len(stocks)}

@app.get(
    "/api/bonus-events/{stock_name}",
    response_model=BonusHistoryResponse,
    tags=["Bonus"]
)
def get_bonus_events(stock_name: str):
    key = stock_name.upper()
    if not (DATA_DIR / f"{key}.csv").exists():
        raise HTTPException(
            status_code=404,
            detail=f"No stock CSV found for '{stock_name}'."
        )

    events = bonus_data.get_bonus_events_for_stock(stock_name)

    serializable_events = []
    for ev in events:
        serializable_events.append({
            "record_date": str(ev["record_date"].date()),
            "ratio":       ev["ratio"],
            "bonus_num":   ev["bonus_num"],
            "bonus_den":   ev["bonus_den"],
            "note":        ev["note"],
        })

    return {
        "stock_name":   key,
        "event_count":  len(serializable_events),
        "bonus_events": serializable_events,
    }

@app.post(
    "/api/generate-ledger",
    response_model=LedgerResponse,
    tags=["Simulation"]
)
def generate_ledger(req: LedgerRequest):
    try:
        ledger_rows, summary = run_simulation(req)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Simulation error: {str(e)}")

    if not ledger_rows:
        raise HTTPException(
            status_code=400,
            detail="No transactions generated. Check that your date range has "
                   "data in the stock CSV file."
        )

    return {"summary": summary, "ledger": ledger_rows}

@app.post("/api/export-csv", tags=["Export"])
def export_ledger_as_csv(req: LedgerRequest):
    try:
        ledger_rows, summary = run_simulation(req)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Export error: {str(e)}")

    if not ledger_rows:
        raise HTTPException(status_code=400, detail="No data to export.")

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow(["PORTFOLIO SUMMARY"])
    flat_fields = [
        "user_id", "investor_name", "stock_name",
        "total_invested_amount", "total_sip_shares", "total_bonus_shares",
        "total_shares_acquired", "current_live_share_price",
        "total_portfolio_value", "final_pocket_balance",
        "profit_loss", "profit_loss_pct",
    ]
    for field in flat_fields:
        writer.writerow([field, summary.get(field, "")])

    writer.writerow([])
    writer.writerow(["PORTFOLIO GAINS"])
    gains = summary.get("gains", {})
    for key, value in gains.items():
        writer.writerow([key, value])

    writer.writerow([])
    writer.writerow(["TRANSACTION LEDGER"])

    headers = [k for k in ledger_rows[0].keys() if k != "bonus_events"]
    writer.writerow(headers)

    for row in ledger_rows:
        writer.writerow([row[h] for h in headers])

    output.seek(0)
    filename = f"{summary['user_id']}_{req.stock_name.upper()}_SIP_Ledger.csv"

    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )

@app.get("/api/next-sip-date/{stock_name}", tags=["Utilities"])
def get_next_sip_date(stock_name: str, anchor_day: int = 15):
    df, price_lookup = get_stock_data(stock_name)
    today  = pd.Timestamp.today().normalize()
    target = today.replace(day=anchor_day)

    if target < today:
        target = (today + pd.DateOffset(months=1)).replace(day=anchor_day)

    try:
        next_date = utils.get_next_business_date(target, df)
        price     = utils.get_price(price_lookup, next_date)
    except (ValueError, KeyError):
        return {"message": "No upcoming trading data available", "next_invest_date": None}

    return {
        "stock_name":       stock_name.upper(),
        "target_date":      str(target.date()),
        "next_invest_date": str(next_date.date()),
        "current_price":    price,
    }