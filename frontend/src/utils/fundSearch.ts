import type { Fund } from "../types";

/** Minúsculas, sin tildes y con los signos como espacios: "S&P 500, FI" -> "s p 500 fi". */
function plain(text: string): string {
  return text
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .trim();
}

const plainNames = new WeakMap<Fund, string>();

function plainName(fund: Fund): string {
  let name = plainNames.get(fund);
  if (name === undefined) {
    name = plain(fund.name);
    plainNames.set(fund, name);
  }
  return name;
}

/** 0 = mejor; null = no contiene la búsqueda seguida, tal como se ha escrito. */
function phraseRank(fund: Fund, phrase: string): number | null {
  const name = plainName(fund);
  const isin = fund.isin.toLowerCase();
  if (name.startsWith(phrase) || isin.startsWith(phrase)) return 0;
  if (` ${name}`.includes(` ${phrase}`)) return 1;
  if (name.includes(phrase) || isin.includes(phrase)) return 2;
  return null;
}

/** Palabras sueltas, en cualquier orden: cada una empieza una palabra del nombre. */
function wordsRank(fund: Fund, words: string[]): number | null {
  const name = ` ${plainName(fund)}`;
  if (!words.every((word) => name.includes(` ${word}`))) return null;
  return name.startsWith(` ${words[0]}`) ? 0 : 1;
}

/**
 * Fondos que coinciden con una búsqueda, de mejor a peor. Si algún fondo contiene
 * la búsqueda seguida ("renta 4"), solo salen esos; si no, los que tienen todas las
 * palabras en otro orden o con otras en medio ("renta 4 6 meses").
 */
export function suggestFunds(funds: Fund[], query: string, limit = Infinity): Fund[] {
  const phrase = plain(query);
  if (!phrase) return [];
  const words = phrase.split(" ");

  const ranked = (rank: (fund: Fund) => number | null) =>
    funds
      .map((fund) => ({ fund, rank: rank(fund) }))
      .filter((r): r is { fund: Fund; rank: number } => r.rank !== null);

  let found = ranked((fund) => phraseRank(fund, phrase));
  if (found.length === 0) found = ranked((fund) => wordsRank(fund, words));
  return found
    .sort((a, b) => a.rank - b.rank || (plainName(a.fund) < plainName(b.fund) ? -1 : 1))
    .slice(0, limit)
    .map((r) => r.fund);
}
