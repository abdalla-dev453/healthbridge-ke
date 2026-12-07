import { useEffect, useState } from "react";
import { useQueries, useQuery } from "@tanstack/react-query";
import { Link, NavLink, Route, Routes, useParams, useLocation, useSearchParams } from "react-router-dom";
import AdminApp from "./admin/AdminApp";
import { AccountPage, EmailPreferencesPage, NewsletterConfirmPage, NewsletterSignup, OrderConfirmationPage, OrderDetailPage, TrackOrderPage, PasswordResetPage, PasswordResetRequestPage } from "./pages/LifecyclePages";
import {
  Activity,
  ArrowRight,
  Check,
  ChevronDown,
  Heart,
  Menu,
  Minus,
  Plus,
  Search,
  ShieldCheck,
  ShoppingBag,
  Star,
  X,
  Leaf,
  Truck,
  BookOpen,
  MessageCircle,
} from "lucide-react";
import { useCart, type Product } from "./store/cart";
import { apiGet, apiSend, apiUrl, customerToken, useStoreConfig, useWishlist, type CatalogArticle, type CatalogCategory, type CatalogCondition, type CatalogPolicy, type CatalogProduct, type PageMeta } from "./catalog";

const productCard = (product: CatalogProduct): Product => ({ id: product.id, name: product.name, price: product.price, currency: product.currency, category: product.category, image: product.image, description: product.description, review_count: product.review_count, average_rating: product.average_rating });

