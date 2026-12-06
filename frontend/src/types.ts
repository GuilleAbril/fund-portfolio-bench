/** Tipos compartidos del frontend, alineados con los esquemas del backend. */

export interface Fund {
  isin: string;
  name: string;
  start_date: string | null;
  end_date: string | null;
}

export type Period =
  | "historico_completo"
  | "inicio_comun"
  | "ytd"
  | "1a"
  | "3a"
  | "5a"
  | "custom";

export type RebalanceFrequency =
  | "mensual"
  | "trimestral"
  | "anual"
  | "buy_and_hold"
  | "diario";

export interface SeriesPoint {
  date: string;
  value: number;
}

interface ComparedSeries {
  points: SeriesPoint[];
  return_pct: number;
  annualized: boolean;
  period_from: string;
  period_to: string;
}

export interface FundSeries extends ComparedSeries {
  isin: string;
  name: string;
}

export interface ComparisonResponse {
  period: Period;
  resolved_from: string | null;
  resolved_to: string | null;
  series: FundSeries[];
}

export interface PortfolioSeries extends ComparedSeries {
  name: string;
}

export interface PortfolioComparisonResponse {
  period: Period;
  resolved_from: string | null;
  resolved_to: string | null;
  rebalance: RebalanceFrequency;
  series: PortfolioSeries[];
}

/** Serie normalizada que consume el componente de gráfico. */
export interface ChartSeries {
  /** Identificador estable (ISIN o nombre de cartera) para recordar si está oculta. */
  id?: string;
  label: string;
  points: SeriesPoint[];
  returnPct: number;
  annualized: boolean;
}

/** Importación de carteras desde .xlsx / .csv o celdas pegadas. */
export interface ImportedHolding {
  /** null: fondo no encontrado, ambiguo, repetido o vacío. */
  fund: Fund | null;
  /** Peso en %; null: vacío o no válido. */
  weight: number | null;
  issue: string | null;
}

export interface ImportedPortfolio {
  name: string;
  /** Vacía => la cartera queda sin rellenar. */
  holdings: ImportedHolding[];
}

export interface ImportIssue {
  /** null => problema general del archivo. */
  portfolio: string | null;
  message: string;
}

export interface PortfolioImportResponse {
  /** Siempre 5 carteras, por posición. */
  portfolios: ImportedPortfolio[];
  issues: ImportIssue[];
}
