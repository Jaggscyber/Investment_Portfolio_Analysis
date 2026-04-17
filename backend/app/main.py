import uuid
import csv
import io
from datetime import date
from typing import Optional, Tuple, List, Dict
from pathlib import Path

import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, validator
from fastapi.middleware.cors import CORSMiddleware

import ingest
import utils

app = FastAPI(
    title="Stock SIP Portfolio Microservice",
    description="Simulates SIP on historical stock data.",
    version="1.0.0"
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)

DATA_DIR = Path("data")

_stock_cache: Dict[str, Tuple[pd.DataFrame, dict]] = {}
_holidays: set = set()

@app.on_event("startup")
async def startup_event():
    """Loads holidays into memory once on server start."""
    global _holidays
    holiday_path = DATA_DIR / "investment_calculator.xlsx"
    csv_path = DATA_DIR / "holidays_list.csv"

    if holiday_path.exists():
        _holidays = ingest.load_holidays(str(holiday_path))
    elif csv_path.exists():
        _holidays = ingest.load_holidays(str(csv_path))
    else:
        print("[main] Warning: No holiday file found. Only weekends will be skipped.")

    print(f"[main] SIP Service started. Holidays loaded: {len(_holidays)}")


def get_stock_data(stock_name: str) -> Tuple[pd.DataFrame, dict]:
    """Fetches stock data from cache or loads it from disk."""
    key = stock_name.upper()

    if key not in _stock_cache:
        filepath = DATA_DIR / f"{key}.csv"
        if not filepath.exists():
            raise HTTPException(status_code=404, detail=f"Stock data not found for '{stock_name}'.")
        
        df = ingest.load_share_data(str(filepath))
        price_lookup = utils.build_price_lookup(df)
        _stock_cache[key] = (df, price_lookup)

    return _stock_cache[key]


def get_month_start(ts: pd.Timestamp) -> pd.Timestamp:
    """Returns the 1st day of the month."""
    return ts.replace(day=1)

class LedgerRequest(BaseModel):
    user_id: Optional[str] = Field(default=None)
    investor_name: str = Field(default="Investor")
    stock_name: str = Field(..., example="TCS")
    start_date: date = Field(..., example="2022-08-15")
    end_date: date = Field(..., example="2026-04-10")
    base_amount: float = Field(..., gt=0, example=1000.0)
    step_amount: float = Field(default=1000.0, ge=0)
    cycle_years: int = Field(default=1, ge=1)
    anchor_day: int = Field(default=15, ge=1, le=28) # Added from SRD

    @validator("end_date")
    def validate_dates(cls, end_date, values):
        if "start_date" in values and end_date <= values["start_date"]:
            raise ValueError("end_date must be after start_date")
        return end_date


class LedgerRow(BaseModel):
    txn_id: int
    user_id: str
    investor_name: str
    stock_name: str
    target_date: str
    actual_invest_date: str
    is_anniversary: bool
    share_price: float
    deposit_amount: float
    pocket_before: float
    total_available: float
    shares_bought: int
    money_spent: float
    pocket_remaining: float
    total_shares_acquired: int


class PortfolioSummary(BaseModel):
    user_id: str
    investor_name: str
    stock_name: str
    total_invested_amount: float
    total_shares_acquired: int
    current_live_share_price: float
    total_portfolio_value: float
    final_pocket_balance: float
    profit_loss: float
    profit_loss_pct: float


class LedgerResponse(BaseModel):
    summary: PortfolioSummary
    ledger: List[LedgerRow]


