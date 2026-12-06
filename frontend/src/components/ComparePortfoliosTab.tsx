import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { comparePortfolios, type PortfolioInput } from "../api/client";
import type {
  ChartSeries,
  Fund,
  Period,
  PortfolioImportResponse,
  RebalanceFrequency,
} from "../types";
import { ComparisonChart } from "./ComparisonChart";
import { FundCombobox } from "./FundCombobox";
import { PeriodSelector } from "./PeriodSelector";
import { PortfolioImport } from "./PortfolioImport";

const PORTFOLIO_COUNT = 5;
const PORTFOLIO_COLORS = ["#4878b8", "#3d7a5a", "#a07838", "#944040", "#685098"];

const REBALANCE_OPTIONS: { value: RebalanceFrequency; label: string }[] = [
  { value: "anual", label: "Anual" },
  { value: "buy_and_hold", label: "Sin rebalanceo" },
  { value: "trimestral", label: "Trimestral" },
  { value: "mensual", label: "Mensual" },
  { value: "diario", label: "Diario" },
];

interface HoldingState {
  id: number;
  fund: Fund | null;
  weight: number;
  /** Problema de la importación en esta fila; se borra al editarla. */
  issue?: string;
}

interface PortfolioState {
  name: string;
  holdings: HoldingState[];
}

let holdingSeq = 0;
const newHolding = (): HoldingState => ({
  id: ++holdingSeq,
  fund: null,
  weight: 0,
});

function initialPortfolios(): PortfolioState[] {
  return Array.from({ length: PORTFOLIO_COUNT }, (_, i) => ({
    name: `Cartera ${i + 1}`,
    holdings: [newHolding()],
  }));
}

/** Carteras del formulario a partir de una importación (vacío donde no se pudo leer). */
function fromImport(result: PortfolioImportResponse): PortfolioState[] {
  return Array.from({ length: PORTFOLIO_COUNT }, (_, i) => {
    const imported = result.portfolios[i];
    if (!imported || imported.holdings.length === 0) {
      return { name: imported?.name ?? `Cartera ${i + 1}`, holdings: [newHolding()] };
    }
    return {
      name: imported.name,
      holdings: imported.holdings.map((h) => ({
        id: ++holdingSeq,
        fund: h.fund,
        weight: h.weight ?? 0,
        issue: h.issue ?? undefined,
      })),
    };
  });
}

function weightSum(portfolio: PortfolioState): number {
  return portfolio.holdings
    .filter((h) => h.fund)
    .reduce((acc, h) => acc + h.weight, 0);
}

function isValid(portfolio: PortfolioState): boolean {
  const funded = portfolio.holdings.filter((h) => h.fund);
  return funded.length >= 1 && Math.abs(weightSum(portfolio) - 100) < 0.01;
}

function toPayload(portfolio: PortfolioState): PortfolioInput {
  return {
    name: portfolio.name,
    holdings: portfolio.holdings
      .filter((h): h is HoldingState & { fund: Fund } => h.fund !== null)
      .map((h) => ({ isin: h.fund.isin, weight: h.weight })),
  };
}

