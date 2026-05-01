import os
import pandas as pd
import duckdb
from openai import OpenAI
from dotenv import load_dotenv
import scraper

load_dotenv()
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

# CENTRALIZED CACHES (Global)
USER_SESSION_CACHE: dict = {}
CHAT_HISTORIES: dict = {}

def _append_to_history(user_id: str, role: str, content: str):
    history = CHAT_HISTORIES.setdefault(user_id, [])
    history.append({"role": role, "content": content})
    if len(history) > 10:
        CHAT_HISTORIES[user_id] = history[-10:]

def classify_intent(user_message: str) -> str:
    router_prompt = """
    Classify the user's message into ONE category:
    1. GENERAL: Basic financial definitions.
    2. MATH: Asking about portfolio calculations or projections.
    3. MARKET: Stock news, buy/sell advice.
    4. DATABRICKS_SQL: Asking for historical data, performance, highest/lowest prices, or table data.
    Respond ONLY with the exact word: GENERAL, MATH, MARKET, or DATABRICKS_SQL.
    """
    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "system", "content": router_prompt}, {"role": "user", "content": user_message}],
            temperature=0.0
        )
        return response.choices[0].message.content.strip().upper()
    except:
        return "DATABRICKS_SQL"

def generate_sql_from_text(user_message: str) -> str:
    sql_prompt = """
    You are a SQL expert. Convert the user's request into a valid SQL query.
    
    Table Name: user_portfolio
    Columns: txn_id (INT), user_id (STRING), investor_name (STRING), stock_name (STRING), target_date (DATE), actual_invest_date (DATE), deposit_amount (FLOAT), share_price (FLOAT), shares_bought (INT), total_shares_acquired (INT)
    
    CRITICAL RULES:
    1. Return ONLY the raw SQL query. Do NOT wrap it in markdown blocks.
    2. Always query the table named 'user_portfolio'.
    3. Date columns are standard SQL dates. Use standard YYYY-MM-DD formats.
    """
    response = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "system", "content": sql_prompt}, {"role": "user", "content": user_message}],
        temperature=0.0
    )
    return response.choices[0].message.content.strip()

def handle_chat_message(user_id: str, user_message: str, stock_name: str, profit_pct: float, current_price: float, portfolio_value: float, total_invested: float, base_amount: float, step_amount: float, cycle_years: int) -> str:
    
    intent = classify_intent(user_message)
    print(f"classified as [{intent}]")
    
    system_prompt = ""

    if intent == "GENERAL":
        system_prompt = f"You are a helpful financial tutor. Answer the user's general finance question simply and clearly. Do not give direct investment advice for {stock_name}."
    
    elif intent == "MATH":
        system_prompt = f"""
        You are an analytical financial advisor for {stock_name}.
        Total Invested: Rs.{total_invested} | Portfolio Value: Rs.{portfolio_value} | Monthly SIP: Rs.{base_amount}
        Answer the user's mathematical question using this exact data. YOU MUST DO THE MATH. Give a final estimated numerical answer.
        """
        
    elif intent == "MARKET":
        scraper.fetch_and_store_news(stock_name)
        articles = scraper.get_recent_news(stock_name, limit=5)
        news_text = "\n".join([f"- Source: {a['source']} | Headline: {a['headline']}" for a in articles]) if articles else "No recent news."
        
        system_prompt = f"""
        You are an elite financial AI advisor for {stock_name}. 
        Current Profit: {profit_pct}%
        [LATEST SCRAPED NEWS]: {news_text}
        Evaluate the news against the user's profit and answer their question. Quote specific headlines as proof.
        """

    elif intent == "DATABRICKS_SQL":
        user_df = USER_SESSION_CACHE.get(user_id)
        if user_df is None and len(USER_SESSION_CACHE) > 0:
            latest_id = list(USER_SESSION_CACHE.keys())[-1]
            print(f"[DEBUG] React ID mismatch! Requested '{user_id}', but using latest '{latest_id}'")
            user_df = USER_SESSION_CACHE[latest_id]
        
        if user_df is None or user_df.empty:
            system_prompt = "Politely tell the user they need to run a simulation first to generate their transaction data."
        else:
            generated_sql = generate_sql_from_text(user_message)
            print(f"SQL Query: {generated_sql}")
            
            try:
                duckdb.register("user_portfolio", user_df)
                result_df = duckdb.query(generated_sql).df()
                duckdb.unregister("user_portfolio")
            
                if result_df.empty:
                    system_prompt = "Tell the user politely that you couldn't find any data matching that request."
                else:
                    raw_data = result_df.to_markdown(index=False)
                    system_prompt = f"""
                    You are a financial data analyst. You just ran a database query.
                    [DATA RESULTS]
                    \n{raw_data}\n
                    
                    CRITICAL RULES:
                    1. You MUST print the EXACT markdown table from [DATA RESULTS] at the very beginning of your response.
                    2. Below the table, write a brief 1-sentence summary explaining the data.
                    """
            except Exception as e:
                print(f"DuckDB Error: {e}")
                system_prompt = f"Tell the user there was a technical error running their query: {str(e)}"

    _append_to_history(user_id, "user", user_message)
    messages_payload = [{"role": "system", "content": system_prompt}] + CHAT_HISTORIES.get(user_id, [])
    
    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=messages_payload,
            temperature=0.1
        )
        ai_reply = response.choices[0].message.content
        _append_to_history(user_id, "assistant", ai_reply)
        return ai_reply
    except Exception as e:
        return f"AI Error: {str(e)}"