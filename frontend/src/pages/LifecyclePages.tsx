import { type FormEvent, type ReactNode, useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import {
  ArrowRight,
  Check,
  HeartPulse,
  LoaderCircle,
  ShieldCheck,
} from "lucide-react";
import { useCart, type Product } from "../store/cart";
import { apiGet, customerToken } from "../catalog";
import type { CatalogProduct } from "../catalog";
import "./lifecycle.css";

const API = `${import.meta.env.VITE_API_URL || "http://localhost:5000/api/v1"}`;
const ACCESS_KEY = "healthbridge-customer-access";
const REFRESH_KEY = "healthbridge-customer-refresh";
type Envelope<T> = { data: T; error?: { message?: string } };
async function request<T>(
  path: string,
  options: RequestInit = {},
  token?: string,
): Promise<T> {
  const headers = new Headers(options.headers);
  if (options.body && !(options.body instanceof FormData))
    headers.set("Content-Type", "application/json");
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const response = await fetch(`${API}${path}`, { ...options, headers });
  const data = await response.json().catch(() => ({}));
  if (!response.ok)
    throw new Error(
      data.error?.message || "The request could not be completed.",
    );
  return (data as Envelope<T>).data;
}

export function NewsletterSignup() {
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    setError("");
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    try {
      const result = await request<{ message: string }>(
        "/marketing/newsletter",
        {
          method: "POST",
          body: JSON.stringify({
            email: form.get("email"),
            consent: form.get("consent") === "on",
          }),
        },
      );
      setMessage(result.message);
      formElement.reset();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not subscribe.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="lifecycle-newsletter">
      <form className="newsletter" onSubmit={submit}>
        <input
          name="email"
          type="email"
          autoComplete="email"
          placeholder="Your email address"
          required
          aria-label="Your email address"
        />
        <button disabled={busy} aria-label="Subscribe">
          {busy ? <LoaderCircle className="spin" /> : <ArrowRight />}
        </button>
        <label className="lifecycle-consent">
          <input name="consent" type="checkbox" required /> I agree to receive
          occasional HealthBridge email updates. I can unsubscribe at any time.
        </label>
      </form>
      {message && (
        <p className="lifecycle-success" role="status">
          <Check size={15} />
          {message}
        </p>
      )}
      {error && (
        <p className="lifecycle-error" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}

export function NewsletterConfirmPage() {
  const [params] = useSearchParams();
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function confirm() {
    const token = params.get("token");
    if (!token) {
      setError("This confirmation link is incomplete.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const result = await request<{ message: string }>(
        "/marketing/newsletter/confirm",
        { method: "POST", body: JSON.stringify({ token }) },
      );
      setMessage(result.message);
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Could not confirm this subscription.",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <LifecycleCard title="Email subscription">
      <p role={error ? "alert" : message ? "status" : undefined}>
        {error ||
          message ||
          "Confirm that you would like to receive HealthBridge email updates."}
      </p>
      {!message && (
        <button
          className="lifecycle-button"
          disabled={busy}
          onClick={() => void confirm()}
        >
          {busy ? "Confirming…" : "Confirm subscription"}
        </button>
      )}
      <Link className="lifecycle-button secondary" to="/">
        Return to HealthBridge
      </Link>
    </LifecycleCard>
  );
}

export function PasswordResetRequestPage() {
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setMessage("");
    const form = new FormData(event.currentTarget);
    try {
      const result = await request<{ message: string }>(
        "/auth/password-reset",
        { method: "POST", body: JSON.stringify({ email: form.get("email") }) },
      );
      setMessage(result.message);
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Could not submit the request.",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <LifecycleCard title="Reset your password">
      <p>
        Enter your account email. If there is an active account for it, we will
        send a time-limited reset link.
      </p>
      {message && <p role="status">{message}</p>}
      {error && (
        <p className="lifecycle-error" role="alert">
          {error}
        </p>
      )}
      <form className="lifecycle-form" onSubmit={submit}>
        <label>
          Email
          <input name="email" type="email" autoComplete="email" required />
        </label>
        <button className="lifecycle-button" disabled={busy}>
          {busy ? "Sending…" : "Send reset link"}
        </button>
      </form>
    </LifecycleCard>
  );
}

export function PasswordResetPage() {
  const [params] = useSearchParams();
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setMessage("");
    setError("");
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    try {
      const result = await request<{ message: string }>(
        "/auth/password-reset/confirm",
        {
          method: "POST",
          body: JSON.stringify({
            token: params.get("token"),
            password: form.get("password"),
          }),
        },
      );
      setMessage(result.message);
      formElement.reset();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not reset password.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <LifecycleCard title="Choose a new password">
      <p>
        Use at least 12 characters and at least three character types:
        lowercase, uppercase, numbers, or symbols.
      </p>
      {error && (
        <p className="lifecycle-error" role="alert">
          {error}
        </p>
      )}
      {message ? (
        <p className="lifecycle-success" role="status">
          {message} <Link to="/account">Sign in</Link>
        </p>
      ) : (
        <form className="lifecycle-form" onSubmit={submit}>
          <label>
            New password
            <input
              name="password"
              type="password"
              minLength={12}
              autoComplete="new-password"
              required
            />
          </label>
          <button className="lifecycle-button" disabled={busy}>
            {busy ? "Updating…" : "Update password"}
          </button>
        </form>
      )}
    </LifecycleCard>
  );
}

export function EmailPreferencesPage() {
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  const [state, setState] = useState<boolean | null>(null);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    if (!token) {
      setError("This preferences link is incomplete.");
      return;
    }
    request<{ newsletter: boolean }>(
      `/marketing/preferences?token=${encodeURIComponent(token)}`,
    )
      .then((r) => setState(r.newsletter))
      .catch((e) => setError(e.message));
  }, [token]);
  async function update(newsletter: boolean) {
    setError("");
    try {
      const result = await request<{ message: string }>(
        "/marketing/preferences",
        { method: "POST", body: JSON.stringify({ token, newsletter }) },
      );
      setState(newsletter);
      setMessage(result.message);
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Could not update preferences.",
      );
    }
  }
  return (
    <LifecycleCard title="Email preferences">
      <p>
        Choose whether you would like HealthBridge marketing and store updates
        by email.
      </p>
      {error && (
        <p className="lifecycle-error" role="alert">
          {error}
        </p>
      )}
      {state === null && !error ? (
        <p role="status">Loading preferences…</p>
      ) : (
        <>
          <p>
            You are currently{" "}
            <strong>{state ? "subscribed" : "unsubscribed"}</strong>.
          </p>
          {state && (
            <button
              className="lifecycle-button secondary"
              onClick={() => void update(false)}
            >
              Unsubscribe
            </button>
          )}
          {message && (
            <p className="lifecycle-success" role="status">
              {message}
            </p>
          )}
        </>
      )}
    </LifecycleCard>
  );
}

export function SavedItemsPanel() {
  const token = customerToken();
  const [rows, setRows] = useState<CatalogProduct[] | null>(token ? null : []);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!token) return;
    apiGet<CatalogProduct[]>("/wishlist")
      .then((payload) => setRows(payload.data))
      .catch((e) =>
        setError(
          e instanceof Error && e.message
            ? e.message
            : "Could not load saved items.",
        ),
      );
  }, [token]);
  if (!token) return null;
  return (
    <section className="lifecycle-panel">
      <h2>Saved items</h2>
      {error && (
        <p className="lifecycle-error" role="alert">
          {error}
        </p>
      )}
      {rows === null ? (
        <p role="status">Loading saved items…</p>
      ) : rows.length ? (
        <div className="lifecycle-orders">
          {rows.map((product) => (
            <article key={product.id}>
              <div className="lifecycle-order-head">
                <div>
                  <b>
                    <Link to={`/product/${product.id}`}>{product.name}</Link>
                  </b>
                  <small>{product.category}</small>
                </div>
                <strong>
                  {new Intl.NumberFormat(undefined, {
                    style: "currency",
                    currency: product.currency,
                  }).format(product.price)}
                </strong>
              </div>
              {product.stock > 0 && (
                <AddSavedToBag
                  product={{
                    id: product.id,
                    name: product.name,
                    price: product.price,
                    currency: product.currency,
                    category: product.category,
                    image: product.image,
                    description: product.description,
                    review_count: product.review_count,
                    average_rating: product.average_rating,
                  }}
                />
              )}
            </article>
          ))}
        </div>
      ) : (
        <p>
          Nothing saved yet. Use the heart icon on any product to keep it here.
        </p>
      )}
    </section>
  );
}

