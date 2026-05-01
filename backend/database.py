import os
import pandas as pd
from databricks import sql
from dotenv import load_dotenv

load_dotenv()

def execute_databricks_query(sql_query: str) -> pd.DataFrame:
    try:
        connection = sql.connect(
            server_hostname=os.getenv("DATABRICKS_HOST"),
            http_path=os.getenv("DATABRICKS_HTTP_PATH"),
            access_token=os.getenv("DATABRICKS_TOKEN"),
            catalog="workspace",
            schema="portfolio_app"
        )
        df = pd.read_sql(sql_query, connection)
        connection.close()
        
        return df
    except Exception as e:
        print(f"Database Error: {e}")
        return pd.DataFrame()