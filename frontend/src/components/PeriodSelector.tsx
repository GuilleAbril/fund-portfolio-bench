import type { Period } from "../types";

interface Props {
  period: Period;
  onPeriod: (period: Period) => void;
  customFrom: string;
  customTo: string;
  onCustom: (from: string, to: string) => void;
  resolvedFrom: string | null;
  resolvedTo: string | null;
}

const PERIODS: { value: Period; label: string }[] = [
  { value: "historico_completo", label: "Histórico completo" },
  { value: "inicio_comun", label: "Usar fecha de inicio común" },
  { value: "ytd", label: "YTD" },
  { value: "1a", label: "1A" },
  { value: "3a", label: "3A" },
  { value: "5a", label: "5A" },
];

/** Botones de periodo + rango de fechas personalizado. */
export function PeriodSelector({
  period,
  onPeriod,
  customFrom,
  customTo,
  onCustom,
  resolvedFrom,
  resolvedTo,
}: Props) {
  const fromValue = period === "custom" ? customFrom : resolvedFrom ?? "";
  const toValue = period === "custom" ? customTo : resolvedTo ?? "";

  return (
    <div className="period">
      <div className="period-label">Periodo de comparación:</div>
      <div className="period-buttons">
        {PERIODS.map((item) => (
          <button
            key={item.value}
            type="button"
            className={`period-btn ${period === item.value ? "active" : ""}`}
            onClick={() => onPeriod(item.value)}
          >
            {item.label}
          </button>
        ))}
      </div>

      <div className="period-dates">
        <label>
          Fecha desde
          <input
            type="date"
            value={fromValue}
            onChange={(event) =>
              onCustom(event.target.value, toValue || resolvedTo || "")
            }
          />
        </label>
        <label>
          Fecha hasta
          <input
            type="date"
            value={toValue}
            onChange={(event) =>
              onCustom(fromValue || resolvedFrom || "", event.target.value)
            }
          />
        </label>
      </div>
    </div>
  );
}
