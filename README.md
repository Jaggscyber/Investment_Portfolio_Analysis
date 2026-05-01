# Invesment Portfolio Analysis

-This is a application that calculates Systematic Investment Plan (SIP) returns using real stock data 
-It includes a chat feature that lets users ask questions directly about their calculated portfolio.

## Tech Stack

Frontend: React
Backend: Python, FastAPI, Pandas
Database: DuckDB, SQLite
AI Integration: OpenAI API

### Backend
1. `cd backend`
2. Install the required Python packages: `pip install -r requirements.txt`
3. Create a file named `.env` in the backend folder and add your OpenAI API key: `OPENAI_API_KEY=your_api_key_here`
4. Run the server:  `uvicorn app.main:app --reload`.

### 2. Start the Frontend
1. `cd frontend`
2. Install the required Node packages: `npm install`
3. Run the development server: `npm run dev`