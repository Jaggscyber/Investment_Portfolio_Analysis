import React, { useState } from "react";
import "./OutputPanel.css";
import ChatPanel from './ChatPanel';

export default function OutputPanel({ result }) {
  const [isChatOpen, setIsChatOpen] = useState(false); 

  if (!result) {
    return (
      <div className="empty-state">
        <p>Fill details</p>
      </div>
    );
  }

  function exportCSV() {
    if (!result || !result.ledger) return;
    
    const headers = [
      "txn_id", "user_id", "investor_name", "stock_name", "target_date", 
      "actual_invest_date", "anchor_day", "is_anniversary", "deposit_amount", 
      "share_price", "pocket_before", "total_available", "shares_bought", 
      "money_spent", "pocket_remaining", "total_shares_acquired",
      "bonus_shares_received", "total_bonus_shares"
    ];

    const rows = result.ledger.map(row => [
      row.txn_id,
      row.user_id,
      row.investor_name,
      row.stock_name,
      row.target_date,
      row.actual_invest_date,
      row.anchor_day,
      row.is_anniversary ? "TRUE" : "FALSE",
      row.deposit_amount,
      row.share_price,
      row.pocket_before,
      row.total_available,
      row.shares_bought,
      row.money_spent,
      row.pocket_remaining,
      row.total_shares_acquired,
      row.bonus_shares_received ?? 0,
      row.total_bonus_shares ?? 0,
    ]);

    const csvContent = [
      headers.join(","),rows.map(r => r.join(","))].join("\n");

    const blob = new Blob([csvContent], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `SIP_Ledger_${result.summary.stock_name}.csv`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  }

  const s = result.summary;
  const g = s.gains || {};
  const isProfit = s.profit_loss >= 0;

  let bonusCount = 0;
  let lastRatio = 'N/A';
  
  result.ledger.forEach(row => {
    if (row.bonus_events && row.bonus_events.length > 0) {
      bonusCount += row.bonus_events.length;
      row.bonus_events.forEach(ev => {
        lastRatio = ev.ratio;
      });
    }
  });

  return (
    <div className="results-wrapper">
      
      <div className="results-header">
        <h3>Investor Plan</h3>
        <div style={{ display: 'flex', gap: '10px' }}>
          <button className="btn-chat" onClick={() => setIsChatOpen(true)}>
            Chat
          </button>
          <button className="btn-export" onClick={exportCSV}>
            Export as CSV
          </button>
        </div>
      </div>

      <div className="metrics-grid">
        <div className="metric-card">
          <small>Total Invested</small>
          <strong>Rs.{s.total_invested_amount.toLocaleString()}</strong>
        </div>
        <div className="metric-card">
          <small>Portfolio Value</small>
          <strong>Rs.{s.total_portfolio_value.toLocaleString()}</strong>
        </div>
        <div className="metric-card">
          <small>Total Shares</small>
          <strong>{s.total_shares_acquired.toLocaleString()}</strong>
        </div>
        <div className="metric-card">
          <small>{isProfit ? "Total Profit" : "Total Loss"}</small>
          <strong>{isProfit ? "+" : ""}Rs.{s.profit_loss.toLocaleString()}</strong>
          <span className="metric-pct">
            {isProfit ? "▲" : "▼"} {Math.abs(s.profit_loss_pct)}%
          </span>
        </div>
      </div>

      {g && (
        <div className="gains-grid">
          <div className="gains-item">
            <span className="gains-label">Avg Cost / Share</span>
            <span className="gains-value">Rs.{g.effective_cost_per_share?.toLocaleString() ?? 0}</span>
          </div>
          <div className="gains-item">
            <span className="gains-label">Current Price</span>
            <span className="gains-value">Rs.{g.current_value_per_share?.toLocaleString() ?? 0}</span>
          </div>
          <div className="gains-item">
            <span className="gains-label">SIP Shares</span>
            <span className="gains-value">{g.total_sip_shares?.toLocaleString() ?? 0}</span>
          </div>
          <div className="gains-item">
            <span className="gains-label">Bonus Given</span>
            <span className="gains-value">{bonusCount}</span>
          </div>
          <div className="gains-item">
            <span className="gains-label">Bonus Shares</span>
            <span className="gains-value">{g.total_bonus_shares?.toLocaleString() ?? 0}</span>
          </div>
          <div className="gains-item">
            <span className="gains-label">Ratio</span>
            <span className="gains-value">{lastRatio}</span>
          </div>
          <div className="gains-item">
            <span className="gains-label">Bonus Value</span>
            <span className="gains-value">Rs.{g.bonus_value?.toLocaleString() ?? 0}</span>
          </div>
        </div>
      )}

      <div className="table-container">
        <table>
          <thead>
            <tr>
              <th>txn_id</th>
              <th>user_id</th>
              <th>investor_name</th>
              <th>stock_name</th>
              <th>target_date</th>
              <th>actual_invest_date</th>
              <th>anchor_day</th>
              <th>is_anniversary</th>
              <th>deposit_amount</th>
              <th>share_price</th>
              <th>pocket_before</th>
              <th>total_available</th>
              <th>shares_bought</th>
              <th>money_spent</th>
              <th>pocket_remaining</th>
              <th>total_shares_acquired</th>
              <th>bonus_shares_received</th>
              <th>total_bonus_shares</th>
            </tr>
          </thead>
          <tbody>
            {result.ledger.map((row) => (
              <tr key={row.txn_id}>
                <td>{row.txn_id}</td>
                <td>{row.user_id}</td>
                <td>{row.investor_name}</td>
                <td>{row.stock_name}</td>
                <td>{row.target_date}</td>
                <td>{row.actual_invest_date}</td>
                <td>{row.anchor_day}</td>
                <td>{row.is_anniversary ? "TRUE" : "FALSE"}</td>
                <td>{row.deposit_amount}</td>
                <td>{row.share_price}</td>
                <td>{row.pocket_before}</td>
                <td>{row.total_available}</td>
                <td>{row.shares_bought}</td>
                <td>{row.money_spent}</td>
                <td>{row.pocket_remaining}</td>
                <td>{row.total_shares_acquired}</td>
                <td>{row.bonus_shares_received ?? 0}</td>
                <td>{row.total_bonus_shares ?? 0}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div 
        className="chat-modal-overlay" 
        style={{ display: isChatOpen ? 'flex' : 'none' }} 
        onClick={() => setIsChatOpen(false)}
      >
        <div onClick={(e) => e.stopPropagation()}>
          <ChatPanel
            userId={s.user_id}userId={s.user_id}
            stockName={s.stock_name}
            portfolioProfitPct={s.profit_loss_pct}
            currentPrice={s.current_live_share_price}
            portfolioValue={s.total_portfolio_value}
            totalInvested={s.total_invested_amount}
            baseAmount={s.base_amount}  
            stepAmount={s.step_amount}  
            cycleYears={s.cycle_years}  
            onClose={() => setIsChatOpen(false)}
          />
        </div>
      </div>
    </div>
  );
}