function RatingStars({ rating, count }: { rating: number; count: number }) {
  // Accessible verified-purchase rating: filled stars to the nearest half, aria label carries the exact value.
  const filled = Math.round(rating);
  return (
    <span className="rating" aria-label={`Rated ${rating} out of 5 by ${count} verified ${count === 1 ? "customer" : "customers"}`}>
      <span aria-hidden="true">
        {[1, 2, 3, 4, 5].map((star) => (
          <Star key={star} size={13} className={star <= filled ? "star on" : "star"} />
        ))}
      </span>
      <span className="rating-value">{rating.toFixed(1)}</span>
      <span className="rating-count">({count})</span>
    </span>
  );
}
const formatPrice = (amount: number, currency = "USD") => new Intl.NumberFormat(undefined, { style: "currency", currency }).format(amount);
function useFeaturedProducts() {
  return useQuery({ queryKey: ["catalog", "featured"], queryFn: async ({ signal }) => (await apiGet<CatalogProduct[]>("/products?per_page=3", signal)).data });
}
function useFreshCartCatalog() {
  const items = useCart((state) => state.items);
  const syncCatalog = useCart((state) => state.syncCatalog);
  const queries = useQueries({ queries: items.map(({ product }) => ({
    queryKey: ["product", product.id],
    queryFn: async ({ signal }: { signal: AbortSignal }) => (await apiGet<CatalogProduct>(`/products/${encodeURIComponent(product.id)}`, signal)).data,
  })) });
  const loaded = queries.length === items.length && queries.every((query) => query.isSuccess);
  const freshProducts = queries.flatMap((query) => query.data ? [productCard(query.data)] : []);
  useEffect(() => { if (loaded) syncCatalog(freshProducts); }, [loaded, freshProducts, syncCatalog]);
  return { loading: queries.some((query) => query.isPending), unavailable: queries.some((query) => query.isError) };
}
function Header() {
  const [open, setOpen] = useState(false);
  const count = useCart((s) => s.items.reduce((a, i) => a + i.quantity, 0));
  return (
    <header className="header">
      <div className="topline">
        Thoughtful wellness, delivered with care <span>•</span> Here for your
        everyday health journey
      </div>
      <nav className="nav wrap">
        <button
          className="icon mobile-menu"
          aria-label="Open menu"
          onClick={() => setOpen(!open)}
        >
          {open ? <X /> : <Menu />}
        </button>
        <Link className="logo" to="/">
          <span className="logo-mark">
            <Activity size={20} />
          </span>
          <span>
            health<span className="logo-light">bridge</span>
            <small>EVERYDAY WELLNESS, WITH CARE</small>
          </span>
        </Link>
        <div className={`links ${open ? "show" : ""}`}>
          <NavLink to="/shop">Shop</NavLink>
          <a href="/#conditions">Shop by condition</a>
          <NavLink to="/learn">Learn</NavLink>
          <NavLink to="/about">Our approach</NavLink>
          <NavLink to="/account">My account</NavLink>
        </div>
        <div className="nav-actions">
          <Link className="icon" to="/shop" aria-label="Search">
            <Search />
          </Link>
          <Link className="cart-link" to="/cart">
            <ShoppingBag size={20} />
            <span>Bag</span>
            <b>{count}</b>
          </Link>
        </div>
      </nav>
    </header>
  );
}
function Footer() {
  return (
    <footer>
      <div className="wrap footer-grid">
        <div>
          <Link className="logo footer-logo" to="/">
            <span className="logo-mark">
              <Activity />
            </span>
            <span>
              health<span className="logo-light">bridge</span>
            </span>
          </Link>
          <p>
            Practical support for everyday
            <br />
            chronic-condition care.
          </p>
          <p className="muted">
            Carefully selected wellness essentials
            <br />
            and clear, useful education.
          </p>
        </div>
        <div>
          <h4>Explore</h4>
          <Link to="/shop">Shop all</Link>
          <a href="/#conditions">Shop by condition</a>
          <Link to="/learn">Education hub</Link>
          <Link to="/about">About us</Link>
        </div>
        <div>
          <h4>Help & support</h4>
          <Link to="/faq">Frequently asked questions</Link>
          <Link to="/shipping">Shipping policy</Link>
          <Link to="/returns">Returns & refunds</Link>
          <Link to="/cancellation">Cancellation policy</Link>
          <Link to="/damaged-items">Damaged items</Link>
          <Link to="/stock-restock">Stock and restock</Link>
          <Link to="/contact">Contact us</Link>
          <Link to="/track">Track an order</Link>
        </div>
        <div>
          <h4>Stay in the know</h4>
          <p>Useful wellness guidance, delivered occasionally.</p>
<NewsletterSignup />
          <small>No spam. Unsubscribe anytime.</small>
        </div>
      </div>
      <div className="wrap footer-bottom">
        <span>© 2025 HealthBridge Wellness</span>
        <div>
          <Link to="/privacy">Privacy</Link>
          <Link to="/terms">Terms</Link>
          <Link to="/disclaimer">Medical disclaimer</Link>
        </div>
      </div>
    </footer>
  );
}
function Disclaimer() {
  return (
    <div className="disclaimer">
      <ShieldCheck size={18} />
      <span>
        <strong>A note about your health:</strong> This website does not provide
        medical advice. Consult a qualified healthcare professional before using
        any product, especially if you are pregnant, breastfeeding, have a
        medical condition, or take prescription medication.
      </span>
    </div>
  );
}
function WishlistHeart({ p }: { p: Product }) {
  const token = customerToken();
  const wishlist = useWishlist();
  const saved = (wishlist.data || []).some((item) => item.id === p.id);
  const [message, setMessage] = useState("");
  async function toggle() {
    setMessage("");
    try {
      if (saved) {
        await apiSend(`/wishlist/${encodeURIComponent(p.id)}`, "DELETE");
      } else {
        await apiSend(`/wishlist/${encodeURIComponent(p.id)}`, "POST");
      }
      await wishlist.refetch();
      setMessage(saved ? "Removed from your saved items." : "Saved to your account.");
      setTimeout(() => setMessage(""), 2500);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not update saved items.");
      setTimeout(() => setMessage(""), 3500);
    }
  }
  if (!token)
    return (
      <Link
        className="heart"
        aria-label={`Sign in to save ${p.name}`}
        to="/account"
        title="Sign in to save this product"
      >
        <Heart size={18} />
      </Link>
    );
  return (
    <span className="heart-wrap">
      <button
        className={saved ? "heart saved" : "heart"}
        aria-label={saved ? `Remove ${p.name} from saved items` : `Save ${p.name}`}
        aria-pressed={saved}
        onClick={(e) => {
          e.preventDefault();
          void toggle();
        }}
      >
        <Heart size={18} />
      </button>
      {message && <span className="heart-note" role="status">{message}</span>}
    </span>
  );
}
function ProductCard({ p }: { p: Product }) {
  const add = useCart((s) => s.add);
  return (
    <article className="product-card">
      <Link to={`/product/${p.id}`} className="product-image">
        <img src={p.image} alt={p.name} loading="lazy" />
        {p.badge && <span className="badge">{p.badge}</span>}
        <WishlistHeart p={p} />
      </Link>
      <div className="product-info">
        <span className="eyebrow">{p.category}</span>
        <Link to={`/product/${p.id}`}>
          <h3>{p.name}</h3>
        </Link>
        {typeof p.review_count === "number" && p.review_count > 0 && p.average_rating != null && (
          <RatingStars rating={p.average_rating} count={p.review_count} />
        )}
        <div className="product-bottom">
          <b>{formatPrice(p.price, p.currency)}</b>
          <button
            className="add-small"
            onClick={() => add(p)}
            aria-label={`Add ${p.name} to bag`}
          >
            <Plus size={18} />
          </button>
        </div>
      </div>
    </article>
  );
}
function Home() {
  const conditionQuery = useQuery({ queryKey: ["conditions"], queryFn: async ({ signal }) => (await apiGet<CatalogCondition[]>("/conditions", signal)).data });
  const featuredQuery = useFeaturedProducts();
  const articleQuery = useQuery({ queryKey: ["articles"], queryFn: async ({ signal }) => (await apiGet<CatalogArticle[]>("/content/articles", signal)).data });
  return (
    <>
      <section className="hero">
        <div className="wrap hero-grid">
          <div className="hero-copy">
            <span className="eyebrow">
              <span className="dot" /> A more thoughtful way to shop wellness
            </span>
            <h1>
              Everyday support for your <em>health journey.</em>
            </h1>
            <p>
              Find trusted wellness products, practical guidance, and easy
              reordering for chronic-condition care.
            </p>
            <div className="hero-actions">
              <a className="btn btn-primary" href="#conditions">
                Shop by condition <ArrowRight size={18} />
              </a>
              <Link className="btn btn-outline" to="/finder">
                Take the 60-second product finder
              </Link>
            </div>
            <div className="hero-note">
              <div className="avatar-stack">
                <i>J</i>
                <i>M</i>
                <i>A</i>
              </div>
              <span>
                <b>Thoughtful care, every day</b>
                <small>Trusted by our growing community</small>
              </span>
              <div className="stars">★★★★★</div>
            </div>
          </div>
          <div className="hero-visual">
            <img
              src="https://images.unsplash.com/photo-1540555700478-4be289fbecef?auto=format&fit=crop&w=1200&q=90"
              alt="Sunlit, calm wellness space with green plants"
            />
            <div className="float-card">
              <span className="float-icon">
                <Leaf />
              </span>
              <span>
                <b>Wellness, made personal</b>
                <small>Guidance for your everyday</small>
              </span>
              <Check size={19} className="check" />
            </div>
            <div className="visual-label">
              <span>01</span> SIMPLE. THOUGHTFUL. YOURS.
            </div>
          </div>
        </div>
        <div className="hero-decoration" />
      </section>
      <div className="trust-strip">
        <div className="wrap trust-items">
          <div>
            <ShieldCheck />
            <span>
              <b>Secure checkout</b>
              <small>Your information stays safe</small>
            </span>
          </div>
          <div>
            <Check />
            <span>
              <b>Carefully selected</b>
              <small>Thoughtful product standards</small>
            </span>
          </div>
          <div>
            <BookOpen />
            <span>
              <b>Practical education</b>
              <small>Clear guidance you can trust</small>
            </span>
          </div>
          <div>
            <Truck />
            <span>
              <b>Shipping where available</b>
              <small>Clear delivery information</small>
            </span>
          </div>
        </div>
      </div>
      <section id="conditions" className="section wrap">
        <SectionHeading
          tag="FIND YOUR STARTING POINT"
          title="Support for what matters to you"
          text="Explore practical guidance and carefully selected products by wellness goal."
        />
        <div className="condition-grid">
          {(conditionQuery.data || []).map((condition) => (
            <Link
              to={`/conditions/${condition.id}`}
              className="condition-card"
              key={condition.id}
            >
              <span className="condition-icon"><Heart size={20} /></span>
              <h3>{condition.name}</h3>
              <p>{condition.description}</p>
              <span className="text-link">
                Explore support <ArrowRight size={16} />
              </span>
            </Link>
          ))}
        </div>
        {conditionQuery.isLoading && <p role="status">Loading categories…</p>}
        {conditionQuery.isError && <p role="alert">Wellness categories are temporarily unavailable.</p>}
        <Disclaimer />
      </section>
      <section className="section section-tint">
        <div className="wrap">
          <div className="row-head">
            <SectionHeading
              tag="A FEW COMMUNITY FAVORITES"
              title="Small steps, thoughtfully supported"
              text="Everyday essentials selected with care for your wellness routine."
            />
            <Link className="text-link" to="/shop">
              Shop all products <ArrowRight size={17} />
            </Link>
          </div>
          <div className="product-grid">
            {featuredQuery.data?.map((p) => <ProductCard p={productCard(p)} key={p.id} />)}
          </div>
          {featuredQuery.isLoading && <p role="status">Loading products…</p>}
          {featuredQuery.isError && <p role="alert">Products are temporarily unavailable. Please try again shortly.</p>}
          {featuredQuery.data?.length === 0 && <p>No products are currently available.</p>}
        </div>
      </section>
      <section className="section wrap finder-banner">
        <div className="finder-art">
          <span className="sun" />
          <img
            src="https://images.unsplash.com/photo-1499209974431-9dddcece7f88?auto=format&fit=crop&w=850&q=85"
            alt="A quiet green landscape in soft morning light"
            loading="lazy"
          />
        </div>
        <div className="finder-copy">
          <span className="eyebrow">A GOOD PLACE TO BEGIN</span>
          <h2>Not sure where to start?</h2>
          <p>
            Answer a few simple questions about your goals and preferences.
            We’ll point you toward relevant products and helpful reading.
          </p>
          <Link className="btn btn-accent" to="/finder">
            Find my starting point <ArrowRight size={18} />
          </Link>
          <small>Not a diagnosis. Just a little direction.</small>
        </div>
      </section>
      <section className="section section-tint">
        <div className="wrap">
          <div className="row-head">
            <SectionHeading
              tag="THE HEALTHBRIDGE APPROACH"
              title="A little more care in every step"
            />
            <Link className="text-link" to="/about">
              Our approach <ArrowRight size={17} />
            </Link>
          </div>
          <div className="steps">
            {[
              [
                "01",
                "Choose your health goal",
                "Start with the area of everyday wellness you’d like to focus on.",
              ],
              [
                "02",
                "Find simple guidance",
                "Explore clear product details and useful, evidence-aware education.",
              ],
              [
                "03",
                "Order with confidence",
                "Secure checkout and straightforward delivery information.",
              ],
              [
                "04",
                "Keep your routine going",
                "Get friendly support and make reordering easy.",
              ],
            ].map(([n, t, d]) => (
              <div className="step" key={n}>
                <span>{n}</span>
                <h3>{t}</h3>
                <p>{d}</p>
              </div>
            ))}
          </div>
        </div>
      </section>
      <section className="section wrap">
        <div className="row-head">
          <SectionHeading
            tag="A LITTLE KNOWLEDGE GOES A LONG WAY"
            title="Guidance for real life"
            text="Practical, plain-language reads for your everyday wellness journey."
          />
          <Link className="text-link" to="/learn">
            Visit the learning hub <ArrowRight size={17} />
          </Link>
        </div>
        <div className="article-grid">
          {(articleQuery.data || []).slice(0, 3).map((article, i) => (
            <Link to={`/learn/${article.slug}`} className="article-card" key={article.slug}>
              <div className={`article-art art-${i}`}><BookOpen /></div>
              <div className="article-info">
                <span className="eyebrow">EDUCATIONAL CONTENT · {article.reading_minutes} MIN READ</span>
                <h3>{article.title}</h3>
                <span className="text-link">Read article <ArrowRight size={15} /></span>
              </div>
            </Link>
          ))}
        </div>
      </section>
      <section className="newsletter-band">
        <div className="wrap newsletter-inner">
          <div>
            <span className="eyebrow">A NOTE FROM HEALTHBRIDGE</span>
            <h2>Good things, in your inbox.</h2>
            <p>Get thoughtful guidance and new arrivals, from time to time.</p>
          </div>
<NewsletterSignup />
        </div>
      </section>
    </>
  );
}
function SectionHeading({
  tag,
  title,
  text,
}: {
  tag: string;
  title: string;
  text?: string;
}) {
  return (
    <div className="section-heading">
      <span className="eyebrow">{tag}</span>
      <h2>{title}</h2>
      {text && <p>{text}</p>}
    </div>
  );
}
function checkoutKeyForCart(items: { product: Product; quantity: number }[], addressId = "") {
  const fingerprint = items
    .map(({ product, quantity }) => `${product.id}:${quantity}`)
    .sort()
    .join("|") + `|address:${addressId}`;
  const storageKey = "healthbridge-checkout-request";
  try {
    const saved = sessionStorage.getItem(storageKey);
    if (saved) {
      const parsed = JSON.parse(saved) as { fingerprint?: string; key?: string };
      if (parsed.fingerprint === fingerprint && parsed.key) return parsed.key;
    }
    const key = crypto.randomUUID();
    sessionStorage.setItem(storageKey, JSON.stringify({ fingerprint, key }));
    return key;
  } catch {
    return crypto.randomUUID();
  }
}
function Shop() {
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [sort, setSort] = useState("name");
  const [page, setPage] = useState(1);
  const categories = useQuery({ queryKey: ["categories"], queryFn: async ({ signal }) => (await apiGet<CatalogCategory[]>("/categories", signal)).data });
  const query = useQuery({ queryKey: ["products", search, category, sort, page], queryFn: async ({ signal }) => apiGet<CatalogProduct[]>(`/products?q=${encodeURIComponent(search)}&category=${encodeURIComponent(category)}&sort=${sort}&page=${page}&per_page=12`, signal) });
  const meta = query.data?.meta as unknown as PageMeta | undefined;
  return <main className="wrap page"><div className="crumb">Home <span>/</span> Shop</div><SectionHeading tag="THOUGHTFULLY SELECTED" title="Shop all wellness" text="A small, considered collection to support your everyday routine."/><div className="shop-toolbar"><label>Search products <input value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} placeholder="Search the catalog" /></label><label>Category <select aria-label="Filter by category" value={category} onChange={(e) => { setCategory(e.target.value); setPage(1); }}><option value="">All categories</option>{(categories.data || []).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label><label>Sort <select aria-label="Sort products" value={sort} onChange={(e) => setSort(e.target.value)}><option value="name">Name</option><option value="price_asc">Price: low to high</option><option value="price_desc">Price: high to low</option></select></label><span>{meta?.total ?? 0} products</span></div>{query.isLoading ? <p role="status">Loading products…</p> : query.isError ? <p role="alert">{query.error.message}</p> : query.data?.data.length ? <div className="product-grid">{query.data.data.map((p) => <ProductCard p={productCard(p)} key={p.id}/>)}</div> : <div className="empty"><h2>No products found</h2><p>Try a different search or category.</p></div>}<div className="quiz-actions"><button className="btn btn-outline" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button><span>Page {meta?.page ?? page} of {Math.max(meta?.pages ?? 0, 1)}</span><button className="btn btn-outline" disabled={page >= (meta?.pages ?? 0)} onClick={() => setPage(page + 1)}>Next</button></div><Disclaimer/></main>;
}
function ProductDetail() {
  const { id = "" } = useParams();
  const query = useQuery({ queryKey: ["product", id], queryFn: async ({ signal }) => (await apiGet<CatalogProduct>(`/products/${encodeURIComponent(id)}`, signal)).data, enabled: !!id });
  const related = useQuery({ queryKey: ["related", id], queryFn: async ({ signal }) => (await apiGet<CatalogProduct[]>(`/products?per_page=12`, signal)).data.filter((product) => product.id !== id).slice(0, 3) });
  const add = useCart((state) => state.add);
  const p = query.data;
  if (query.isLoading) return <main className="wrap page"><p role="status">Loading product…</p></main>;
  if (query.isError || !p) return <main className="wrap page empty"><h1>Product unavailable</h1><p>This product could not be found or is no longer available.</p><Link className="btn btn-primary" to="/shop">Browse products</Link></main>;
  const product = productCard(p);
  return <main className="wrap page"><div className="crumb">Home <span>/</span> <Link to="/shop">Shop</Link> <span>/</span> {p.name}</div><div className="detail-grid"><div className="detail-image"><img src={p.image} alt={p.name}/></div><div className="detail-copy"><span className="eyebrow">{p.category}</span><h1>{p.name}</h1><div className="detail-price">{new Intl.NumberFormat(undefined,{style:"currency",currency:p.currency}).format(p.price)} <span>{p.currency}</span></div><p>{p.description}</p><p className="stock">{p.stock > 0 ? <><Check size={17}/> Available</> : "Currently out of stock"}</p><div className="detail-rule"/><h3>Product details</h3><p>{p.ingredients}</p><div className="detail-meta"><p><b>Suggested use</b><span>{p.suggested_use}</span></p><p><b>Warnings & allergens</b><span>{p.warnings} {p.allergens}</span></p><p><b>Shipping</b><span>Availability is confirmed at checkout.</span></p></div><button className="btn btn-accent add-cart" disabled={p.stock < 1} onClick={() => add(product)}>Add to bag — {new Intl.NumberFormat(undefined,{style:"currency",currency:p.currency}).format(p.price)} <ShoppingBag size={19}/></button><Disclaimer/></div></div><ProductReviews slug={p.id} average={p.average_rating} count={p.review_count}/><section className="section"><SectionHeading tag="MORE FROM THE CATALOG" title="Other available products"/><div className="product-grid">{related.data?.map((other) => <ProductCard p={productCard(other)} key={other.id}/>)}</div></section></main>;
}

