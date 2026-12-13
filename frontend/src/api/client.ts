import { queryOptions } from "@tanstack/react-query";
import axios from "axios";

import type {
  ComparisonResponse,
  Fund,
  Period,
  PortfolioComparisonResponse,
  PortfolioImportResponse,
  RebalanceFrequency,
} from "../types";

/** Cliente HTTP del backend. Vite hace proxy de `/api` al puerto 8000. */
export const api = axios.create({ baseURL: "/api" });

export async function fetchFunds(): Promise<Fund[]> {
  const { data } = await api.get<Fund[]>("/funds");
  return data;
}

/**
 * Catálogo completo, compartido por todos los buscadores de fondos. Sin
 * `staleTime` se volvería a descargar al montar cada selector.
 */
export const fundsQuery = queryOptions({
  queryKey: ["funds"],
  queryFn: fetchFunds,
  staleTime: 60 * 60 * 1000,
});

/** Fondos destacados (vista por defecto de "Fondos disponibles"). */
export async function fetchFeaturedFunds(): Promise<Fund[]> {
  const { data } = await api.get<Fund[]>("/funds/featured");
  return data;
}

export interface CompareFundsParams {
  isins: string[];
  period: Period;
  date_from?: string;
  date_to?: string;
}

export async function compareFunds(
  params: CompareFundsParams,
): Promise<ComparisonResponse> {
  const { data } = await api.post<ComparisonResponse>("/compare", params);
  return data;
}

export interface PortfolioInput {
  name: string;
  holdings: { isin: string; weight: number }[];
}

export interface ComparePortfoliosParams {
  portfolios: PortfolioInput[];
  period: Period;
  rebalance: RebalanceFrequency;
  date_from?: string;
  date_to?: string;
}

export async function comparePortfolios(
  params: ComparePortfoliosParams,
): Promise<PortfolioComparisonResponse> {
  const { data } = await api.post<PortfolioComparisonResponse>(
    "/portfolios/compare",
    params,
  );
  return data;
}

/** URL de la plantilla .xlsx para importar carteras. */
export const PORTFOLIO_TEMPLATE_URL = "/api/portfolios/template";

/**
 * Importa carteras de un .xlsx / .csv (File) o de celdas pegadas (texto con
 * tabuladores). El cuerpo va tal cual; el backend detecta el formato.
 */
export async function importPortfolios(
  content: File | string,
): Promise<PortfolioImportResponse> {
  const contentType =
    typeof content === "string"
      ? "text/plain; charset=utf-8"
      : "application/octet-stream";
  const { data } = await api.post<PortfolioImportResponse>(
    "/portfolios/import",
    content,
    { headers: { "Content-Type": contentType } },
  );
  return data;
}

/** Mensaje de error del backend (`detail`) o uno genérico. */
export function apiErrorMessage(error: unknown, fallback: string): string {
  if (axios.isAxiosError(error)) {
    const detail = (error.response?.data as { detail?: unknown } | undefined)
      ?.detail;
    if (typeof detail === "string") return detail;
  }
  return fallback;
}