function AddSavedToBag({ product }: { product: Product }) {
  const [added, setAdded] = useState(false);
  return (
    <button
      className="lifecycle-button secondary"
      onClick={() => {
        const cart = useCart.getState();
        cart.add(product);
        setAdded(true);
        setTimeout(() => setAdded(false), 2000);
      }}
    >
      {added ? "Added to your bag ✓" : "Add to bag"}
    </button>
  );
}

type AccountOrder = {
  id: number;
  number: string;
  status: string;
  total: number;
  currency: string;
  created_at: string;
  items: {
    name: string;
    product_id: number | null;
    quantity: number;
    unit_price_cents: number;
  }[];
};
type AccountUser = { id: number; name: string; email: string };
type ReferralData = {
  code: string;
  link: string;
  count: number;
  referrals: { joined_at: string }[];
};
type CustomerAddress = {
  id: number;
  name: string;
  line1: string;
  line2: string | null;
  city: string;
  region: string | null;
  postal_code: string | null;
  country: string;
  is_default: boolean;
};
export function AccountPage() {
  const [params] = useSearchParams();
  const [token, setToken] = useState(
    () => localStorage.getItem(ACCESS_KEY) || "",
  );
  const [user, setUser] = useState<AccountUser | null>(null);
  const [orders, setOrders] = useState<AccountOrder[]>([]);
  const [referrals, setReferrals] = useState<ReferralData | null>(null);
  const [mode, setMode] = useState<"login" | "register">("login");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [marketing, setMarketing] = useState(false);
  useEffect(() => {
    if (!token) return;
    request<AccountUser & { marketing_opt_in: boolean }>(
      "/users/profile",
      {},
      token,
    )
      .then((profile) => {
        setUser(profile);
        setMarketing(profile.marketing_opt_in);
        return Promise.all([
          request<AccountOrder[]>("/orders", {}, token),
          request<ReferralData>("/referrals", {}, token),
        ]);
      })
      .then(([orderRows, referralData]) => {
        setOrders(orderRows);
        setReferrals(referralData);
      })
      .catch(() => {
        localStorage.removeItem(ACCESS_KEY);
        localStorage.removeItem(REFRESH_KEY);
        setToken("");
        setUser(null);
      });
  }, [token]);
  useEffect(() => {
    const orderNumber = params.get("reorder");
    if (!token || !orderNumber) return;
    const handledKey = `healthbridge-reorder:${token}:${orderNumber}`;
    if (sessionStorage.getItem(handledKey)) return;
    request<{
      items: (Product & { quantity: number })[];
      unavailable: string[];
    }>(
      `/orders/${encodeURIComponent(orderNumber)}/reorder`,
      { method: "POST" },
      token,
    )
      .then((result) => {
        const cart = useCart.getState();
        for (const item of result.items)
          for (let n = 0; n < item.quantity; n += 1) cart.add(item);
        sessionStorage.setItem(handledKey, "1");
        setMessage(
          result.unavailable.length
            ? `Reorder started. Unavailable items: ${result.unavailable.join(", ")}`
            : "Items from your previous order were added to your bag.",
        );
      })
      .catch((e) => setError(e.message));
  }, [token, params]);
  async function authenticate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setMessage("");
    const form = new FormData(event.currentTarget);
    try {
      if (mode === "register")
        await request("/auth/register", {
          method: "POST",
          body: JSON.stringify({
            name: form.get("name"),
            email: form.get("email"),
            password: form.get("password"),
            referral_code: params.get("ref"),
          }),
        });
      const result = await request<{
        access_token: string;
        refresh_token: string;
      }>("/auth/login", {
        method: "POST",
        body: JSON.stringify({
          email: form.get("email"),
          password: form.get("password"),
        }),
      });
      localStorage.setItem(ACCESS_KEY, result.access_token);
      localStorage.setItem(REFRESH_KEY, result.refresh_token);
      setToken(result.access_token);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not sign in.");
    } finally {
      setBusy(false);
    }
  }
  async function reorder(number: string) {
    setError("");
    try {
      const result = await request<{
        items: (Product & { quantity: number })[];
        unavailable: string[];
      }>(
        `/orders/${encodeURIComponent(number)}/reorder`,
        { method: "POST" },
        token,
      );
      const cart = useCart.getState();
      for (const item of result.items)
        for (let n = 0; n < item.quantity; n += 1) cart.add(item);
      setMessage(
        result.unavailable.length
          ? `Some items are unavailable: ${result.unavailable.join(", ")}`
          : "Items from your order were added to your bag.",
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not reorder.");
    }
  }
  function logout() {
    localStorage.removeItem(ACCESS_KEY);
    localStorage.removeItem(REFRESH_KEY);
    setToken("");
    setUser(null);
    setOrders([]);
    setReferrals(null);
  }
  if (!user)
    return (
      <LifecycleCard
        title={
          mode === "login" ? "Your HealthBridge account" : "Create your account"
        }
      >
        <p>
          Review your orders, choose email preferences, and reorder items you
          have purchased.
        </p>
        {error && (
          <p className="lifecycle-error" role="alert">
            {error}
          </p>
        )}
        <form className="lifecycle-form" onSubmit={authenticate}>
          {mode === "register" && (
            <label>
              Name
              <input name="name" autoComplete="name" required />
            </label>
          )}
          <label>
            Email
            <input name="email" type="email" autoComplete="email" required />
          </label>
          <label>
            Password
            <input
              name="password"
              type="password"
              minLength={mode === "register" ? 12 : 1}
              autoComplete={
                mode === "register" ? "new-password" : "current-password"
              }
              required
            />
          </label>
          {mode === "register" && (
            <small>
              Use 12 or more characters and at least three character types.
            </small>
          )}
          <button className="lifecycle-button" disabled={busy}>
            {busy
              ? "Please wait…"
              : mode === "login"
                ? "Sign in"
                : "Create account"}
            <ArrowRight size={17} />
          </button>
        </form>
        <button
          className="lifecycle-link-button"
          onClick={() => {
            setMode(mode === "login" ? "register" : "login");
            setError("");
          }}
        >
          {mode === "login"
            ? "New to HealthBridge? Create an account"
            : "Already have an account? Sign in"}
        </button>
        <Link to="/password-reset-request" className="lifecycle-inline-link">
          Forgot your password?
        </Link>
      </LifecycleCard>
    );
  return (
    <main className="lifecycle-page">
      <div className="lifecycle-account-header">
        <div>
          <span className="lifecycle-eyebrow">YOUR ACCOUNT</span>
          <h1>Hello, {user.name}</h1>
          <p>Order history and account links, all in one place.</p>
        </div>
        <button className="lifecycle-link-button" onClick={logout}>
          Sign out
        </button>
      </div>
      {error && (
        <p className="lifecycle-error" role="alert">
          {error}
        </p>
      )}
      {message && (
        <p className="lifecycle-success" role="status">
          {message}
        </p>
      )}
      <section className="lifecycle-panel">
        <h2>Order history</h2>
        {orders.length ? (
          <div className="lifecycle-orders">
            {orders.map((order) => (
              <article key={order.id}>
                <div className="lifecycle-order-head">
                  <div>
                    <b>
                      <Link
                        to={`/account/orders/${encodeURIComponent(order.number)}`}
                      >
                        {order.number}
                      </Link>
                    </b>
                    <small>
                      {new Intl.DateTimeFormat(undefined, {
                        dateStyle: "medium",
                      }).format(new Date(order.created_at))}{" "}
                      · {order.status.replaceAll("_", " ")}
                    </small>
                  </div>
                  <strong>
                    {new Intl.NumberFormat(undefined, {
                      style: "currency",
                      currency: order.currency,
                    }).format(order.total)}
                  </strong>
                </div>
                <ul>
                  {order.items.map((item, index) => (
                    <li key={`${order.id}-${index}`}>
                      {item.name} × {item.quantity}
                    </li>
                  ))}
                </ul>
                {[
                  "paid",
                  "processing",
                  "shipped",
                  "delivered",
                  "partially_refunded",
                ].includes(order.status) && (
                  <button
                    className="lifecycle-button secondary"
                    onClick={() => void reorder(order.number)}
                  >
                    Reorder these items
                  </button>
                )}
              </article>
            ))}
          </div>
        ) : (
          <p>You do not have any account orders yet.</p>
        )}
      </section>
      <AddressBook token={token} />
      <SavedItemsPanel />
      <section className="lifecycle-panel">
        <h2>Refer a friend</h2>
        <p>
          Share your personal link with someone who may want to learn about
          HealthBridge.
        </p>
        {referrals && (
          <>
            <div className="lifecycle-referral-link">
              <code>{referrals.link}</code>
              <button
                className="lifecycle-button secondary"
                onClick={() => navigator.clipboard.writeText(referrals.link)}
              >
                Copy link
              </button>
            </div>
            <p>{referrals.count} people joined using your link.</p>
          </>
        )}
      </section>
      <section className="lifecycle-panel">
        <h2>Email preferences</h2>
        <p>
          Choose whether you want HealthBridge marketing and store updates by
          email.
        </p>
        <button
          className="lifecycle-button secondary"
          onClick={async () => {
            try {
              const next = !marketing;
              if (next) {
                const result = await request<{ message: string }>(
                  "/marketing/newsletter",
                  {
                    method: "POST",
                    body: JSON.stringify({ email: user.email, consent: true }),
                  },
                );
                setMessage(result.message);
              } else {
                await request(
                  "/users/profile",
                  {
                    method: "PATCH",
                    body: JSON.stringify({ marketing_opt_in: false }),
                  },
                  token,
                );
                setMarketing(false);
                setMessage("Your email preference was updated.");
              }
            } catch (e) {
              setError(
                e instanceof Error ? e.message : "Could not update preference.",
              );
            }
          }}
        >
          {marketing
            ? "Unsubscribe from marketing email"
            : "Subscribe to marketing email"}
        </button>
      </section>
      <p className="lifecycle-disclaimer">
        <ShieldCheck size={17} /> HealthBridge emails do not provide medical
        advice.
      </p>
    </main>
  );
}

