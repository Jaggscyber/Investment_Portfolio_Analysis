import uuid
import csv
import io
import sys,os
from datetime import date
from typing import Optional, Tuple, List, Dict, Any
from pathlib import Path

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, validator
from fastapi.middleware.cors import CORSMiddleware

import ingest
import utils
import bonus_data
import scraper
import agent

app = FastAPI(title="Stock SIP Portfolio Microservice", version="2.1.0")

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

def get_stock_data(stock_name: str) -> Tuple[pd.DataFrame, dict]:
    key = stock_name.upper()
    if key not in _stock_cache:
        filepath = DATA_DIR / f"{key}.csv" # Checks csv file stored in cache
        if not filepath.exists():
            raise HTTPException(status_code=404, detail=f"Stock data not found for '{stock_name}'.")
        df = ingest.load_share_data(str(filepath)) # Load CSV
        price_lookup = utils.build_price_lookup(df)
        _stock_cache[key] = (df, price_lookup) # Return in this format {date: price}
    return _stock_cache[key]

def get_month_start(ts: pd.Timestamp) -> pd.Timestamp:
    return ts.replace(day=1)

class LedgerRequest(BaseModel):
    user_id: Optional[str] = None
    investor_name: str = "Investor"
    stock_name: str
    start_date: date
    end_date: date
    base_amount: float
    step_amount: float = 1000.0
    cycle_years: int = 1
    anchor_day: int = 15

    @validator("end_date")
    def end_date_must_be_after_start(cls, end_date, values):
        if "start_date" in values and end_date <= values["start_date"]:
            raise ValueError("end_date must be strictly after start_date")
        return end_date

class BonusEventOut(BaseModel):
    record_date: str
    ratio: str
    bonus_shares: int
    note: str = ""

class LedgerRow(BaseModel):
    txn_id: int
    user_id: str
    investor_name: str
    stock_name: str
    target_date: str
    actual_invest_date: str
    anchor_day: int
    is_anniversary: bool
    share_price: float
    deposit_amount: float
    pocket_before: float
    total_available: float
    shares_bought: int
    money_spent: float
    pocket_remaining: float
    total_shares_acquired: int
    bonus_shares_received: int = 0
    bonus_events: List[BonusEventOut] = []
    total_bonus_shares: int = 0

class PortfolioGains(BaseModel):
    absolute_gain: float
    gain_pct: float
    bonus_value: float
    bonus_gain_pct: float
    effective_cost_per_share: float
    current_value_per_share: float
    wealth_multiple: float
    total_sip_shares: int
    total_bonus_shares: int
    total_shares_all: int

class AppliedBonus(BaseModel):
    date: str
    ratio: str
    shares_added: int

class PortfolioSummary(BaseModel):
    user_id: str
    investor_name: str
    stock_name: str
    total_invested_amount: float
    total_sip_shares: int
    total_bonus_shares: int
    total_shares_acquired: int
    current_live_share_price: float
    total_portfolio_value: float
    final_pocket_balance: float
    profit_loss: float
    profit_loss_pct: float
    gains: PortfolioGains
    applied_bonuses: List[AppliedBonus] = []
    bonus_value: float = 0.0
    base_amount: float = 0.0  
    step_amount: float = 0.0  
    cycle_years: int = 1     

class LedgerResponse(BaseModel):
    summary: PortfolioSummary
    ledger: List[LedgerRow]

class BonusHistoryResponse(BaseModel):
    stock_name: str
    event_count: int
    bonus_events: List[Dict[str, Any]]

class ChatRequest(BaseModel):
    user_id: str
    user_message: str
    stock_name: str
    portfolio_profit_pct: float
    current_price: float
    portfolio_value: float = 0.0
    total_invested: float = 0.0
    base_amount: float = 0.0   
    step_amount: float = 0.0   
    cycle_years: int = 1       

def _get_price_on_or_before(df: pd.DataFrame, target_ts: pd.Timestamp) -> Optional[float]:
    try:
        subset = df.loc[:target_ts]
        if subset.empty: return None
        return float(subset["Price"].iloc[-1])
    except Exception:
        return None

