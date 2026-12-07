import { useQuery } from "@tanstack/react-query";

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
  review_count: number;
  average_rating: number | null;
};

export type CatalogCondition = {
  id: string;
  name: string;
  description: string;
};
export type CatalogCategory = { id: string; name: string; description: string };
export type CatalogArticle = {
  slug: string;
  title: string;
  summary: string;
  author?: string;
  reviewed_by?: string;
  reading_minutes: number;
  body?: string;
};
export type CatalogPolicy = {
  slug: string;
  title: string;
  body: string;
  published: boolean;
  reviewed_by: string;
  updated_at: string;
};
export type StoreConfig = {
  shipping_configured: boolean;
  tax_calculated: boolean;
  tax_note: string;
};
export type PageMeta = {
  page: number;
  per_page: number;
  total: number;
  pages: number;
};

export function useStoreConfig() {
  return useQuery({
    queryKey: ["store-config"],
    queryFn: async ({ signal }) =>
      (await apiGet<StoreConfig>("/store-config", signal)).data,
    staleTime: 60_000,
  });
}

export const CUSTOMER_TOKEN_KEY = "healthbridge-customer-access";

const API_URL = import.meta.env.VITE_API_URL || "http://localhost:5000/api/v1";

export function customerToken(): string {
  try {
    return localStorage.getItem(CUSTOMER_TOKEN_KEY) || "";
  } catch {
    return "";
  }
}

export async function apiGet<T>(
  path: string,
  signal?: AbortSignal,
): Promise<{ data: T; meta: Record<string, unknown> }> {
  const response = await fetch(`${API_URL}${path}`, { signal });
  const payload = await response.json();
  if (!response.ok)
    throw new Error(
      payload.error?.message || "Could not load store information.",
    );
  return payload;
}

export function apiUrl(path: string): string {
  return `${API_URL}${path}`;
}

export async function apiSend<T>(
  path: string,
  method: "POST" | "DELETE" | "PATCH",
  body?: unknown,
): Promise<T> {
  const token = customerToken();
  const response = await fetch(`${API_URL}${path}`, {
    method,
    headers: {
      ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  const payload = await response.json();
  if (!response.ok)
    throw new Error(
      payload.error?.message ||
        (response.status === 401
          ? "Sign in to use this feature."
          : "The request could not be completed."),
    );
  return (payload as { data: T }).data;
}

export function useWishlist() {
  const token = customerToken();
  return useQuery({
    queryKey: ["wishlist", token],
    queryFn: async ({ signal }) =>
      token
        ? (await apiGet<CatalogProduct[]>("/wishlist", signal)).data
        : [],
    enabled: !!token,
  });
}
