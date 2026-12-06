/** True si ambos arrays contienen el mismo conjunto de strings (sin orden). */
export function sameStringSet(a: string[], b: string[] | null): boolean {
  if (b === null) return false;
  if (a.length !== b.length) return false;
  const sa = [...a].sort();
  const sb = [...b].sort();
  return sa.every((value, index) => value === sb[index]);
}
