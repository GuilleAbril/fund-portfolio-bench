import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";

import { fetchFeaturedFunds, fetchFunds } from "../api/client";
import type { Fund } from "../types";

type SortKey = keyof Fund;
type SortDir = "asc" | "desc";

const COLUMNS: { key: SortKey; label: string }[] = [
  { key: "isin", label: "ISIN" },
  { key: "name", label: "Nombre" },
  { key: "start_date", label: "Fecha de inicio" },
  { key: "end_date", label: "Último dato" },
];

/** Máximo de filas pintadas en una búsqueda (se ordena antes de recortar). */
const MAX_ROWS = 200;

/** Minúsculas y sin tildes, para comparar "gestion" con "Gestión". */
function normalize(text: string): string {
  return text
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase();
}

/** Todas las palabras de la búsqueda deben aparecer en el nombre o el ISIN. */
function matches(fund: Fund, terms: string[]): boolean {
  const haystack = normalize(`${fund.isin} ${fund.name}`);
  return terms.every((term) => haystack.includes(term));
}

function compareFunds(a: Fund, b: Fund, key: SortKey, dir: SortDir): number {
  const va = a[key];
  const vb = b[key];
  // Sin fecha: siempre al final, sea cual sea el sentido.
  if (va == null && vb == null) return 0;
  if (va == null) return 1;
  if (vb == null) return -1;
  const cmp = va.localeCompare(vb, "es", { sensitivity: "base" });
  return dir === "asc" ? cmp : -cmp;
}

export function AvailableFundsTab() {
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<{ key: SortKey; dir: SortDir } | null>(null);

  const featured = useQuery({
    queryKey: ["funds", "featured"],
    queryFn: fetchFeaturedFunds,
  });
  const catalog = useQuery({ queryKey: ["funds"], queryFn: fetchFunds });

  const terms = useMemo(
    () => normalize(query).split(/\s+/).filter(Boolean),
    [query],
  );
  const searching = terms.length > 0;

  const matched = useMemo(() => {
    if (!searching) return featured.data ?? [];
    return (catalog.data ?? []).filter((fund) => matches(fund, terms));
  }, [searching, terms, featured.data, catalog.data]);

  const sorted = useMemo(() => {
    if (!sort) return matched;
    return [...matched].sort((a, b) => compareFunds(a, b, sort.key, sort.dir));
  }, [matched, sort]);

  const rows = sorted.slice(0, MAX_ROWS);

  /** Clic en cabecera: ascendente -> descendente -> sin ordenar. */
  function toggleSort(key: SortKey) {
    setSort((prev) => {
      if (prev?.key !== key) return { key, dir: "asc" };
      if (prev.dir === "asc") return { key, dir: "desc" };
      return null;
    });
  }

  const active = searching ? catalog : featured;
  const total = catalog.data?.length;

  let summary: string;
  if (!searching) {
    summary = `Fondos destacados (${rows.length})${
      total != null ? ` de ${total} disponibles` : ""
    }. Usa el buscador para ver el resto.`;
  } else if (sorted.length > MAX_ROWS) {
    summary = `${sorted.length} coincidencias; se muestran las primeras ${MAX_ROWS}. Afina la búsqueda.`;
  } else {
    summary = `${sorted.length} coincidencia${sorted.length === 1 ? "" : "s"}.`;
  }

  return (
    <div>
      <div className="funds-search">
        <input
          type="search"
          className="funds-search-input"
          placeholder="Buscar por nombre o ISIN…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          aria-label="Buscar fondos por nombre o ISIN"
          autoFocus
        />
        {!active.isLoading && !active.isError && (
          <span className="funds-search-summary">{summary}</span>
        )}
      </div>

      {active.isLoading ? (
        <div className="banner">Cargando catálogo…</div>
      ) : active.isError ? (
        <div className="banner error">
          No se pudo cargar el catálogo. ¿Está arrancado el backend?
        </div>
      ) : (
        <table className="funds-table">
          <thead>
            <tr>
              {COLUMNS.map(({ key, label }) => {
                const dir = sort?.key === key ? sort.dir : null;
                return (
                  <th
                    key={key}
                    aria-sort={
                      dir === "asc"
                        ? "ascending"
                        : dir === "desc"
                          ? "descending"
                          : "none"
                    }
                  >
                    <button
                      type="button"
                      className={`sort-btn${dir ? " sort-btn--active" : ""}`}
                      onClick={() => toggleSort(key)}
                    >
                      {label}
                      <span className="sort-arrow" aria-hidden="true">
                        {dir === "asc" ? "▲" : dir === "desc" ? "▼" : "↕"}
                      </span>
                    </button>
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 ? (
              <tr>
                <td colSpan={COLUMNS.length} className="funds-empty">
                  {searching
                    ? `Ningún fondo coincide con «${query.trim()}».`
                    : "No hay fondos destacados cargados todavía."}
                </td>
              </tr>
            ) : (
              rows.map((fund) => (
                <tr key={fund.isin}>
                  <td>
                    <code>{fund.isin}</code>
                  </td>
                  <td>{fund.name}</td>
                  <td>{fund.start_date ?? "—"}</td>
                  <td>{fund.end_date ?? "—"}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      )}
    </div>
  );
}