type CustomerOrder = {
  id: number;
  number: string;
  status: string;
  payment_status: string;
  fulfillment_status: string;
  currency: string;
  created_at: string;
  subtotal_cents: number;
  discount_cents: number;
  tax_cents: number;
  shipping_cents: number;
  total_cents: number;
  shipping_address: CustomerAddress | null;
  tracking_number: string | null;
  carrier: string | null;
  tracking_url: string | null;
  support_email: string | null;
  items: {
    product_id: number | null;
    name: string;
    quantity: number;
    unit_price_cents: number;
  }[];
};
function orderMoney(value: number, currency: string) {
  return new Intl.NumberFormat(undefined, {
    style: "currency",
    currency,
  }).format(value / 100);
}

function OrderDetails({
  order,
  token,
}: {
  order: CustomerOrder;
  token: string;
}) {
  const canReview = ["paid", "processing", "shipped", "delivered"].includes(
    order.status,
  );
  return (
    <main className="lifecycle-page">
      <div className="lifecycle-account-header">
        <div>
          <span className="lifecycle-eyebrow">ORDER DETAILS</span>
          <h1>{order.number}</h1>
          <p>
            {new Intl.DateTimeFormat(undefined, {
              dateStyle: "medium",
              timeStyle: "short",
            }).format(new Date(order.created_at))}
          </p>
        </div>
        <span className="lifecycle-status">
          {order.status.replaceAll("_", " ")}
        </span>
      </div>
      <div className="lifecycle-order-columns">
        <section className="lifecycle-panel">
          <h2>Items</h2>
          {order.items.map((item, index) => (
            <article
              className="lifecycle-order-head"
              key={`${item.product_id}-${index}`}
            >
              <div>
                <b>{item.name}</b>
                <small>
                  Quantity {item.quantity} ·{" "}
                  {orderMoney(item.unit_price_cents, order.currency)} each
                </small>
              </div>
              <strong>
                {orderMoney(
                  item.unit_price_cents * item.quantity,
                  order.currency,
                )}
              </strong>
            </article>
          ))}
          <dl className="lifecycle-totals">
            <div>
              <dt>Subtotal</dt>
              <dd>{orderMoney(order.subtotal_cents, order.currency)}</dd>
            </div>
            <div>
              <dt>Discount</dt>
              <dd>−{orderMoney(order.discount_cents, order.currency)}</dd>
            </div>
            <div>
              <dt>Shipping</dt>
              <dd>{orderMoney(order.shipping_cents, order.currency)}</dd>
            </div>
            <div>
              <dt>Tax</dt>
              <dd>{orderMoney(order.tax_cents, order.currency)}</dd>
            </div>
            <div>
              <dt>Total</dt>
              <dd>
                <strong>{orderMoney(order.total_cents, order.currency)}</strong>
              </dd>
            </div>
          </dl>
        </section>
        <section className="lifecycle-panel">
          <h2>Payment & delivery</h2>
          <p>
            Payment:{" "}
            <strong>{order.payment_status.replaceAll("_", " ")}</strong>
          </p>
          <p>
            Fulfillment:{" "}
            <strong>{order.fulfillment_status.replaceAll("_", " ")}</strong>
          </p>
          <h3>Shipping address</h3>
          {order.shipping_address ? (
            <address>
              {order.shipping_address.name}
              <br />
              {order.shipping_address.line1}
              {order.shipping_address.line2 ? (
                <>
                  <br />
                  {order.shipping_address.line2}
                </>
              ) : null}
              <br />
              {order.shipping_address.city}
              {order.shipping_address.region
                ? `, ${order.shipping_address.region}`
                : ""}{" "}
              {order.shipping_address.postal_code}
              <br />
              {order.shipping_address.country}
            </address>
          ) : (
            <p>Shipping address is not available yet.</p>
          )}
          {(order.carrier || order.tracking_number || order.tracking_url) && (
            <div>
              <h3>Tracking</h3>
              {order.carrier && <p>Carrier: {order.carrier}</p>}
              {order.tracking_number && (
                <p>
                  Tracking number: <strong>{order.tracking_number}</strong>
                </p>
              )}
              {order.tracking_url && (
                <a href={order.tracking_url} rel="noreferrer" target="_blank">
                  Open carrier tracking
                </a>
              )}
            </div>
          )}
          <p>
            {order.support_email ? (
              <a
                href={`mailto:${order.support_email}?subject=${encodeURIComponent(`Order ${order.number}`)}`}
              >
                Contact support about this order
              </a>
            ) : (
              <Link to="/contact">Contact support about this order</Link>
            )}
          </p>
        </section>
      </div>
      {canReview && token && (
        <section className="lifecycle-panel">
          <h2>Share product feedback</h2>
          <p>
            Reviews are checked before they can appear publicly. Please describe
            your experience without medical treatment or cure claims.
          </p>
          {order.items
            .filter((item) => item.product_id !== null)
            .map((item, index) => (
              <ReviewForm
                key={`${item.product_id}-${index}`}
                item={item}
                order={order}
                token={token}
              />
            ))}
        </section>
      )}
      <Link className="lifecycle-inline-link" to="/account/orders">
        Back to order history
      </Link>
      <p className="lifecycle-disclaimer">
        <ShieldCheck size={17} /> This website does not provide medical advice.
        Consult a qualified healthcare professional before using any product.
      </p>
    </main>
  );
}