type ReviewItem = { id: number; rating: number; title: string | null; body: string; reviewer_name: string; created_at: string };

function ProductReviews({ slug, average, count }: { slug: string; average: number | null | undefined; count: number | undefined }) {
  const reviews = useQuery({ queryKey: ["reviews", slug], queryFn: async ({ signal }) => (await apiGet<ReviewItem[]>(`/reviews/${encodeURIComponent(slug)}`, signal)).data, enabled: !!slug });
  const items = reviews.data ?? [];
  if (reviews.isPending || items.length === 0) return null;
  return (
    <section className="section reviews-section">
      <SectionHeading tag="VERIFIED PURCHASES" title="What customers say"/>
      {typeof average === "number" && typeof count === "number" && count > 0 && (
        <p className="reviews-summary"><RatingStars rating={average} count={count}/> <span>Based on {count} verified {count === 1 ? "purchase" : "purchases"}. Only customers with a completed order can review.</span></p>
      )}
      <div className="review-list">
        {items.map((review) => (
          <article className="review-card" key={review.id}>
            <div className="review-head">
              <span className="rating" aria-label={`Rated ${review.rating} out of 5`}>
                <span aria-hidden="true">{[1,2,3,4,5].map((star) => <Star key={star} size={13} className={star <= review.rating ? "star on" : "star"}/>)}</span>
              </span>
              <b>{review.title}</b>
            </div>
            <p>{review.body}</p>
            <footer>Verified purchase · {review.reviewer_name}</footer>
          </article>
        ))}
      </div>
    </section>
  );
}