def run_simulation(req: LedgerRequest) -> Tuple[list, dict]:
    """Executes the SIP simulation loop."""
    df, price_lookup = get_stock_data(req.stock_name)

    start_ts = pd.Timestamp(req.start_date)
    end_ts = pd.Timestamp(req.end_date)
    
    pocket_balance = 0.0
    total_shares_acquired = 0
    current_deposit = req.base_amount
    ledger_rows = []
    txn_id = 1
    user_id = req.user_id or f"U-{str(uuid.uuid4())[:8].upper()}"

    current_month = get_month_start(start_ts)

    while True:
        # Set target date based on anchor day
        target_date = current_month.replace(day=req.anchor_day)
        
        if target_date > end_ts:
            break

        try:
            actual_invest_date = utils.get_next_business_date(target_date, df)
            share_price = utils.get_price(price_lookup, actual_invest_date)
        except (ValueError, KeyError):
            break

        old_deposit = current_deposit
        current_deposit = utils.update_investment(
            current_amount=current_deposit,
            txn_date=actual_invest_date,
            start_date=start_ts,
            step_amount=req.step_amount,
            cycle_years=req.cycle_years
        )
        is_anniversary = (current_deposit != old_deposit)

        pocket_before = pocket_balance
        total_available = utils.calculate_total_money(current_deposit, pocket_balance)
        shares_bought, pocket_balance = utils.calculate_trade(total_available, share_price)
        
        total_shares_acquired += shares_bought
        money_spent = round(shares_bought * share_price, 2)

        ledger_rows.append({
            "txn_id": txn_id,
            "user_id": user_id,
            "investor_name": req.investor_name,
            "stock_name": req.stock_name.upper(),
            "target_date": str(target_date.date()),
            "actual_invest_date": str(actual_invest_date.date()),
            "is_anniversary": is_anniversary,
            "share_price": share_price,
            "deposit_amount": current_deposit,
            "pocket_before": round(pocket_before, 2),
            "total_available": round(total_available, 2),
            "shares_bought": shares_bought,
            "money_spent": money_spent,
            "pocket_remaining": round(pocket_balance, 2),
            "total_shares_acquired": total_shares_acquired,
        })
        txn_id += 1
        current_month += pd.DateOffset(months=1)

    live_price = share_price if ledger_rows else 0.0
    base_summary = utils.calculate_portfolio_summary(ledger_rows, live_price)

    total_invested = base_summary["total_invested_amount"]
    portfolio_value = base_summary["total_portfolio_value"]
    profit_loss = round(portfolio_value - total_invested + pocket_balance, 2)
    profit_loss_pct = round((profit_loss / total_invested * 100) if total_invested > 0 else 0, 2)

    return ledger_rows, {
        **base_summary,
        "user_id":        user_id,
        "investor_name":  req.investor_name,
        "stock_name":     req.stock_name.upper(),
        "profit_loss":    profit_loss,
        "profit_loss_pct": profit_loss_pct,
    }


# API Routes
@app.get("/api/stocks", tags=["Stocks"])
def list_available_stocks():
    """Lists all available stock CSVs in the data folder."""
    csv_files = list(DATA_DIR.glob("*.csv"))
    stocks = [f.stem for f in csv_files if f.stem.lower() != "holidays_list"]
    return {"available_stocks": stocks, "count": len(stocks)}


@app.post("/api/generate-ledger", response_model=LedgerResponse, tags=["Simulation"])
def generate_ledger(req: LedgerRequest):
    """Calculates the SIP simulation and returns the ledger/summary as JSON."""
    try:
        ledger_rows, summary = run_simulation(req)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Simulation error: {str(e)}")

    if not ledger_rows:
        raise HTTPException(status_code=400, detail="No transactions generated. Check date range.")

    return {"summary": summary, "ledger": ledger_rows}


@app.post("/api/export-csv", tags=["Export"])
def export_ledger_as_csv(req: LedgerRequest):
    """Calculates the SIP simulation and returns it as a downloadable CSV."""
    try:
        ledger_rows, summary = run_simulation(req)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Export error: {str(e)}")

    if not ledger_rows:
        raise HTTPException(status_code=400, detail="No data to export.")

    output = io.StringIO()
    writer = csv.writer(output)
    
    writer.writerow(["PORTFOLIO SUMMARY"])
    for key, value in summary.items():
        writer.writerow([key, value])
    writer.writerow([]) 

    writer.writerow(["TRANSACTION LEDGER"])
    writer.writerow(ledger_rows[0].keys())
    for row in ledger_rows:
        writer.writerow(row.values())

    output.seek(0)
    # Output file structure and naming
    filename = f"{summary['user_id']}_{req.stock_name.upper()}_SIP_Ledger.csv"

    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


@app.get("/api/next-sip-date/{stock_name}", tags=["Utilities"])
def get_next_sip_date(stock_name: str, anchor_day: int = 15):
    """Returns the next upcoming SIP investment date for a stock."""
    df, price_lookup = get_stock_data(stock_name)
    today = pd.Timestamp.today().normalize()

    target = today.replace(day=anchor_day)
    if target < today:
        target = (today + pd.DateOffset(months=1)).replace(day=anchor_day)

    try:
        next_date = utils.get_next_business_date(target, df)
        price = utils.get_price(price_lookup, next_date)
    except (ValueError, KeyError):
        return {"message": "No upcoming trading data available", "next_invest_date": None}

    return {
        "stock_name": stock_name.upper(),
        "target_date": str(target.date()),
        "next_invest_date": str(next_date.date()),
        "current_price": price
    }    