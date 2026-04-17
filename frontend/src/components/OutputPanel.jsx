import "./OutputPanel.css";

export default function OutputPanel({ result }) {
  if (!result) {
    return (
      <div className="empty-state">
        <p>Fill details</p>
      </div>
    );
  }

  function exportCSV() {
    if (!result || !result.ledger) return;
    
    // Updated headers to match your Excel screenshot
    const headers = [
      "txn_id", "user_id", "investor_name", "stock_name", "target_date", 
      "actual_invest_date", "anchor_day", "is_anniversary", "deposit_amount", 
      "share_price", "pocket_before", "total_available", "shares_bought", 
      "money_spent", "pocket_remaining", "total_shares_acquired"
    ];

    // Updated rows to map all the new fields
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
      row.total_shares_acquired
    ]);

    const csvContent = [
      headers.join(","), 
      ...rows.map(r => r.join(","))
    ].join("\n");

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

  return (
    <div className="results-wrapper">
      
      <div className="results-header">
        <h3>Investor Plan</h3>
        <button className="btn-export" onClick={exportCSV}>
          Export as CSV
        </button>
      </div>

      <div className="metrics-grid">
        <div className="metric-card">
          <small>Total Invested</small>
          <strong>Rs. {result.summary.total_invested_amount}</strong>
        </div>
        <div className="metric-card">
          <small>Portfolio Value</small>
          <strong>Rs. {result.summary.total_portfolio_value}</strong>
        </div>
        <div className="metric-card">
          <small>Total Shares</small>
          <strong>{result.summary.total_shares_acquired}</strong>
        </div>
      </div>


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
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      
    </div>
  );
}