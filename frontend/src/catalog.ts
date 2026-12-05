export type CatalogProduct = {
  id: string;
  sku: string;
  name: string;
  price: number;
  currency: string;
  category: string;
  image: string;
  description: string;
  stock: number;
  ingredients: string;
  suggested_use: string;
  warnings: string;
  allergens: string;
  countries: string[];
  conditions: string[];
};

export type CatalogCondition = { id: string; name: string; description: string };
export type CatalogCategory = { id: string; name: string; description: string };
export type CatalogArticle = { slug: string; title: string; summary: string; author?: string; reviewed_by?: string; reading_minutes: number; body?: string };
export type PageMeta = { page: number; per_page: number; total: number; pages: number };

const API_URL = import.meta.env.VITE_API_URL || "http://localhost:5000/api/v1";

export async function apiGet<T>(path: string, signal?: AbortSignal): Promise<{ data: T; meta: Record<string, unknown> }> {
  const response = await fetch(`${API_URL}${path}`, { signal });
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error?.message || "Could not load store information.");
  return payload;
}

export function apiUrl(path: string): string { return `${API_URL}${path}`; }