function ReviewForm({
  item,
  order,
  token,
}: {
  item: CustomerOrder["items"][number];
  order: CustomerOrder;
  token: string;
}) {
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    form.set("product_id", String(item.product_id));
    form.set("order_id", String(order.id));
    setError("");
    setMessage("");
    try {
      const result = await request<{
        status: string;
        medical_claim_flag: boolean;
      }>("/reviews", { method: "POST", body: form }, token);
      setMessage(
        result.medical_claim_flag
          ? "Your review was received and flagged for medical-claim review."
          : "Your review was submitted for moderation.",
      );
      event.currentTarget.reset();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not submit review.");
    }
  }
  return (
    <form className="lifecycle-form" onSubmit={submit}>
      <h3>{item.name}</h3>
      <label>
        Rating
        <select name="rating" defaultValue="5">
          <option value="5">5 stars</option>
          <option value="4">4 stars</option>
          <option value="3">3 stars</option>
          <option value="2">2 stars</option>
          <option value="1">1 star</option>
        </select>
      </label>
      <label>
        Title
        <input name="title" maxLength={180} />
      </label>
      <label>
        Your review
        <textarea name="body" required maxLength={5000} rows={4} />
      </label>
      <label>
        Optional product photo
        <input
          name="photo"
          type="file"
          accept="image/jpeg,image/png,image/webp"
        />
      </label>
      <button className="lifecycle-button">Submit review</button>
      {error && (
        <p role="alert" className="lifecycle-error">
          {error}
        </p>
      )}
      {message && <p role="status">{message}</p>}
      <small>
        Photos are limited to 2 MB and remain private unless the review is
        approved.
      </small>
    </form>
  );
}