function Cart() {
  const { items, remove, quantity, add } = useCart();
  const catalog = useFreshCartCatalog();
  const storeConfig = useStoreConfig();
  const shippingLabel = !storeConfig.data
    ? "Checking…"
    : storeConfig.data.shipping_configured
      ? "Shown in hosted checkout"
      : "Not yet calculated";
  const [searchParams, setSearchParams] = useSearchParams();
  const [restoreMessage, setRestoreMessage] = useState("");
  useEffect(() => {
    const token = searchParams.get("restore");
    if (!token) return;
    let active = true;
    fetch(`${import.meta.env.VITE_API_URL || "http://localhost:5000/api/v1"}/marketing/abandoned-cart/restore`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ token }),
    }).then(async (response) => {
      const envelope = await response.json();
      if (!response.ok) throw new Error(envelope.error?.message || "This saved cart link is no longer available.");
      if (!active) return;
      for (const product of envelope.data.items) for (let index = 0; index < product.quantity; index += 1) add(product);
      setRestoreMessage(envelope.data.items.length ? "Your saved items were restored to your bag." : "Those saved items are no longer available.");
      setSearchParams({}, { replace: true });
    }).catch((error) => { if (active) { setRestoreMessage(error instanceof Error ? error.message : "Could not restore this cart."); setSearchParams({}, { replace: true }); } });
    return () => { active = false; };
  }, [searchParams, setSearchParams, add]);
  const subtotal = items.reduce((s, i) => s + i.product.price * i.quantity, 0);
  return (
    <main className="wrap page">
      <div className="crumb">
        Home <span>/</span> Your bag
      </div>
      <SectionHeading
        tag="YOUR SELECTION"
        title="Your bag"
        text="A little support for your everyday routine."
      />
      {restoreMessage && <p className="notice" role="status">{restoreMessage}</p>}
      {catalog.loading && items.length > 0 && <p role="status">Refreshing current product details…</p>}
      {catalog.unavailable && items.length > 0 && <p role="alert">One or more products are unavailable. Remove them from your bag before checkout.</p>}
      {items.length === 0 ? (
        <div className="empty">
          <span className="condition-icon">
            <ShoppingBag />
          </span>
          <h2>Your bag is taking a rest</h2>
          <p>Explore our thoughtfully selected everyday wellness essentials.</p>
          <Link className="btn btn-primary" to="/shop">
            Explore the shop <ArrowRight />
          </Link>
        </div>
      ) : (
        <div className="cart-layout">
          <div className="cart-items">
            {items.map(({ product: p, quantity: q }) => (
              <div className="cart-item" key={p.id}>
                <img src={p.image} alt="" />
                <div className="cart-item-info">
                  <span className="eyebrow">{p.category}</span>
                  <h3>{p.name}</h3>
                  <b>{formatPrice(p.price, p.currency)}</b>
                  <div className="qty">
                    <button
                      onClick={() => quantity(p.id, q - 1)}
                      aria-label="Decrease quantity"
                    >
                      <Minus size={15} />
                    </button>
                    <span>{q}</span>
                    <button
                      onClick={() => quantity(p.id, q + 1)}
                      aria-label="Increase quantity"
                    >
                      <Plus size={15} />
                    </button>
                  </div>
                </div>
                <button className="remove" onClick={() => remove(p.id)}>
                  Remove
                </button>
              </div>
            ))}
          </div>
          <aside className="summary">
            <h3>Order summary</h3>
            <div>
              <span>Subtotal</span>
              <b>{formatPrice(subtotal, items[0]?.product.currency)}</b>
            </div>
            <div>
              <span>Shipping</span>
              <span>{shippingLabel}</span>
            </div>
            {storeConfig.data && !storeConfig.data.shipping_configured && (
              <p className="notice" role="status">
                Shipping is not yet calculated for this store. Checkout opens once shipping is configured.
              </p>
            )}
            <div className="summary-total">
              <span>Total</span>
              <b>{formatPrice(subtotal, items[0]?.product.currency)}</b>
            </div>
            {catalog.unavailable || catalog.loading || (storeConfig.isSuccess && !storeConfig.data.shipping_configured)
              ? <button className="btn btn-accent full" disabled>Checking your products…</button>
              : <Link className="btn btn-accent full" to="/checkout">Continue to checkout <ArrowRight /></Link>}
            <p>
              <ShieldCheck size={15} /> Secure checkout
            </p>
          </aside>
        </div>
      )}
    </main>
  );
}
function FinderSubmission({ answers, onSaved }: { answers: string[]; onSaved: () => void }) {
  const questions = [
    "Support goal",
    "Area of interest",
    "Dietary preferences",
    "Budget",
    "Shipping country",
    "Purchase preference",
  ];
  const [email, setEmail] = useState("");
  const [consent, setConsent] = useState(false);
  const [state, setState] = useState<"idle" | "busy" | "done" | "error">("idle");
  const [message, setMessage] = useState("");
  async function submit() {
    setState("busy");
    setMessage("");
    try {
      await fetch(apiUrl("/quiz"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          answers: Object.fromEntries(questions.map((q, i) => [q, answers[i]])),
          ...(email && consent ? { email } : {}),
        }),
      });
      setState("done");
      onSaved();
    } catch {
      setState("error");
      setMessage("We could not save your preferences, but your suggestions still work.");
      onSaved();
    }
  }
  if (state === "done") return null;
  return (
    <form
      className="finder-submission"
      onSubmit={(e) => {
        e.preventDefault();
        void submit();
      }}
    >
      <small>Optional: save your answers so we can improve the guidance.</small>
      {state === "error" && <small role="status">{message}</small>}
      <div className="finder-submission-row">
        <input
          type="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          placeholder="Email (optional)"
          aria-label="Email address"
          autoComplete="email"
        />
        <button className="btn btn-outline" disabled={state === "busy" || (email !== "" && !consent)}>
          {state === "busy" ? "Saving…" : "Save my answers"}
        </button>
      </div>
      {email !== "" && (
        <label className="finder-consent">
          <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} required />{" "}
          It&apos;s okay to email me occasional HealthBridge guidance. I can unsubscribe anytime.
        </label>
      )}
    </form>
  );
}
function Finder() {
  const productQuery = useQuery({ queryKey: ["finder-products"], queryFn: async ({ signal }) => (await apiGet<CatalogProduct[]>("/products?per_page=12", signal)).data });
  const [step, setStep] = useState(0);
  const [answers, setAnswers] = useState<string[]>([]);
  const [savedSubmission, setSavedSubmission] = useState(false);
  const countryCode = ({ "United States": "US", "United Kingdom": "GB", Canada: "CA" } as Record<string, string>)[answers[4]];
  const budgetLimit = answers[3] === "Under $25" ? 25 : answers[3] === "$25–$50" ? 50 : null;
  const suggestions = (productQuery.data || []).filter((product) =>
    (!countryCode || product.countries.includes(countryCode)) &&
    (budgetLimit === null || product.currency !== "USD" || product.price <= budgetLimit),
  );
  const questions = [
    "What would you like a little more support with?",
    "Which area feels most relevant today?",
    "Any dietary preferences?",
    "What feels comfortable for your budget?",
    "Where should we check availability?",
    "What kind of purchase suits you?",
  ];
  const opts = [
    [
      "Everyday energy",
      "Digestive wellness",
      "Movement & mobility",
      "Sleep & relaxation",
    ],
    [
      "Daily wellness",
      "Heart-healthy habits",
      "Comfort & movement",
      "Healthy routines",
    ],
    ["No preference", "Plant-based", "Gluten-free", "Not sure"],
    ["Under $25", "$25–$50", "$50+", "No preference"],
    ["United States", "United Kingdom", "Canada", "Other"],
    ["One-time purchase", "Regular restock", "Not sure yet"],
  ];
  return (
    <main className="wrap page finder-page">
      <div className="crumb">
        Home <span>/</span> Product finder
      </div>
      <div className="finder-box">
        <span className="eyebrow">YOUR EVERYDAY WELLNESS FINDER</span>
        <h1>A thoughtful place to start.</h1>
        <p>
          Tell us a little about your goals and preferences, and we’ll help you
          explore relevant products and reading.
        </p>
        <Disclaimer />
        {step < 6 ? (
          <div className="quiz">
            <div className="progress-label">
              <span>QUESTION {step + 1} OF 6</span>
              <span>{Math.round((step / 6) * 100)}% complete</span>
            </div>
            <div className="progress">
              <i style={{ width: `${(step / 6) * 100}%` }} />
            </div>
            <h2>{questions[step]}</h2>
            <div className="options">
              {opts[step].map((o) => (
                <button
                  className={answers[step] === o ? "selected" : ""}
                  onClick={() =>
                    setAnswers((a) => {
                      const n = [...a];
                      n[step] = o;
                      return n;
                    })
                  }
                  key={o}
                >
                  {o}
                  <ArrowRight size={17} />
                </button>
              ))}
            </div>
            <div className="quiz-actions">
              <button
                className="text-link"
                onClick={() => setStep(Math.max(0, step - 1))}
                disabled={step === 0}
              >
                Back
              </button>
              <button
                className="btn btn-primary"
                disabled={!answers[step]}
                onClick={() => setStep(step + 1)}
              >
                {step === 5 ? "See my suggestions" : "Continue"}{" "}
                <ArrowRight size={17} />
              </button>
            </div>
          </div>
        ) : (
          <div className="result">
            <span className="condition-icon">
              <Check />
            </span>
            {savedSubmission ? null : <FinderSubmission answers={answers} onSaved={() => setSavedSubmission(true)} />}
            <h2>Your starting point is ready</h2>
            <p>
              Based on your preferences, these everyday essentials may be a
              useful place to explore. This is general product guidance, not a
              diagnosis or medical recommendation.
            </p>
            {productQuery.isLoading ? <p role="status">Loading available catalog matches…</p> : productQuery.isError ? <p role="alert">Product suggestions are temporarily unavailable.</p> : suggestions.length ? <div className="product-grid">{suggestions.slice(0, 2).map((p) => <ProductCard key={p.id} p={productCard(p)} />)}</div> : <p>No current catalog items match those availability and budget preferences. You can change your answers or browse the full shop.</p>}
            <button
              className="btn btn-outline"
              onClick={() => {
                setStep(0);
                setAnswers([]);
              }}
            >
              Start again
            </button>
          </div>
        )}
        <small className="quiz-disclaimer">
          This finder does not diagnose, treat, or prevent any condition. Please
          consult a qualified healthcare professional about your health.
        </small>
      </div>
    </main>
  );
}
function ContentPage() {
  const { slug } = useParams();
  const location = useLocation();
  const pathSegments = location.pathname.split("/").filter(Boolean);
  const pageSlug = slug || pathSegments[pathSegments.length - 1] || "";
  const articleSlug = location.pathname.startsWith("/learn/") && pageSlug ? pageSlug : "";
  const policySlug = pageSlug ? ({ returns: "returns-refunds", disclaimer: "medical-disclaimer" } as Record<string, string>)[pageSlug] || (["privacy", "terms", "shipping", "cancellation", "damaged-items", "stock-restock", "faq", "contact", "about"].includes(pageSlug) ? pageSlug : "") : "";
  const conditionsQuery = useQuery({ queryKey: ["conditions"], queryFn: async ({ signal }) => (await apiGet<CatalogCondition[]>("/conditions", signal)).data, enabled: location.pathname.startsWith("/conditions/") });
  const condition = conditionsQuery.data?.find((item) => item.id === pageSlug);
  const conditionProducts = useQuery({ queryKey: ["condition-products", pageSlug], queryFn: async ({ signal }) => (await apiGet<CatalogProduct[]>(`/products?condition=${encodeURIComponent(pageSlug)}&per_page=12`, signal)).data, enabled: !!condition });
  const articleQuery = useQuery({ queryKey: ["article", articleSlug], queryFn: async ({ signal }) => (await apiGet<CatalogArticle>(`/content/articles/${encodeURIComponent(articleSlug)}`, signal)).data, enabled: !!articleSlug });
  const policyQuery = useQuery({ queryKey: ["policy", policySlug], queryFn: async ({ signal }) => (await apiGet<CatalogPolicy>(`/content/policies/${encodeURIComponent(policySlug)}`, signal)).data, enabled: !!policySlug });
  const articlesQuery = useQuery({ queryKey: ["articles"], queryFn: async ({ signal }) => (await apiGet<CatalogArticle[]>("/content/articles", signal)).data, enabled: pageSlug === "learn" });
  const title = condition?.name || policyQuery.data?.title || (pageSlug === "learn" ? "A little knowledge goes a long way" : pageSlug.replaceAll("-", " ").replace(/^./, (x: string) => x.toUpperCase()) || "HealthBridge");
  return <main className="wrap page"><div className="crumb">Home <span>/</span> {title}</div><SectionHeading tag="HEALTHBRIDGE" title={articleQuery.data?.title || title} text={condition?.description}/>{pageSlug === "learn" ? <><div className="article-list">{articlesQuery.data?.map((article) => <article key={article.slug}><span className="eyebrow">EDUCATIONAL CONTENT · {article.reading_minutes} MIN READ</span><h2>{article.title}</h2><p>{article.summary}</p><Link className="text-link" to={`/learn/${article.slug}`}>Read article <ArrowRight size={16}/></Link></article>)}</div><Disclaimer/></> : condition ? <div className="content-panel"><p>{condition.description}</p><p>Explore product details and educational information. This page does not replace medical advice.</p>{conditionProducts.isLoading ? <p role="status">Loading products…</p> : conditionProducts.data?.length ? <div className="product-grid">{conditionProducts.data.map((item) => <ProductCard key={item.id} p={productCard(item)}/>)}</div> : <p>No products are currently associated with this category.</p>}<Link className="btn btn-primary" to="/finder">Explore the product finder <ArrowRight size={17}/></Link><Disclaimer/></div> : articleSlug && articleQuery.data ? <article className="content-panel"><p>{articleQuery.data.summary}</p><div>{articleQuery.data.body}</div><p className="muted">Author: {articleQuery.data.author || "HealthBridge"}{articleQuery.data.reviewed_by ? ` · Reviewed by ${articleQuery.data.reviewed_by}` : ""}</p><Disclaimer/></article> : articleSlug && articleQuery.isLoading ? <p role="status">Loading article…</p> : articleSlug && articleQuery.isError ? <p role="alert">This article is unavailable.</p> : policySlug && policyQuery.isLoading ? <p role="status">Loading page…</p> : policySlug && policyQuery.data ? <article className="content-panel"><p className="muted">{policyQuery.data.published ? `Reviewed by ${policyQuery.data.reviewed_by}` : "Draft content for merchant completion and review. This is not a final policy."}</p><div className="policy-body">{policyQuery.data.body}</div></article> : policySlug && policyQuery.isError ? <p role="alert">This page is unavailable.</p> : <div className="content-panel"><p>This page has no published content.</p></div>}</main>;
}

