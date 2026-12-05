import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { useCart } from "./store/cart";

function renderAt(path = "/") {
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  useCart.setState({ items: [] });
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    const data = url.includes("/conditions")
      ? [{ id: "diabetes-support", name: "Diabetes Support", description: "Everyday wellness routines." }]
      : url.includes("/products")
        ? url.includes("/products/")
          ? { id: "daily-fiber-blend", sku: "HB-FIBER-01", name: "Daily Fiber Blend", price: 24, currency: "USD", category: "Digestive wellness", image: "", description: "Fiber blend", stock: 10, ingredients: "See label", suggested_use: "Follow product packaging.", warnings: "See label", allergens: "See label", countries: ["US"], conditions: [] }
          : [{ id: "daily-fiber-blend", sku: "HB-FIBER-01", name: "Daily Fiber Blend", price: 24, currency: "USD", category: "Digestive wellness", image: "", description: "Fiber blend", stock: 10, ingredients: "See label", suggested_use: "Follow product packaging.", warnings: "See label", allergens: "See label", countries: ["US"], conditions: [] }]
        : [];
    return new Response(JSON.stringify({ data, meta: { page: 1, per_page: 12, total: Array.isArray(data) ? data.length : 1, pages: 1 }, error: null }), { status: 200, headers: { "Content-Type": "application/json" } });
  }));
});

describe("HealthBridge storefront", () => {
  it("shows the home page and medical disclaimer", () => {
    renderAt();
    expect(screen.getByText(/Everyday support for your/i)).toBeInTheDocument();
    expect(
      screen.getAllByText(/This website does not provide medical advice/i).length,
    ).toBeGreaterThan(0);
  });

  it("loads a condition from the API and keeps its disclaimer visible", async () => {
    renderAt("/conditions/diabetes-support");
    expect(await screen.findByRole("heading", { name: "Diabetes Support" })).toBeInTheDocument();
    expect(screen.getByText(/This page does not replace medical advice/i)).toBeInTheDocument();
  });

  it("loads a seeded-style product using its backend slug", async () => {
    renderAt("/product/daily-fiber-blend");
    expect(await screen.findByRole("heading", { name: "Daily Fiber Blend" })).toBeInTheDocument();
  });

  it("refreshes saved cart prices from the current catalog before checkout", async () => {
    useCart.setState({ items: [{ product: { id: "daily-fiber-blend", name: "Old product name", price: 1, currency: "USD", category: "Old category", image: "", description: "Old description" }, quantity: 1 }] });
    renderAt("/cart");
    expect(await screen.findByText("Daily Fiber Blend")).toBeInTheDocument();
    expect((await screen.findAllByText("$24.00")).length).toBeGreaterThan(0);
    expect(screen.queryByText("$1.00")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Continue to checkout/i })).toBeInTheDocument();
  });

  it("routes admin users to the staff-only sign-in area", () => {
    localStorage.clear();
    renderAt("/admin");
    expect(screen.getByRole("heading", { name: "Welcome back" })).toBeInTheDocument();
    expect(screen.getByText(/Staff access only/i)).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Shop" })).not.toBeInTheDocument();
  });

  it("shows account sign-in and password recovery links", () => {
    localStorage.clear();
    renderAt("/account");
    expect(screen.getByRole("heading", { name: "Your HealthBridge account" })).toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Forgot your password?" })).toHaveAttribute("href", "/password-reset-request");
  });

  it("shows the newsletter confirmation state", () => {
    renderAt("/newsletter/confirm?token=bad-token");
    expect(screen.getByRole("heading", { name: "Email subscription" })).toBeInTheDocument();
  });

  it("shows the not found page for an unknown route", () => {
    renderAt("/route-that-does-not-exist");
    expect(screen.getByText(/404 · PAGE NOT FOUND/i)).toBeInTheDocument();
  });
});