export function OrderDetailPage() {
  const { number = "" } = useParams();
  const [params] = useSearchParams();
  const [token] = useState(() => localStorage.getItem(ACCESS_KEY) || "");
  const [order, setOrder] = useState<CustomerOrder | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!token || !number) return;
    request<CustomerOrder>(`/orders/${encodeURIComponent(number)}`, {}, token)
      .then(setOrder)
      .catch((e) => setError(e.message));
  }, [token, number]);
  async function lookup(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    const form = new FormData(event.currentTarget);
    try {
      setOrder(
        await request<CustomerOrder>("/orders/lookup", {
          method: "POST",
          body: JSON.stringify({ number, email: form.get("email") }),
        }),
      );
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Could not look up that order.",
      );
    } finally {
      setBusy(false);
    }
  }
  if (order) return <OrderDetails order={order} token={token} />;
  return (
    <main className="lifecycle-page">
      <section className="lifecycle-card">
        <span className="lifecycle-eyebrow">ORDER DETAILS</span>
        <h1>Look up {number}</h1>
        {error && (
          <p role="alert" className="lifecycle-error">
            {error}
          </p>
        )}
        {token ? (
          <p role="status">Loading your order…</p>
        ) : (
          <>
            <p>Enter the checkout email used for this guest order.</p>
            <form className="lifecycle-form" onSubmit={lookup}>
              <label>
                Checkout email
                <input
                  name="email"
                  type="email"
                  required
                  autoComplete="email"
                />
              </label>
              <button className="lifecycle-button" disabled={busy}>
                {busy ? "Looking up…" : "View order"}
              </button>
            </form>
          </>
        )}
      </section>
    </main>
  );
}

