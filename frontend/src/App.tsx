import { useState } from "react";

import { AvailableFundsTab } from "./components/AvailableFundsTab";
import { CompareFundsTab } from "./components/CompareFundsTab";
import { ComparePortfoliosTab } from "./components/ComparePortfoliosTab";

type Tab = "funds" | "portfolios" | "available";

const TABS: { id: Tab; label: string }[] = [
  { id: "funds", label: "Comparar Fondos" },
  { id: "portfolios", label: "Comparar Carteras" },
  { id: "available", label: "Fondos Disponibles" },
];

export default function App() {
  const [tab, setTab] = useState<Tab>("funds");

  return (
    <div className="app">
      <header className="app-header">
        <h1>Fund Portfolio Bench</h1>
        <p className="subtitle">
          Compara fondos y carteras de fondos de inversión
        </p>
      </header>

      <nav className="tabs">
        {TABS.map((item) => (
          <button
            key={item.id}
            type="button"
            className={`tab ${tab === item.id ? "active" : ""}`}
            onClick={() => setTab(item.id)}
          >
            {item.label}
          </button>
        ))}
      </nav>

      {/* Las tres pestañas se mantienen montadas: cambiar de pestaña conserva
          la comparación y el estado de cada una. */}
      <main>
        <div hidden={tab !== "funds"}>
          <CompareFundsTab />
        </div>
        <div hidden={tab !== "portfolios"}>
          <ComparePortfoliosTab />
        </div>
        <div hidden={tab !== "available"}>
          <AvailableFundsTab />
        </div>
      </main>
    </div>
  );
}
