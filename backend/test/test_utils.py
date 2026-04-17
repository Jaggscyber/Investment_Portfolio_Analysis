import pytest
import pandas as pd
from utils import calculate_total_money, get_month_start, calculate_trade

def test_calculate_total_money():
    deposit = 1000.0
    pocket_balance = 250.5
    result = calculate_total_money(deposit, pocket_balance)
    assert result == 1250.5

def test_get_month_start():
    ts = pd.Timestamp("2026-04-15")
    assert get_month_start(ts) == pd.Timestamp("2026-04-01")

def test_calculate_trade_success():
    shares, remaining = calculate_trade(2500.0, 1000.0)
    assert shares == 2
    assert remaining == 500.0


def test_calculate_trade_invalid_price():
    with pytest.raises(ValueError):
        calculate_trade(1000.0, -50.0)