type ConfirmationState =
  "processing" | "successful" | "pending" | "failed" | "invalid" | "not_found";
type ConfirmationOrder = {
  number: string;
  status: string;
  confirmation: ConfirmationState;
  currency: string;
  subtotal_cents: number;
  discount_cents: number;
  tax_cents: number;
  shipping_cents: number;
  total_cents: number;
  email: string;
  items: { name: string; quantity: number; unit_price_cents: number }[];
  tracking_number: string | null;
  carrier: string | null;
  tracking_url: string | null;
};

const CONFIRMATION_COPY: Record<
  ConfirmationState,
  { title: string; body: string; tone: "info" | "success" | "error" }
> = {
  processing: {
    title: "Payment processing",
    body: "We are confirming your payment. This page updates when the payment completes; you do not need to do anything.",
    tone: "info",
  },
  successful: {
    title: "Payment successful",
    body: "Your payment has been confirmed and your order is recorded.",
    tone: "success",
  },
  pending: {
    title: "Payment pending",
    body: "Your payment is still being confirmed. The order status will update automatically once the payment provider reports the final result.",
    tone: "info",
  },
  failed: {
    title: "Payment failed",
    body: "This payment did not complete. You have not been charged for a failed payment. You can start a new checkout from your bag.",
    tone: "error",
  },
  invalid: {
    title: "Missing checkout session",
    body: "No checkout session reference was provided, so we cannot show an order confirmation. If you completed a payment, check your email for the order confirmation.",
    tone: "error",
  },
  not_found: {
    title: "Order not found",
    body: "We could not find an order for this checkout session. If you completed a payment, check your email for the order confirmation or contact support.",
    tone: "error",
  },
};

function confirmationMoney(value: number, currency: string) {
  return new Intl.NumberFormat(undefined, {
    style: "currency",
    currency,
  }).format(value / 100);
}