def run_simulation(req: LedgerRequest) -> Tuple[list, dict, str]:
    df, price_lookup = get_stock_data(req.stock_name) 
    start_ts = pd.Timestamp(req.start_date) 
    end_ts   = pd.Timestamp(req.end_date) 
    stock_bonus_events = bonus_data.get_bonus_events_for_stock(req.stock_name) 
    processed_bonus_dates = set() 

    pocket_balance = 0.0
    total_sip_shares = 0
    total_bonus_shares_cum = 0
    current_deposit = req.base_amount 
    ledger_rows = []
    txn_id = 1
    user_id = req.user_id or f"U-{str(uuid.uuid4())[:8].upper()}"
    share_price = 0.0
    current_month = get_month_start(start_ts)

    while True: 
        target_date = current_month.replace(day=req.anchor_day) 
        if target_date > end_ts: break

        try:
            actual_invest_date = utils.get_next_business_date(target_date, df) 
            share_price = utils.get_price(price_lookup, actual_invest_date) 
        except (ValueError, KeyError):
            break

        old_deposit = current_deposit
        current_deposit = utils.update_investment(current_deposit, actual_invest_date, start_ts, req.step_amount, req.cycle_years) 
        is_anniversary = (current_deposit != old_deposit)

        # Bonus Logic
        bonus_this_month, bonus_records = utils.apply_bonus_events(actual_invest_date, total_sip_shares + total_bonus_shares_cum, stock_bonus_events, processed_bonus_dates)
        total_bonus_shares_cum += bonus_this_month

        pocket_before = pocket_balance
        total_available = utils.calculate_total_money(current_deposit, pocket_balance) 
        shares_bought, pocket_balance = utils.calculate_trade(total_available, share_price) 
        total_sip_shares += shares_bought
        money_spent = round(shares_bought * share_price, 2)

        ledger_rows.append({
            "txn_id": txn_id,
            "user_id": user_id,
            "investor_name": req.investor_name,
            "stock_name": req.stock_name.upper(),
            "target_date": str(target_date.date()),
            "actual_invest_date": str(actual_invest_date.date()),
            "anchor_day": req.anchor_day,
            "is_anniversary": is_anniversary,
            "share_price": share_price,
            "deposit_amount": current_deposit,
            "pocket_before": round(pocket_before, 2),
            "total_available": round(total_available, 2),
            "shares_bought": shares_bought,
            "money_spent": money_spent,
            "pocket_remaining": round(pocket_balance, 2),
            "total_shares_acquired": total_sip_shares,
            "bonus_shares_received": bonus_this_month,
            "bonus_events": bonus_records,
            "total_bonus_shares": total_bonus_shares_cum,
        })
        txn_id += 1
        current_month += pd.DateOffset(months=1)

    end_date_price = _get_price_on_or_before(df, end_ts)
    live_price = end_date_price if end_date_price is not None else (share_price if ledger_rows else 0.0)
    base_summary = utils.calculate_portfolio_summary(ledger_rows, live_price)

    total_invested = base_summary["total_invested_amount"]
    portfolio_value = base_summary["total_portfolio_value"]
    
    profit_loss = round(portfolio_value + pocket_balance - total_invested, 2)
    profit_loss_pct = round((profit_loss / total_invested * 100) if total_invested > 0 else 0, 2)

    gains = utils.calculate_portfolio_gains(
        total_invested=total_invested,
        portfolio_value=portfolio_value,
        pocket_balance=pocket_balance,
        total_sip_shares=base_summary["total_sip_shares"],
        total_bonus_shares=base_summary["total_bonus_shares"],
        current_price=live_price,
    )

    applied_bonuses = [
        {"date": ev["record_date"], "ratio": ev["ratio"], "shares_added": ev["bonus_shares"]}
        for row in ledger_rows for ev in row.get("bonus_events", [])
    ]

    summary = {
        **base_summary,
        "user_id": user_id,
        "investor_name": req.investor_name,
        "stock_name": req.stock_name.upper(),
        "profit_loss": profit_loss,
        "profit_loss_pct": profit_loss_pct,
        "gains": gains,
        "applied_bonuses": applied_bonuses,
        "bonus_value": round(base_summary["total_bonus_shares"] * live_price, 2),
        "base_amount": req.base_amount,   
        "step_amount": req.step_amount,   
        "cycle_years": req.cycle_years,   
    }
    return ledger_rows, summary, user_id

# API Endpoints

@app.get("/api/stocks")
def list_available_stocks():
    csv_files = list(DATA_DIR.glob("*.csv"))
    stocks = [f.stem.upper() for f in csv_files if f.stem.lower() not in ("holidays_list", "bonus_events")]
    return {"available_stocks": stocks, "count": len(stocks)}

