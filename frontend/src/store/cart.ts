import { create } from "zustand";
import { persist, createJSONStorage } from "zustand/middleware";
export type Product = {
  id: string;
  name: string;
  price: number;
  currency?: string;
  category: string;
  image: string;
  description: string;
  badge?: string;
  review_count?: number;
  average_rating?: number | null;
};
type CartState = {
  items: { product: Product; quantity: number }[];
  add: (p: Product) => void;
  syncCatalog: (products: Product[]) => void;
  remove: (id: string) => void;
  quantity: (id: string, n: number) => void;
  clear: () => void;
};
export const useCart = create<CartState>()(
  persist(
    (set) => ({
      items: [],
      add: (p) =>
        set((s) => ({
          items: s.items.some((i) => i.product.id === p.id)
            ? s.items.map((i) =>
                i.product.id === p.id
                  ? { ...i, product: p, quantity: i.quantity + 1 }
                  : i,
              )
            : [...s.items, { product: p, quantity: 1 }],
        })),
      syncCatalog: (products) =>
        set((s) => {
          let changed = false;
          const fresh = new Map(products.map((p) => [p.id, p]));
          const items = s.items.map((i) => {
            const product = fresh.get(i.product.id);
            if (!product) return i;
            if (
              Object.keys(product).every(
                (key) =>
                  product[key as keyof Product] ===
                  i.product[key as keyof Product],
              )
            )
              return i;
            changed = true;
            return { ...i, product };
          });
          return changed ? { items } : s;
        }),
      remove: (id) =>
        set((s) => ({ items: s.items.filter((i) => i.product.id !== id) })),
      quantity: (id, n) =>
        set((s) => ({
          items: s.items.map((i) =>
            i.product.id === id ? { ...i, quantity: Math.max(1, n) } : i,
          ),
        })),
      clear: () => set({ items: [] }),
    }),
    {
      name: "healthbridge-cart",
      storage: createJSONStorage(() => localStorage),
    },
  ),
);
