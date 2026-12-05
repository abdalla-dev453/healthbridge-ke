import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { useCart } from "./store/cart";

function confirmationResponse(order: Record<string, unknown> | null, payment = "succeeded") {
  return { data: order ? { order, payment_status: payment } : null, meta: {}, error: order ? null : { message: "We could not find an order for this checkout session." } };
}

const baseOrder = {
  number: "HB-TEST-ORDER", status: "paid", confirmation: "successful", currency: "USD",
  subtotal_cents: 2000, discount_cents: 0, tax_cents: 0, shipping_cents: 500, total_cents: 2500,
  email: "buyer@example.com", items: [{ name: "Daily Fiber Blend", quantity: 2, unit_price_cents: 1000 }],
  tracking_number: null, carrier: null, tracking_url: null,
};

function mockVerify(order: Record<string, unknown> | null, payment = "succeeded") {
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    const data = url.includes("/checkout/verify")
      ? confirmationResponse(order, payment)
      : url.includes("/store-config")
        ? { shipping_configured: true, tax_calculated: false, tax_note: "" }
        : [];
    return new Response(JSON.stringify(data), { status: 200, headers: { "Content-Type": "application/json" } });
  }));
}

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
    const data = url.includes("/store-config")
      ? { shipping_configured: true, tax_calculated: false, tax_note: "Taxes are not calculated automatically. Applicable taxes are confirmed by the store team before any charge." }
      : url.includes("/content/policies/")
      ? { slug: "privacy", title: "Privacy policy", body: "Draft for review. [MERCHANT LEGAL NAME]", published: false, reviewed_by: "", updated_at: "2026-12-05T00:00:00Z" }
      : url.includes("/conditions")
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

  it("renders an explicit unpublished policy draft from the API", async () => {
    renderAt("/privacy");
    expect(await screen.findByRole("heading", { name: "Privacy policy" })).toBeInTheDocument();
    expect(screen.getByText(/not a final policy/i)).toBeInTheDocument();
    expect(screen.getByText(/\[MERCHANT LEGAL NAME\]/)).toBeInTheDocument();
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

  it("checkout shows explicit shipping notice and no automatic tax claim", async () => {
    useCart.setState({ items: [{ product: { id: "daily-fiber-blend", name: "Daily Fiber Blend", price: 24, currency: "USD", category: "Digestive wellness", image: "", description: "Fiber" }, quantity: 1 }] });
    renderAt("/checkout");
    expect(await screen.findByText(/A shipping fee is applied to your order/i)).toBeInTheDocument();
    expect(screen.getByText(/Taxes are not calculated automatically/i)).toBeInTheDocument();
    expect(screen.queryByText(/calculated at payment/i)).not.toBeInTheDocument();
  });

  it("checkout blocks the submit button while shipping is unconfigured", async () => {
    const originalFetch = globalThis.fetch;
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      const data = url.includes("/store-config")
        ? { shipping_configured: false, tax_calculated: false, tax_note: "" }
        : url.includes("/products")
          ? { id: "daily-fiber-blend", sku: "HB-FIBER-01", name: "Daily Fiber Blend", price: 24, currency: "USD", category: "Digestive wellness", image: "", description: "Fiber", stock: 10, ingredients: "", suggested_use: "", warnings: "", allergens: "", countries: ["US"], conditions: [] }
          : [];
      return new Response(JSON.stringify({ data, meta: {}, error: null }), { status: 200, headers: { "Content-Type": "application/json" } });
    }));
    useCart.setState({ items: [{ product: { id: "daily-fiber-blend", name: "Daily Fiber Blend", price: 24, currency: "USD", category: "Digestive wellness", image: "", description: "Fiber" }, quantity: 1 }] });
    renderAt("/checkout");
    expect(await screen.findByRole("alert")).toHaveTextContent(/Shipping is not yet calculated/i);
    expect(screen.getByRole("button", { name: /Continue to secure payment/i })).toBeDisabled();
    expect(globalThis.fetch).not.toHaveBeenCalledWith(expect.stringContaining("/checkout/session"), expect.anything());
    vi.stubGlobal("fetch", originalFetch);
  });

  it("cart shows shipping as not yet calculated when unconfigured", async () => {
    const originalFetch = globalThis.fetch;
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      const data = url.includes("/store-config")
        ? { shipping_configured: false, tax_calculated: false, tax_note: "" }
        : url.includes("/products")
          ? { id: "daily-fiber-blend", sku: "HB-FIBER-01", name: "Daily Fiber Blend", price: 24, currency: "USD", category: "Digestive wellness", image: "", description: "Fiber", stock: 10, ingredients: "", suggested_use: "", warnings: "", allergens: "", countries: ["US"], conditions: [] }
          : [];
      return new Response(JSON.stringify({ data, meta: {}, error: null }), { status: 200, headers: { "Content-Type": "application/json" } });
    }));
    useCart.setState({ items: [{ product: { id: "daily-fiber-blend", name: "Daily Fiber Blend", price: 24, currency: "USD", category: "Digestive wellness", image: "", description: "Fiber" }, quantity: 1 }] });
    renderAt("/cart");
    expect(await screen.findByText("Not yet calculated")).toBeInTheDocument();
    expect(await screen.findByText(/Shipping is not yet calculated for this store/i)).toBeInTheDocument();
    vi.stubGlobal("fetch", originalFetch);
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

