import type { Fund } from "../types";

/** Minúsculas y sin tildes, para comparar "gestion" con "Gestión". */
function normalize(text: string): string {
  return text
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
}

/** Palabras de una búsqueda, normalizadas. */
export function searchTerms(query: string): string[] {
  return normalize(query).split(/\s+/).filter(Boolean);
}

/** Todas las palabras de la búsqueda deben aparecer en el nombre o el ISIN. */
export function matchesFund(fund: Fund, terms: string[]): boolean {
  const haystack = normalize(`${fund.isin} ${fund.name}`);
  return terms.every((term) => haystack.includes(term));
}
