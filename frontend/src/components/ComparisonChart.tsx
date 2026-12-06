import { useMemo, useState } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { ChartSeries } from "../types";
import { formatPct, formatPctValue } from "../utils/format";
import { formatTimeTick, timeTicks } from "../utils/timeAxis";

const COLORS = [
  "#4f8ff7", "#22c55e", "#f59e0b", "#ef4444", "#a855f7",
  "#06b6d4", "#ec4899", "#84cc16", "#fb923c", "#94a3b8",
];

interface Row {
  t: number;
  [key: string]: number;
}

/** Funde las series en filas {t, s0, s1, ...} para un eje X temporal común. */
function mergeRows(series: ChartSeries[]): Row[] {
  const byTime = new Map<number, Row>();
  series.forEach((serie, index) => {
    serie.points.forEach((point) => {
      const t = Date.parse(point.date);
      let row = byTime.get(t);
      if (!row) {
        row = { t };
        byTime.set(t, row);
      }
      row[`s${index}`] = point.value;
    });
  });
  return Array.from(byTime.values()).sort((a, b) => a.t - b.t);
}

const seriesKey = (serie: ChartSeries) => serie.id ?? serie.label;

interface Props {
  series: ChartSeries[];
  title: string;
}

export function ComparisonChart({ series, title }: Props) {
  const rows = useMemo(() => mergeRows(series), [series]);
  const ticks = useMemo(
    () => (rows.length ? timeTicks(rows[0].t, rows[rows.length - 1].t) : []),
    [rows],
  );
  // Series ocultas (clic en la leyenda). Se guardan por id para que sobrevivan
  // a cambios de periodo o de fechas.
  const [hidden, setHidden] = useState<Set<string>>(() => new Set());

  function toggle(key: string) {
    setHidden((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  }

  if (series.length === 0) {
    return <div className="banner">No hay datos para el periodo seleccionado.</div>;
  }

  return (
    <div className="chart-card">
      <h3 className="chart-title">{title}</h3>

      <div className="chart-legend">
        {series.map((serie, index) => {
          const key = seriesKey(serie);
          const isHidden = hidden.has(key);
          return (
            <button
              type="button"
              key={key}
              className={`legend-item${isHidden ? " legend-item--hidden" : ""}`}
              onClick={() => toggle(key)}
              aria-pressed={!isHidden}
              title={isHidden ? "Mostrar en el gráfico" : "Ocultar del gráfico"}
            >
              <span
                className="legend-swatch"
                style={{ background: COLORS[index % COLORS.length] }}
              />
              {serie.label} (CAGR / Rentabilidad periodo: {formatPct(serie.returnPct)})
            </button>
          );
        })}
      </div>
      {series.length > 1 && (
        <p className="chart-hint">Pulsa en la leyenda para ocultar o mostrar una serie.</p>
      )}

      <ResponsiveContainer width="100%" height={440}>
        <LineChart data={rows} margin={{ top: 8, right: 28, bottom: 4, left: 4 }}>
          <CartesianGrid stroke="#2a3346" strokeDasharray="3 3" />
          <XAxis
            dataKey="t"
            type="number"
            scale="time"
            domain={["dataMin", "dataMax"]}
            ticks={ticks}
            tickFormatter={formatTimeTick}
            interval="preserveStartEnd"
            minTickGap={16}
            stroke="#8b93a7"
          />
          <YAxis
            stroke="#8b93a7"
            tickFormatter={(v: number) => `${v}%`}
            width={56}
          />
          <Tooltip
            contentStyle={{
              background: "#1b2333",
              border: "1px solid #2a3346",
              borderRadius: 8,
            }}
            labelFormatter={(t) =>
              new Date(t as number).toLocaleDateString("es-ES", { timeZone: "UTC" })
            }
            formatter={(value: number, name: string) => [
              formatPctValue(value),
              name,
            ]}
          />
          {series.map((serie, index) => (
            <Line
              key={seriesKey(serie)}
              type="monotone"
              dataKey={`s${index}`}
              name={serie.label}
              stroke={COLORS[index % COLORS.length]}
              strokeWidth={2}
              dot={false}
              connectNulls
              hide={hidden.has(seriesKey(serie))}
              isAnimationActive={false}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
