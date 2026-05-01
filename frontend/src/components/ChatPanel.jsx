import React, { useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import './ChatPanel.css';

export default function ChatPanel({ userId, stockName, portfolioProfitPct, currentPrice, portfolioValue, totalInvested, baseAmount, stepAmount, cycleYears, onClose }) {
  const [messages, setMessages] = useState([
    { role: 'agent', text: `Welcome! I'm your Investor Guidance Agent. How can I assist you with your portfolio today?` }
  ]);
  const [inputText, setInputText] = useState('');
  const [isChatting, setIsChatting] = useState(false);

  const handleSendMessage = async () => {
      if (!inputText.trim()) return;
      const userMsg = inputText;
      setInputText('');
      setMessages(prev => [...prev, { role: 'user', text: userMsg }]);
      setIsChatting(true);

      try {
        const response = await fetch('http://localhost:8000/api/chat', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            user_id: userId, 
            user_message: userMsg,  
            stock_name: stockName || "UNKNOWN",
            
            portfolio_profit_pct: Number(portfolioProfitPct) || 0.0,
            current_price: Number(currentPrice) || 0.0,
            portfolio_value: Number(portfolioValue) || 0.0,
            total_invested: Number(totalInvested) || 0.0,
            base_amount: Number(baseAmount) || 0.0,
            step_amount: Number(stepAmount) || 0.0,
            cycle_years: Number(cycleYears) || 1
          })
        });
        
      const data = await response.json();
      setMessages(prev => [...prev, { role: 'agent', text: data.reply }]);
    } catch (error) {
      setMessages(prev => [...prev, { role: 'agent', text: "Error connecting to AI." }]);
    }
    setIsChatting(false);
  };

  return (
    <div className="chat-panel-container">
      <div className="chat-panel-header">
        <strong className="chat-panel-title">Invest AI</strong>
        <button className="chat-panel-close" onClick={onClose}>✕</button>
      </div>

      <div className="chat-panel-messages">
        {messages.map((msg, idx) => (
          <div 
            key={idx} 
            className={`chat-message ${msg.role === 'user' ? 'chat-message-user' : 'chat-message-agent'}`}
          >
            {msg.role === 'agent' ? (
              <ReactMarkdown 
              remarkPlugins={[remarkGfm]}
              components={{
                table: ({node, ...props}) => (
                  <div className="table-wrapper">
                    <table {...props} />
                  </div>
                )
              }}
            >
              {msg.text}
            </ReactMarkdown>
            ) : (
              msg.text
            )}
          </div>
        ))}
        {isChatting && (
          <div className="chat-typing-indicator">
            Agent is reviewing your portfolio and request...
          </div>
        )}
      </div>

      <div className="chat-input-area">
        <input 
          type="text" 
          value={inputText}
          onChange={(e) => setInputText(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && handleSendMessage()}
          placeholder="Ask about your portfolio, news, or data..."
          className="chat-input-field"
        />
        <button 
          className="chat-send-button" 
          onClick={handleSendMessage} 
          disabled={isChatting}
        > 
          Send
        </button>
      </div>
    </div>
  );
}