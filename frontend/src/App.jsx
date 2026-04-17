import { useState } from "react";
import InputPanel from "./components/InputPanel";
import OutputPanel from "./components/OutputPanel";
import "./App.css";

export default function App() {
  const [result, setResult] = useState(null);

  return (
    <div className="layout-container">
      <div className="left-panel">
        <InputPanel onResult={setResult} />
      </div>
      <div className="right-panel">
        <OutputPanel result={result} />
      </div>
    </div>
  );
}