describe("Post-checkout order confirmation", () => {
  it("shows a successful payment with safe order details", async () => {
    mockVerify({ ...baseOrder, confirmation: "successful" });
    renderAt("/order-confirmation?session_id=cs_test_123");
    expect(await screen.findByRole("heading", { name: "Payment successful" })).toBeInTheDocument();
    expect(screen.getByText(/HB-TEST-ORDER/)).toBeInTheDocument();
    expect(screen.getByText(/Daily Fiber Blend × 2/)).toBeInTheDocument();
    expect(screen.getByText("$25.00")).toBeInTheDocument();
    expect(screen.getByText(/buyer@example.com/)).toBeInTheDocument();
  });

  it("shows a processing state without claiming success", async () => {
    mockVerify({ ...baseOrder, confirmation: "processing", status: "pending_payment" }, "unpaid");
    renderAt("/order-confirmation?session_id=cs_test_123");
    expect(await screen.findByRole("heading", { name: "Payment processing" })).toBeInTheDocument();
    expect(screen.queryByText(/Payment successful/)).not.toBeInTheDocument();
  });

  it("shows a pending state while the webhook has not confirmed yet", async () => {
    mockVerify({ ...baseOrder, confirmation: "pending", status: "pending_payment" });
    renderAt("/order-confirmation?session_id=cs_test_123");
    expect(await screen.findByRole("heading", { name: "Payment pending" })).toBeInTheDocument();
  });

  it("shows a failed payment state", async () => {
    mockVerify({ ...baseOrder, confirmation: "failed", status: "payment_failed" }, "failed");
    renderAt("/order-confirmation?session_id=cs_test_123");
    expect(await screen.findByRole("heading", { name: "Payment failed" })).toBeInTheDocument();
    expect(screen.getByText(/did not complete/i)).toBeInTheDocument();
  });

  it("shows an invalid state when the session id is missing", () => {
    mockVerify(null);
    renderAt("/order-confirmation");
    expect(screen.getByRole("heading", { name: "Missing checkout session" })).toBeInTheDocument();
  });

  it("shows order not found when verification returns no order", async () => {
    mockVerify(null);
    renderAt("/order-confirmation?session_id=cs_unknown");
    expect(await screen.findByRole("heading", { name: "Order not found" })).toBeInTheDocument();
  });

  it("duplicate confirmation requests render the same safe details", async () => {
    mockVerify({ ...baseOrder, confirmation: "successful" });
    const first = renderAt("/order-confirmation?session_id=cs_test_123");
    expect(await screen.findByRole("heading", { name: "Payment successful" })).toBeInTheDocument();
    first.unmount();
    renderAt("/order-confirmation?session_id=cs_test_123");
    expect(await screen.findByRole("heading", { name: "Payment successful" })).toBeInTheDocument();
    expect(screen.getByText("$25.00")).toBeInTheDocument();
  });
});