export function OrderConfirmationPage() {
  const [params] = useSearchParams();
  const sessionId = params.get("session_id") || "";
  const [state, setState] = useState<ConfirmationState | null>(
    sessionId ? null : "invalid",
  );
  const [order, setOrder] = useState<ConfirmationOrder | null>(null);
  const [paymentStatus, setPaymentStatus] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [attempts, setAttempts] = useState(0);
  useEffect(() => {
    if (!sessionId) {
      setState("invalid");
      return;
    }
    let active = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    request<{ order: ConfirmationOrder; payment_status: string }>(
      `/checkout/verify?session_id=${encodeURIComponent(sessionId)}`,
    )
      .then((result) => {
        if (!active) return;
        setOrder(result.order);
        setPaymentStatus(result.payment_status);
        setState(result.order.confirmation);
        setError("");
        if (result.order.confirmation === "processing" && attempts < 5) {
          timer = setTimeout(() => setAttempts((n) => n + 1), 4000);
        }
      })
      .catch(() => {
        if (!active) return;
        setState("not_found");
        setError("We could not verify this checkout session right now.");
      });
    return () => {
      active = false;
      if (timer) clearTimeout(timer);
    };
  }, [sessionId, attempts]);
  const copy = CONFIRMATION_COPY[state ?? "invalid"];
  return (
    <LifecycleCard title={copy.title}>
      <p role={copy.tone === "error" ? "alert" : "status"}>{copy.body}</p>
      {error && (
        <p className="lifecycle-error" role="alert">
          {error}
        </p>
      )}
      {order && (
        <section className="lifecycle-panel">
          <h2>Order {order.number}</h2>
          <p>
            Status: <strong>{order.status.replaceAll("_", " ")}</strong>
            {paymentStatus
              ? ` · Payment: ${paymentStatus.replaceAll("_", " ")}`
              : ""}
          </p>
          <ul>
            {order.items.map((item, index) => (
              <li key={`${item.name}-${index}`}>
                {item.name} × {item.quantity} —{" "}
                {confirmationMoney(
                  item.unit_price_cents * item.quantity,
                  order.currency,
                )}
              </li>
            ))}
          </ul>
          <dl className="lifecycle-totals">
            <div>
              <dt>Subtotal</dt>
              <dd>{confirmationMoney(order.subtotal_cents, order.currency)}</dd>
            </div>
            {order.discount_cents > 0 && (
              <div>
                <dt>Discount</dt>
                <dd>
                  −{confirmationMoney(order.discount_cents, order.currency)}
                </dd>
              </div>
            )}
            <div>
              <dt>Shipping</dt>
              <dd>{confirmationMoney(order.shipping_cents, order.currency)}</dd>
            </div>
            <div>
              <dt>Tax</dt>
              <dd>{confirmationMoney(order.tax_cents, order.currency)}</dd>
            </div>
            <div>
              <dt>Total</dt>
              <dd>
                <strong>
                  {confirmationMoney(order.total_cents, order.currency)}
                </strong>
              </dd>
            </div>
          </dl>
          <p>A confirmation email has been sent to {order.email}.</p>
          <Link className="lifecycle-button secondary" to="/track">
            Track this order
          </Link>
          {(order.tracking_number || order.tracking_url) && (
            <p>
              {order.carrier ? `${order.carrier}: ` : ""}
              {order.tracking_number}{" "}
              {order.tracking_url && (
                <a href={order.tracking_url} target="_blank" rel="noreferrer">
                  Open carrier tracking
                </a>
              )}
            </p>
          )}
        </section>
      )}
      {(state === "processing" || state === "pending") && (
        <p role="status">Checking again shortly…</p>
      )}
      <p className="lifecycle-card-footer">
        Need support? <Link to="/contact">Contact HealthBridge</Link>
      </p>
    </LifecycleCard>
  );
}

