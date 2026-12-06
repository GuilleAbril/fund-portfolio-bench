/**
 * Ticks y etiquetas del eje temporal.
 *
 * `scaleUtc().ticks()` de d3 elige el intervalo de calendario adecuado al rango
 * (días, semanas, meses, trimestres o años). Las fechas del backend llegan como
 * `YYYY-MM-DD`, que `Date.parse` interpreta en UTC: por eso todo va en UTC.
 */
import { scaleUtc } from "d3-scale";

const MONTH = new Intl.DateTimeFormat("es-ES", { month: "short", timeZone: "UTC" });
const DAY_MONTH = new Intl.DateTimeFormat("es-ES", {
  day: "numeric",
  month: "short",
  timeZone: "UTC",
});

const clean = (s: string) => s.replace(".", "");

/** Ticks "redondos" de calendario entre `min` y `max` (ms epoch). */
export function timeTicks(min: number, max: number, count = 10): number[] {
  if (!Number.isFinite(min) || !Number.isFinite(max) || min >= max) return [];
  return scaleUtc()
    .domain([min, max])
    .ticks(count)
    .map((d) => d.getTime());
}

/**
 * Etiqueta multiescala (como `d3.scaleTime().tickFormat()`, en español):
 * 1 de enero -> año; día 1 de otro mes -> mes ("mar"); resto -> día ("15 mar").
 */
export function formatTimeTick(t: number): string {
  const d = new Date(t);
  if (d.getUTCDate() === 1) {
    return d.getUTCMonth() === 0 ? String(d.getUTCFullYear()) : clean(MONTH.format(d));
  }
  return clean(DAY_MONTH.format(d));
}