@app.get("/api/bonus-events/{stock_name}", response_model=BonusHistoryResponse)
def get_bonus_events(stock_name: str):
    key = stock_name.upper()
    if not (DATA_DIR / f"{key}.csv").exists():
        raise HTTPException(status_code=404, detail=f"No stock CSV found for '{stock_name}'.")

    events = bonus_data.get_bonus_events_for_stock(stock_name)
    serializable_events = [{
        "record_date": str(ev["record_date"].date()),
        "ratio": ev["ratio"],
        "bonus_num": ev["bonus_num"],
        "bonus_den": ev["bonus_den"],
        "note": ev["note"]
    } for ev in events]

    return {"stock_name": key, "event_count": len(serializable_events), "bonus_events": serializable_events}


@app.post("/api/generate-ledger", response_model=LedgerResponse)
def generate_ledger(req: LedgerRequest):
    try:
        ledger_rows, summary, user_id = run_simulation(req)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
 
    if not ledger_rows:
        raise HTTPException(status_code=400, detail="No transactions generated.")
 
    flat_rows = [{k: v for k, v in row.items() if k != "bonus_events"} for row in ledger_rows]
    session_df = pd.DataFrame(flat_rows)
 
    for col in ("target_date", "actual_invest_date"):
        if col in session_df.columns:
            session_df[col] = pd.to_datetime(session_df[col])
 
    agent.USER_SESSION_CACHE[user_id] = session_df
    print(f"[Session] Stored {len(session_df)} rows for user '{user_id}' in memory.")
 
    return {"summary": summary, "ledger": ledger_rows}

@app.post("/api/export-csv") 
def export_ledger_as_csv(req: LedgerRequest):
    try:
        ledger_rows, summary, _ = run_simulation(req)
    except HTTPException: raise
    except Exception as e: raise HTTPException(status_code=500, detail=str(e))

    if not ledger_rows: raise HTTPException(status_code=400, detail="No data to export.")

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow(["PORTFOLIO SUMMARY"])
    flat_fields = ["user_id", "investor_name", "stock_name", "total_invested_amount", "total_sip_shares", "total_bonus_shares", "total_shares_acquired", "current_live_share_price", "total_portfolio_value", "final_pocket_balance", "profit_loss", "profit_loss_pct"]
    for field in flat_fields: writer.writerow([field, summary.get(field, "")])

    writer.writerow([])
    writer.writerow(["PORTFOLIO GAINS"])
    for key, value in summary.get("gains", {}).items(): writer.writerow([key, value])

    writer.writerow([])
    writer.writerow(["TRANSACTION LEDGER"])
    headers = [k for k in ledger_rows[0].keys() if k != "bonus_events"]
    writer.writerow(headers)
    for row in ledger_rows: writer.writerow([row[h] for h in headers])

    output.seek(0)
    filename = f"{summary['user_id']}_{req.stock_name.upper()}_SIP_Ledger.csv"
    return StreamingResponse(iter([output.getvalue()]), media_type="text/csv", headers={"Content-Disposition": f"attachment; filename={filename}"})

@app.get("/api/next-sip-date/{stock_name}")
def get_next_sip_date(stock_name: str, anchor_day: int = 15):
    df, price_lookup = get_stock_data(stock_name)
    today = pd.Timestamp.today().normalize()
    target = today.replace(day=anchor_day)
    if target < today: target = (today + pd.DateOffset(months=1)).replace(day=anchor_day)

    try:
        next_date = utils.get_next_business_date(target, df)
        price = utils.get_price(price_lookup, next_date)
    except (ValueError, KeyError):
        return {"message": "No upcoming trading data available", "next_invest_date": None}

    return {"stock_name": stock_name.upper(), "target_date": str(target.date()), "next_invest_date": str(next_date.date()), "current_price": price}

@app.post("/api/analyze/{stock_name}")
def analyze_news_endpoint(stock_name: str):
    scraper.fetch_and_store_news(stock_name)
    return agent.analyze_stock_news(stock_name)

@app.post("/api/chat", tags=["Agent"])
def chat_endpoint(req: ChatRequest):
    """Passes the user request to the agent.py file"""
    reply = agent.handle_chat_message(
        req.user_id,
        req.user_message, 
        req.stock_name, 
        req.portfolio_profit_pct, 
        req.current_price,
        req.portfolio_value,  
        req.total_invested,
        req.base_amount,      
        req.step_amount,      
        req.cycle_years
    )
    return {"reply": reply}

@app.get("/api/session-status/{user_id}")
def session_status(user_id: str):
    """Debug endpoint — check whether a session exists for a given user."""
    if user_id in agent.USER_SESSION_CACHE:
        df = agent.USER_SESSION_CACHE[user_id]
        return {"user_id": user_id, "rows": len(df), "columns": list(df.columns)}
    return {"user_id": user_id, "rows": 0, "message": "No active session. Run a simulation first."}