export function ComparePortfoliosTab() {
  const [portfolios, setPortfolios] = useState<PortfolioState[]>(
    initialPortfolios,
  );
  const [compared, setCompared] = useState<PortfolioInput[] | null>(null);
  const [period, setPeriod] = useState<Period>("inicio_comun");
  const [rebalance, setRebalance] = useState<RebalanceFrequency>("anual");
  const [customFrom, setCustomFrom] = useState("");
  const [customTo, setCustomTo] = useState("");

  const payload: PortfolioInput[] = portfolios.filter(isValid).map(toPayload);

  const hasChanges =
    JSON.stringify(payload) !== JSON.stringify(compared ?? null);
  const canCompare = payload.length >= 1 && hasChanges;

  const query = useQuery({
    queryKey: ["compare-portfolios", compared, period, rebalance, customFrom, customTo],
    queryFn: () =>
      comparePortfolios({
        portfolios: compared as PortfolioInput[],
        period,
        rebalance,
        date_from: period === "custom" ? customFrom || undefined : undefined,
        date_to: period === "custom" ? customTo || undefined : undefined,
      }),
    enabled: compared !== null && compared.length >= 1,
    placeholderData: keepPreviousData,
  });

  function update(index: number, updater: (p: PortfolioState) => PortfolioState) {
    setPortfolios((prev) => prev.map((p, i) => (i === index ? updater(p) : p)));
  }

  const chartSeries: ChartSeries[] =
    query.data?.series.map((serie) => ({
      id: serie.name,
      label: serie.name,
      points: serie.points,
      returnPct: serie.return_pct,
      annualized: serie.annualized,
    })) ?? [];

  return (
    <div>
      <PortfolioImport
        hasData={portfolios.some((p) => p.holdings.some((h) => h.fund))}
        onImport={(result) => setPortfolios(fromImport(result))}
      />

      <div className="portfolio-grid">
        {portfolios.map((portfolio, pIndex) => {
          const sum = weightSum(portfolio);
          const valid = isValid(portfolio);
          const color = PORTFOLIO_COLORS[pIndex];
          return (
            <div key={pIndex} className="portfolio-col">
              <span className="field-label">Nombre</span>
              <input
                className="portfolio-name-input"
                value={portfolio.name}
                onChange={(event) =>
                  update(pIndex, (p) => ({ ...p, name: event.target.value }))
                }
              />

              <div className="portfolio-card" style={{ borderColor: color }}>
                <span className="portfolio-card-title" style={{ color }}>
                  {portfolio.name}
                </span>

                {portfolio.holdings.map((holding, hIndex) => (
                  <div
                    key={holding.id}
                    className={`holding-row ${holding.issue ? "has-issue" : ""}`}
                    title={holding.issue}
                  >
                    <FundCombobox
                      value={holding.fund}
                      hideClear
                      onChange={(fund) =>
                        update(pIndex, (p) => ({
                          ...p,
                          holdings: p.holdings.map((h, i) =>
                            i === hIndex ? { ...h, fund, issue: undefined } : h,
                          ),
                        }))
                      }
                    />
                    <input
                      className="weight-input"
                      type="number"
                      min={0}
                      max={100}
                      step={0.01}
                      value={holding.weight === 0 ? "" : holding.weight}
                      placeholder="0"
                      onFocus={(e) => e.target.select()}
                      onChange={(event) => {
                        const val = parseFloat(event.target.value);
                        update(pIndex, (p) => ({
                          ...p,
                          holdings: p.holdings.map((h, i) =>
                            i === hIndex
                              ? { ...h, weight: isNaN(val) ? 0 : val, issue: undefined }
                              : h,
                          ),
                        }));
                      }}
                    />
                    <button
                      type="button"
                      className="holding-remove"
                      title="Quitar fondo"
                      onClick={() =>
                        update(pIndex, (p) => ({
                          ...p,
                          holdings:
                            p.holdings.length > 1
                              ? p.holdings.filter((_, i) => i !== hIndex)
                              : [newHolding()],
                        }))
                      }
                    >
                      ✕
                    </button>
                  </div>
                ))}

                <button
                  type="button"
                  className="add-fund-btn"
                  onClick={() =>
                    update(pIndex, (p) => ({
                      ...p,
                      holdings: [...p.holdings, newHolding()],
                    }))
                  }
                >
                  + Añadir fondo
                </button>

                <span
                  className={`weight-sum ${
                    portfolio.holdings.some((h) => h.fund)
                      ? valid
                        ? "ok"
                        : "bad"
                      : ""
                  }`}
                >
                  Pesos: {sum % 1 === 0 ? sum : sum.toFixed(2)} %{" "}
                  {valid ? "✓" : "(debe sumar 100 %)"}
                </span>
              </div>
            </div>
          );
        })}
      </div>

      <div className="period" style={{ marginTop: "1.6rem" }}>
        <div className="period-label">Frecuencia de rebalanceo:</div>
        <div className="period-buttons">
          {REBALANCE_OPTIONS.map((option) => (
            <button
              key={option.value}
              type="button"
              className={`period-btn ${rebalance === option.value ? "active" : ""}`}
              onClick={() => setRebalance(option.value)}
            >
              {option.label}
            </button>
          ))}
        </div>
      </div>

      {compared === null && payload.length === 0 && (
        <div className="banner">
          Añade al menos una cartera con fondos y pesos (que sumen 100 %) para
          ver la comparación.
        </div>
      )}
      {compared === null && payload.length >= 1 && (
        <div className="banner">
          Presiona &apos;Comparar carteras&apos; para ver la comparación.
        </div>
      )}
      {compared !== null && canCompare && (
        <div className="banner">
          Hay cambios sin aplicar — presiona &apos;Comparar carteras&apos; para
          actualizar.
        </div>
      )}
      {query.isError && (
        <div className="banner error">
          Error al obtener la comparación. ¿Está arrancado el backend?
        </div>
      )}

      <button
        type="button"
        className="primary-btn"
        disabled={!canCompare}
        onClick={() => setCompared(payload)}
      >
        Comparar carteras
      </button>

      {compared !== null && (
        <>
          <PeriodSelector
            period={period}
            onPeriod={setPeriod}
            customFrom={customFrom}
            customTo={customTo}
            onCustom={(from, to) => {
              setPeriod("custom");
              setCustomFrom(from);
              setCustomTo(to);
            }}
            resolvedFrom={query.data?.resolved_from ?? null}
            resolvedTo={query.data?.resolved_to ?? null}
          />

          {query.isFetching && <div className="banner">Actualizando…</div>}
          {query.data && (
            <ComparisonChart
              series={chartSeries}
              title={
                query.data.resolved_from
                  ? `Comparativa de carteras desde ${query.data.resolved_from}`
                  : "Comparativa de carteras — histórico completo"
              }
            />
          )}
        </>
      )}
    </div>
  );
}
