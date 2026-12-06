import axios from "axios";

import type {
  ComparisonResponse,
  Fund,
  Period,
  PortfolioComparisonResponse,
  RebalanceFrequency,
} from "../types";

/** Cliente HTTP del backend. Vite hace proxy de `/api` al puerto 8000. */
export const api = axios.create({ baseURL: "/api" });

export async function fetchFunds(): Promise<Fund[]> {
  const { data } = await api.get<Fund[]>("/funds");
  return data;
}

/** Fondos destacados (vista por defecto de "Fondos disponibles"). */
export async function fetchFeaturedFunds(): Promise<Fund[]> {
  const { data } = await api.get<Fund[]>("/funds/featured");
  return data;
}

export async function searchFunds(query: string): Promise<Fund[]> {
  const { data } = await api.get<Fund[]>("/funds/search", {
    params: { q: query, limit: 20 },
  });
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
