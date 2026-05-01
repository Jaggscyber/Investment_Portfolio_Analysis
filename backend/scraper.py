import os
import sqlite3
import urllib.parse
from datetime import datetime
import feedparser
import pandas as pd

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "scraper_cache.db")

def init_db():
    """Ensures the local SQLite cache table exists before any scraping begins."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS news_articles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            stock_name TEXT,
            headline TEXT UNIQUE,
            source TEXT,
            url TEXT,
            published_at TEXT,
            scraped_at TEXT
        )
    ''')
    conn.commit()
    conn.close()

init_db()

def fetch_and_store_news(stock_name: str) -> int:
    """
    Fetches the latest 7 days of news for a given stock name
    from the top 3 financial news publishers. //top listed during search
    """
    query = f'"{stock_name}" stock when:7d (site:economictimes.indiatimes.com OR site:moneycontrol.com OR site:livemint.com)'
    encoded_query = urllib.parse.quote(query)
    rss_url = f"https://news.google.com/rss/search?q={encoded_query}&hl=en-IN&gl=IN&ceid=IN:en"
    
    feed = feedparser.parse(rss_url)
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    new_articles = 0
    
    for entry in feed.entries[:10]:
        source = entry.source.title if hasattr(entry, 'source') else "Financial News"
        
        try:
            cursor.execute('''
                INSERT OR IGNORE INTO news_articles 
                (stock_name, headline, source, url, published_at, scraped_at)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', 
            (stock_name.upper(), entry.title, source, entry.link, entry.published, datetime.now().isoformat()))
            
            if cursor.rowcount > 0:
                new_articles += 1
        except sqlite3.Error as e:
            print(f"Database insertion error: {e}")
            continue
            
    conn.commit()
    conn.close()
    return new_articles


def get_recent_news(stock_name: str, limit: int = 5) -> list:
    """
    Retrieves the most recent news for the requested stock from the local SQLite cache.
    """
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Filters by stock_name
    cursor.execute('''
        SELECT headline, source, published_at, url 
        FROM news_articles 
        WHERE stock_name = ? 
        ORDER BY published_at DESC LIMIT ?
    ''', (stock_name.upper(), limit))
    
    columns = [col[0] for col in cursor.description]
    articles = [dict(zip(columns, row)) for row in cursor.fetchall()]
    
    conn.close()
    return articles


def export_news_to_excel():
    """Reads the scraped news from SQLite and saves it to an Excel file"""
    try:
        conn = sqlite3.connect(DB_PATH)
        df = pd.read_sql_query("SELECT * FROM news_articles", conn)
        
        export_dir = os.path.join(BASE_DIR, "data")
        os.makedirs(export_dir, exist_ok=True)
        
        excel_path = os.path.join(export_dir, "scraped_news.xlsx")
        df.to_excel(excel_path, index=False)
        
        conn.close()
        print(f"Successfully exported {len(df)} articles to {excel_path}")
    except Exception as e:
        print(f"Failed to export to Excel: {e}")