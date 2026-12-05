# Policy and support content

Policy and support drafts are stored in `policy_content`; fields include a
unique slug, title, body, published state, reviewer name, and timestamps. The
seed command creates editable drafts for privacy, terms, shipping,
returns/refunds, cancellation, damaged items, stock/restock, medical disclaimer,
FAQ, contact/support, and About. Seed never overwrites merchant edits.

## API

- `GET /api/v1/content/policies` returns the available policy/support pages.
- `GET /api/v1/content/policies/{slug}` returns a page, its published state,
  reviewer, body, and last update.
- `GET /api/v1/admin/policies` lists draft and published rows for authorized
  admin/manager users.
- `POST /api/v1/admin/policies` creates a page; `PATCH
  /api/v1/admin/policies/{slug}` updates it; `DELETE
  /api/v1/admin/policies/{slug}` unpublishes it without deleting the draft.

The admin content workspace includes a policy/support section. The backend
rejects publishing while uppercase bracket placeholders remain or the
merchant reviewer field is blank. This gate ensures the draft is completed and
reviewed; it does not replace qualified legal or regulatory review.

## Storefront routes

The existing `/privacy`, `/terms`, `/shipping`, `/returns`, `/disclaimer`,
`/faq`, `/contact`, and `/about` routes now render content from the policy API.
Additional `/cancellation`, `/damaged-items`, and `/stock-restock` routes cover
the supporting policies. Drafts are clearly labeled as incomplete and not
final. They should remain unpublished until all merchant facts are supplied.

The medical disclaimer remains visible on product details, condition pages,
the product finder, educational article pages, and the education index. Policy
content itself must not add unsubstantiated product or disease-treatment
claims.

See [Merchant facts and compliance checklist](MERCHANT-FACT-CHECKLIST.md) for
founder inputs and launch review gates.