function Checkout() {
  const { items } = useCart();
  const catalog = useFreshCartCatalog();
  const storeConfig = useStoreConfig();
  const shippingNotice = storeConfig.data
    ? storeConfig.data.shipping_configured
      ? "A shipping fee is applied to your order in hosted checkout. Shipping coverage and rates are set by the store."
      : "Shipping is not yet calculated for this store, so checkout is unavailable. Please contact support for current delivery options."
    : "Checking shipping availability…";
  const [savedAddresses, setSavedAddresses] = useState<{id:number;name:string;line1:string;city:string;country:string;is_default:boolean}[]>([]);
  const [selectedAddress, setSelectedAddress] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const subtotal = items.reduce((s, i) => s + i.product.price * i.quantity, 0);
  useEffect(() => {
    const token = localStorage.getItem("healthbridge-customer-access");
    if (!token) return;
    fetch(apiUrl("/users/addresses"), { headers: { Authorization: `Bearer ${token}` } }).then(async (response) => {
      const payload = await response.json(); if (!response.ok) throw new Error(payload.error?.message || "Could not load saved addresses.");
      const addresses = payload.data as typeof savedAddresses; setSavedAddresses(addresses);
      const preferred = addresses.find((address) => address.is_default); if (preferred) setSelectedAddress(String(preferred.id));
    }).catch(() => setSavedAddresses([]));
  }, []);
  return (
    <main className="wrap page">
      <div className="crumb">
        Home <span>/</span> Checkout
      </div>
      <SectionHeading
        tag="SECURE CHECKOUT"
        title="Checkout"
        text="Continue securely with Stripe. You can choose a saved address here, then confirm the delivery details in hosted checkout."
      />
      <form
        className="checkout"
        onSubmit={async (e) => {
          e.preventDefault();
          if (catalog.loading || catalog.unavailable) {
            setError("Refresh your bag and remove any unavailable products before checkout.");
            return;
          }
          setLoading(true);
          setError("");
          try {
            const form = new FormData(e.currentTarget);
            if (form.get("cart_reminder") === "on") {
              const cartToken = localStorage.getItem("healthbridge-abandoned-cart-token") || crypto.randomUUID();
              localStorage.setItem("healthbridge-abandoned-cart-token", cartToken);
              try {
                await fetch(`${import.meta.env.VITE_API_URL || "http://localhost:5000/api/v1"}/marketing/abandoned-cart`, {
                  method: "POST", headers: { "Content-Type": "application/json" },
                  body: JSON.stringify({ email: form.get("email"), cart_token: cartToken, consent: true, items: items.map(({ product, quantity }) => ({ product_id: product.id, quantity })) }),
                });
              } catch { /* Reminder consent is optional and does not block secure checkout. */ }
            }
            const response = await fetch(
              `${import.meta.env.VITE_API_URL || "http://localhost:5000/api/v1"}/checkout/session`,
              {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                  email: form.get("email"),
                  idempotency_key: checkoutKeyForCart(items, selectedAddress),
                  ...(selectedAddress ? { shipping_address_id: Number(selectedAddress) } : {}),
                  items: items.map(({ product, quantity }) => ({
                    product_id: product.id,
                    quantity,
                  })),
                }),
              },
            );
            const payload = await response.json();
            if (!response.ok) {
              if (payload.error?.message?.includes("session expired")) {
                sessionStorage.removeItem("healthbridge-checkout-request");
              }
              throw new Error(
                payload.error?.message || "Checkout could not be started.",
              );
            }
            window.location.assign(payload.data.checkout_url);
          } catch (cause) {
            setError(
              cause instanceof Error
                ? cause.message
                : "Checkout could not be started. Please try again.",
            );
            setLoading(false);
          }
        }}
      >
        <div className="checkout-fields">
          <h2>Contact</h2>
          <label>
            Email address
            <input
              name="email"
              required
              type="email"
              placeholder="you@example.com"
            />
          </label>
          {savedAddresses.length > 0 && <label>Saved delivery address<select value={selectedAddress} onChange={(event) => setSelectedAddress(event.target.value)}><option value="">Enter another address in Stripe</option>{savedAddresses.map((address) => <option key={address.id} value={address.id}>{address.name ? `${address.name} · ` : ""}{address.line1}, {address.city}, {address.country}{address.is_default ? " · Default" : ""}</option>)}</select></label>}
          <label className="cart-reminder-consent">
            <input name="cart_reminder" type="checkbox" /> Email me one reminder if I leave these items in my cart.
          </label>
          {error && (
            <p className="checkout-error" role="alert">
              {error}
            </p>
          )}
          <button
            className="btn btn-accent full"
            disabled={loading || items.length === 0 || catalog.loading || catalog.unavailable || (storeConfig.isSuccess && !storeConfig.data.shipping_configured)}
          >
            {loading ? "Connecting securely…" : catalog.loading ? "Checking current prices…" : "Continue to secure payment"}
            <ArrowRight />
          </button>
          <p className="secure">
            <ShieldCheck size={16} /> Your payment details are handled securely
            by our payment provider.
          </p>
        </div>
        <aside className="summary">
          <h3>Your order</h3>
          {items.map((i) => (
            <div key={i.product.id}>
              <span>
                {i.product.name} × {i.quantity}
              </span>
              <b>{formatPrice(i.product.price * i.quantity, i.product.currency)}</b>
            </div>
          ))}
          <div className="summary-total">
            <span>Subtotal</span>
            <b>{formatPrice(subtotal, items[0]?.product.currency)}</b>
          </div>
          <p>{shippingNotice}</p>
          {storeConfig.data && !storeConfig.data.shipping_configured && (
            <p className="checkout-error" role="alert">
              Shipping is not yet calculated. This store cannot accept orders until shipping is configured.
            </p>
          )}
          <p>Taxes are not calculated automatically. Any applicable taxes are confirmed by the store team before any charge is finalized.</p>
          <Disclaimer />
        </aside>
      </form>
    </main>
  );
}
function NotFound() {
  return (
    <main className="wrap page empty">
      <span className="eyebrow">404 · PAGE NOT FOUND</span>
      <h1>Let’s find your way back.</h1>
      <p>This page may have moved, or the link may be out of date.</p>
      <Link className="btn btn-primary" to="/">
        Back to home <ArrowRight />
      </Link>
    </main>
  );
}
export default function App() {
  const location = useLocation();
  const isAdmin = location.pathname === "/admin" || location.pathname.startsWith("/admin/");
  if (isAdmin) return <Routes><Route path="/admin/*" element={<AdminApp />} /></Routes>;
  return (
    <>
      <Header />
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/shop" element={<Shop />} />
        <Route path="/product/:id" element={<ProductDetail />} />
        <Route path="/cart" element={<Cart />} />
        <Route path="/checkout" element={<Checkout />} />
        <Route path="/finder" element={<Finder />} />
        <Route path="/learn" element={<ContentPage />} />
        <Route path="/learn/:slug" element={<ContentPage />} />
        <Route path="/conditions/:slug" element={<ContentPage />} />
        <Route path="/about" element={<ContentPage />} />
        <Route path="/faq" element={<ContentPage />} />
        <Route path="/contact" element={<ContentPage />} />
        <Route path="/shipping" element={<ContentPage />} />
        <Route path="/returns" element={<ContentPage />} />
        <Route path="/cancellation" element={<ContentPage />} />
        <Route path="/damaged-items" element={<ContentPage />} />
        <Route path="/stock-restock" element={<ContentPage />} />
        <Route path="/privacy" element={<ContentPage />} />
        <Route path="/terms" element={<ContentPage />} />
        <Route path="/disclaimer" element={<ContentPage />} />
        <Route path="/track" element={<TrackOrderPage />} />
        <Route path="/order-confirmation" element={<OrderConfirmationPage />} />
        <Route path="/account" element={<AccountPage />} />
        <Route path="/account/orders" element={<AccountPage />} />
        <Route path="/account/orders/:number" element={<OrderDetailPage />} />
        <Route path="/preferences" element={<EmailPreferencesPage />} />
        <Route path="/newsletter/confirm" element={<NewsletterConfirmPage />} />
        <Route path="/password-reset" element={<PasswordResetPage />} />
        <Route path="/password-reset-request" element={<PasswordResetRequestPage />} />
        <Route path="*" element={<NotFound />} />
      </Routes>
      <Footer />
      <a
        className="whatsapp"
        href={import.meta.env.VITE_WHATSAPP_URL || "/contact"}
        aria-label="Chat with HealthBridge support"
      >
        <MessageCircle size={20} />
        <span>Need a hand?</span>
      </a>
      <nav className="mobile-bottom">
        <Link to="/">
          <Activity />
          Home
        </Link>
        <Link to="/shop">
          <Search />
          Shop
        </Link>
        <Link to="/finder">
          <Heart />
          Finder
        </Link>
        <Link to="/cart">
          <ShoppingBag />
          Bag
        </Link>
      </nav>
    </>
  );
}
