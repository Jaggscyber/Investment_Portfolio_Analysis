import { useState } from "react";
import "./InputPanel.css";

const API_BASE = "http://localhost:8000";
const STOCK_OPTIONS = ["TCS", "WIPRO"];

export default function InputPanel({ onResult }) {
  const [form, setForm] = useState({
    investor_name: "",
    user_id: "",
    stock_name: "TCS",
    start_date: "",
    end_date: "",
    base_amount: "",
    step_amount: "",
    cycle_years: "",
    anchor_day: "",
  });

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  function handleChange(e) {
    setForm({ ...form, [e.target.name]: e.target.value });
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setError(null);
    setLoading(true);

    try {
      const res = await fetch(`${API_BASE}/api/generate-ledger`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ...form,
          base_amount: Number(form.base_amount),
          step_amount: Number(form.step_amount),
          cycle_years: Number(form.cycle_years),
          anchor_day: Number(form.anchor_day),
        }),
      });

      if (!res.ok) {
        const errData = await res.json();
        throw new Error(errData.detail || "Failed to fetch data");
      }

      const data = await res.json();
      
      if (!form.user_id && data.summary && data.summary.user_id) {
        setForm(prevForm => ({ ...prevForm, user_id: data.summary.user_id }));
      }

      onResult(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="input-wrapper">
      <h2>SIP Calculator</h2>
      <form onSubmit={handleSubmit}>
        
        {/* ROW 1 */}
        <div className="form-row">
          <div className="form-group">
            <label>Investor Name</label>
            <input name="investor_name" value={form.investor_name} onChange={handleChange} placeholder="Enter your name" required />
          </div>
          <div className="form-group">
            <label>User ID</label>
            <input name="user_id" value={form.user_id} onChange={handleChange} placeholder="Unique ID" />
          </div>
        </div>

        {/* FULL WIDTH */}
        <div className="form-group">
          <label>Stock Dataset</label>
          <select name="stock_name" value={form.stock_name} onChange={handleChange}>
            {STOCK_OPTIONS.map((s) => (
              <option key={s} value={s}>{s}</option>
            ))}
          </select>
        </div>

        {/* ROW 2 */}
        <div className="form-row">
          <div className="form-group">
            <label>Start Date</label>
            <input type="date" name="start_date" value={form.start_date} onChange={handleChange} required />
          </div>
          <div className="form-group">
            <label>End Date</label>
            <input type="date" name="end_date" value={form.end_date} onChange={handleChange} required />
          </div>
        </div>

        {/* ROW 3 */}
        <div className="form-row">
          <div className="form-group">
            <label>Base Amount (Rs.)</label>
            <input type="number" name="base_amount" value={form.base_amount} onChange={handleChange} placeholder="in Rs." min="1" required />
          </div>
          <div className="form-group">
            <label>Step-Up (Rs.)</label>
            <input type="number" name="step_amount" value={form.step_amount} onChange={handleChange} placeholder="in Rs." min="0" required />
          </div>
        </div>

        {/* ROW 4 */}
        <div className="form-row">
          <div className="form-group">
            <label>Step-Up Every (yrs)</label>
            <input type="number" name="cycle_years" value={form.cycle_years} onChange={handleChange} placeholder="" min="1" required />
          </div>
          <div className="form-group">
            <label>SIP Day (1–31)</label>
            <input type="number" name="anchor_day" value={form.anchor_day} onChange={handleChange} placeholder="" min="1" max="31" required />
          </div>
        </div>

        {error && <div className="error-box">{error}</div>}

        <button type="submit" disabled={loading}>
          {loading ? "Loading..." : "Submit"}
        </button>
      </form>
    </div>
  );
}