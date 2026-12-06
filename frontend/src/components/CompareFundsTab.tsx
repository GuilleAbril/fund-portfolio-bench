import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { compareFunds } from "../api/client";
import type { ChartSeries, Fund, Period } from "../types";
import { sameStringSet } from "../utils/equality";
import { ComparisonChart } from "./ComparisonChart";
import { FundCombobox } from "./FundCombobox";
import { PeriodSelector } from "./PeriodSelector";

const SLOTS = 10;

export function CompareFundsTab() {
  const [slots, setSlots] = useState<(Fund | null)[]>(Array(SLOTS).fill(null));
  // `compared` = instantánea de los ISINs de la última comparación lanzada.
  const [compared, setCompared] = useState<string[] | null>(null);
  const [period, setPeriod] = useState<Period>("inicio_comun");
  const [customFrom, setCustomFrom] = useState("");
  const [customTo, setCustomTo] = useState("");

  const selectedIsins = slots
    .filter((fund): fund is Fund => fund !== null)
    .map((fund) => fund.isin);

  // El botón se activa solo si la selección actual difiere de la comparada.
  const hasChanges = !sameStringSet(selectedIsins, compared);
  const canCompare = selectedIsins.length >= 1 && hasChanges;

  // La query depende de `compared` (no de la selección viva): añadir o quitar
  // fondos no relanza la comparación; cambiar el periodo o las fechas sí.
  const query = useQuery({
    queryKey: ["compare", compared, period, customFrom, customTo],
    queryFn: () =>
      compareFunds({
        isins: compared as string[],
        period,
        date_from: period === "custom" ? customFrom || undefined : undefined,
        date_to: period === "custom" ? customTo || undefined : undefined,
      }),
    enabled: compared !== null && compared.length >= 1,
    placeholderData: keepPreviousData,
  });

  function setSlot(index: number, fund: Fund | null) {
    setSlots((prev) => prev.map((s, i) => (i === index ? fund : s)));
  }

  const chartSeries: ChartSeries[] =
    query.data?.series.map((serie) => ({
      id: serie.isin,
      label: serie.name,
      points: serie.points,
      returnPct: serie.return_pct,
      annualized: serie.annualized,
    })) ?? [];

  return (
    <div>
      <div className="fund-grid">
        {slots.map((fund, index) => (
          <div key={index}>
            <span className="field-label">Fondo {index + 1}</span>
            <FundCombobox
              value={fund}
              onChange={(next) => setSlot(index, next)}
            />
          </div>
        ))}
      </div>

      {compared === null && selectedIsins.length === 0 && (
        <div className="banner">
          Añade al menos un fondo para ver la comparación.
        </div>
      )}
      {compared === null && selectedIsins.length >= 1 && (
        <div className="banner">
          Presiona &apos;Comparar fondos&apos; para ver la comparación.
        </div>
      )}
      {compared !== null && canCompare && (
        <div className="banner">
          Hay cambios sin aplicar — presiona &apos;Comparar fondos&apos; para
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
        onClick={() => setCompared([...selectedIsins])}
      >
        Comparar fondos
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
                  ? `Comparativa desde ${query.data.resolved_from}`
                  : "Comparativa — histórico completo"
              }
            />
          )}
        </>
      )}
    </div>
  );
}
