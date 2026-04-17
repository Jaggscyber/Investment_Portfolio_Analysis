from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_list_available_stocks():
    response = client.get("/api/stocks")
    assert response.status_code == 200
 
    data = response.json()
    assert "available_stocks" in data
    assert "count" in data