export function TrackOrderPage() {
  const [order, setOrder] = useState<{
    number: string;
    status: string;
    tracking_number: string | null;
    carrier: string | null;
    tracking_url: string | null;
  } | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    const form = new FormData(event.currentTarget);
    try {
      setOrder(
        await request("/orders/track", {
          method: "POST",
          body: JSON.stringify({
            number: form.get("number"),
            email: form.get("email"),
          }),
        }),
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not find that order.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <LifecycleCard title="Track an order">
      <p>
        Enter the order number and checkout email. Tracking details appear once
        they are provided by the store.
      </p>
      <form className="lifecycle-form" onSubmit={submit}>
        <label>
          Order number
          <input name="number" required />
        </label>
        <label>
          Checkout email
          <input name="email" type="email" required autoComplete="email" />
        </label>
        <button className="lifecycle-button" disabled={busy}>
          {busy ? "Checking…" : "Find order"}
        </button>
      </form>
      {error && (
        <p role="alert" className="lifecycle-error">
          {error}
        </p>
      )}
      {order && (
        <section className="lifecycle-panel">
          <h2>{order.number}</h2>
          <p>Status: {order.status.replaceAll("_", " ")}</p>
          {(order.carrier || order.tracking_number || order.tracking_url) && (
            <div>
              <h3>Tracking</h3>
              {order.carrier && <p>Carrier: {order.carrier}</p>}
              {order.tracking_number && (
                <p>Tracking number: {order.tracking_number}</p>
              )}
              {order.tracking_url && (
                <a href={order.tracking_url} target="_blank" rel="noreferrer">
                  Open carrier tracking
                </a>
              )}
            </div>
          )}
        </section>
      )}
    </LifecycleCard>
  );
}

function AddressBook({ token }: { token: string }) {
  const [rows, setRows] = useState<CustomerAddress[]>([]);
  const [editing, setEditing] = useState<CustomerAddress | null>(null);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  async function load() {
    try {
      setRows(await request<CustomerAddress[]>("/users/addresses", {}, token));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load addresses.");
    }
  }
  useEffect(() => {
    void load();
  }, [token]);
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setMessage("");
    const form = new FormData(event.currentTarget);
    const body = Object.fromEntries(
      [
        "name",
        "line1",
        "line2",
        "city",
        "region",
        "postal_code",
        "country",
      ].map((field) => [field, String(form.get(field) || "")]),
    ) as Record<string, string>;
    body.is_default = String(form.get("is_default") === "on");
    try {
      await request(
        editing ? `/users/addresses/${editing.id}` : "/users/addresses",
        {
          method: editing ? "PATCH" : "POST",
          body: JSON.stringify({
            ...body,
            is_default: body.is_default === "true",
          }),
        },
        token,
      );
      setEditing(null);
      setMessage("Delivery address saved.");
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save address.");
    }
  }
  async function remove(address: CustomerAddress) {
    if (!window.confirm("Delete this saved delivery address?")) return;
    try {
      await request(
        `/users/addresses/${address.id}`,
        { method: "DELETE" },
        token,
      );
      setMessage("Delivery address deleted.");
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not delete address.");
    }
  }
  return (
    <section className="lifecycle-panel">
      <h2>Saved delivery addresses</h2>
      {error && (
        <p className="lifecycle-error" role="alert">
          {error}
        </p>
      )}
      {message && <p role="status">{message}</p>}
      {rows.map((address) => (
        <article className="lifecycle-order-head" key={address.id}>
          <div>
            <b>
              {address.name || "Delivery address"}
              {address.is_default ? " · Default" : ""}
            </b>
            <small>
              {address.line1}
              {address.line2 ? `, ${address.line2}` : ""}, {address.city},{" "}
              {address.country}
            </small>
          </div>
          <span>
            <button
              className="lifecycle-link-button"
              onClick={() => setEditing(address)}
            >
              Edit
            </button>{" "}
            <button
              className="lifecycle-link-button"
              onClick={() => void remove(address)}
            >
              Delete
            </button>
          </span>
        </article>
      ))}
      {!rows.length && <p>No saved addresses yet.</p>}
      <h3>{editing ? "Edit address" : "Add an address"}</h3>
      <form
        className="lifecycle-form"
        key={editing?.id || "new"}
        onSubmit={save}
      >
        <label>
          Recipient
          <input
            name="name"
            autoComplete="name"
            defaultValue={editing?.name || ""}
          />
        </label>
        <label>
          Address line 1
          <input
            name="line1"
            autoComplete="address-line1"
            required
            defaultValue={editing?.line1}
          />
        </label>
        <label>
          Address line 2
          <input
            name="line2"
            autoComplete="address-line2"
            defaultValue={editing?.line2 || ""}
          />
        </label>
        <label>
          City
          <input
            name="city"
            autoComplete="address-level2"
            required
            defaultValue={editing?.city}
          />
        </label>
        <label>
          Region or state
          <input
            name="region"
            autoComplete="address-level1"
            defaultValue={editing?.region || ""}
          />
        </label>
        <label>
          Postal code
          <input
            name="postal_code"
            autoComplete="postal-code"
            defaultValue={editing?.postal_code || ""}
          />
        </label>
        <label>
          Country code
          <input
            name="country"
            autoComplete="country"
            maxLength={2}
            minLength={2}
            required
            defaultValue={editing?.country || ""}
            placeholder="US"
          />
        </label>
        <label>
          <input
            type="checkbox"
            name="is_default"
            defaultChecked={editing?.is_default}
          />{" "}
          Make this the default address
        </label>
        <button className="lifecycle-button">Save delivery address</button>
        {editing && (
          <button
            className="lifecycle-button secondary"
            type="button"
            onClick={() => setEditing(null)}
          >
            Cancel edit
          </button>
        )}
      </form>
    </section>
  );
}

function LifecycleCard({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <main className="lifecycle-page">
      <section className="lifecycle-card">
        <div className="lifecycle-brand">
          <span>
            <HeartPulse size={21} />
          </span>
          <b>healthbridge</b>
        </div>
        <span className="lifecycle-eyebrow">CUSTOMER CARE</span>
        <h1>{title}</h1>
        {children}
        <p className="lifecycle-card-footer">
          Need support? <Link to="/contact">Contact HealthBridge</Link>
        </p>
      </section>
    </main>
  );
}
