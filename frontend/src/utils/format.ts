/** Formatea una fracción (0.0101) como porcentaje en español ("1,01 %"). */
export function formatPct(fraction: number): string {
  return `${(fraction * 100).toFixed(2).replace(".", ",")} %`;
}

/** Formatea un valor ya expresado en porcentaje ("8,34 %"). */
export function formatPctValue(value: number): string {
  return `${value.toFixed(2).replace(".", ",")} %`;
}
