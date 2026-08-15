# Implementation guide: pluggable AI search on WordPress VIP

## How to ship one search box on every current and future VIP site

Use this document as the build and onboarding guide. Architecture details and Elasticsearch contracts remain in `docs/use-case-1-ai-global-search-design-spec.md`. Local MVP code shape remains in `docs/use-case-1-mvp-implementation-guide.md`.

**If documents disagree, this guide wins for: where the box renders, how sites are added, and how WordPress VIP is packaged.**

---

## 1. Requirement (locked)

All public sites are **WordPress VIP**. More VIP sites will be added later.

The AI search experience is a **pluggable, reusable WordPress component**. It must be **renderable on any participating VIP site**, not only a main site. Every instance talks to **one Search Platform** and **one Elasticsearch cluster** (unified index). Visitors search from **the site they are on**. Results may come from **any indexed site**. Clicks open the **canonical URL** on the owning site.

Adding a new VIP site must be an **onboarding task** (install plugin, register site, ingest, enable UI). It must **not** require a new search product or a fork of the plugin.

---

## 2. What you are building (three pieces)

```mermaid
flowchart TB
  subgraph vipApps["WordPress VIP applications — N today, N+1 tomorrow"]
    p1["Site A<br/>same plugin"]
    p2["Site B<br/>same plugin"]
    p3["Site C<br/>same plugin"]
    pN["Future site<br/>same plugin"]
  end

  subgraph plugin["Unified Search plugin — one codebase"]
    ui["Block / shortcode / header slot"]
    proxy["WP REST proxy"]
    hooks["Publish webhooks + REST export"]
  end

  subgraph platform["Search Platform — one"]
    registry["Site registry"]
    api["Search API"]
    ingest["Ingest workers"]
    es["Elasticsearch<br/>unified BM25 + kNN"]
    llm["Approved LLM"]
    catalog["Action catalog"]
  end

  p1 --> plugin
  p2 --> plugin
  p3 --> plugin
  pN --> plugin
  proxy --> api
  hooks --> ingest
  ingest --> registry
  ingest --> es
  api --> es
  api --> llm
  api --> catalog
```

| Piece | Count | Lives where |
|---|---|---|
| Unified Search **plugin** | **One codebase**, installed on **every** participating site | Each VIP app repo (vendored), not rewritten per site |
| **Search Platform** | **One** API + workers | Your cloud, not inside VIP PHP |
| **Elasticsearch** | **One** cluster, many `site_id`s | Same cloud |
| **Site registry** | One list of indexed sites | Search Platform config/DB |

Do **not** stand up Elasticsearch per WordPress site. Do **not** call the LLM from the browser. Do **not** copy page bodies onto a “main” site.

---

## 3. WordPress VIP packaging (do this first)

VIP applications are usually **separate Git repos** (one app per site or brand), deployed by VIP. You will not get a working multi-site widget by pasting different JS into each theme.

### 3.1 Canonical plugin repository

Create **one** private repo, for example `unified-ai-search` (the plugin only).

Every VIP app **vendors the same plugin**. Pick one method and stick to it:

| Method | When to use |
|---|---|
| **Composer VCS package** (preferred) | VIP apps already use Composer. Require `your-org/unified-ai-search` at a version tag. |
| **Git submodule** | No Composer. Submodule at `plugins/unified-ai-search`. |
| **Subtree / copy on release** | Last resort. Still ship from tags, never hand-edit per site. |

VIP note: third-party and custom plugins live in the app’s `plugins/` (or `client-mu-plugins/` if you must auto-activate). Follow [VIP plugin review](https://docs.wpvip.com/wordpress-on-vip/plugin-management/) rules: no `eval`, no writing to disk, no unbounded HTTP, use `vip_safe_wp_remote_get` / `wp_remote_*` with timeouts.

**Do not** put LLM or Elasticsearch passwords in the theme or in JavaScript.

### 3.2 What is global vs per-site

| Global (same on all sites) | Per-site (wp-config, VIP env vars, or wp-admin settings) |
|---|---|
| Plugin PHP/JS/CSS | `UNIFIED_SEARCH_API_URL` |
| Result UI, summary, actions | `UNIFIED_SEARCH_API_KEY` (application password / site credential) |
| Query contract | `UNIFIED_SEARCH_SITE_ID` (stable slug: `main`, `services`, `help`) |
| | `UNIFIED_SEARCH_ENABLED` (kill switch) |
| | `UNIFIED_SEARCH_INDEX_THIS_SITE` (this site is a **source** for ingest) |
| | `UNIFIED_SEARCH_RENDER` (`header`, `shortcode_only`, `off`) |
| | Webhook secret for publish events |

VIP environment variables / `vip-config/vip-config.php` are the right place for URL, key, and `site_id`. wp-admin settings are acceptable for render mode if restricted to admins.

### 3.3 Multisite vs many VIP apps

- **Many VIP apps (typical):** install the plugin in **each** app; registry has one row per app/`site_id`.
- **One VIP multisite network:** install once, network-activate; `site_id` = blog_id or site slug; still one Elasticsearch cluster.

This guide assumes **many VIP apps**, which is the harder (and more common) case. Multisite is a subset.

---

## 4. Plugin capabilities (one plugin, two jobs)

The plugin is both **search UI** and **content source**.

### 4.1 Render anywhere

Provide **all three** so themes and editors are not blocked:

1. **Gutenberg block** `unified-search/search-box` — insert in headers, landing pages, search templates.
2. **Shortcode** `[unified_ai_search]` — legacy templates, page builders.
3. **Header slot** — `add_action( 'wp_body_open', ... )` or a filter `unified_search_render_in_header` so a theme can call `do_action( 'unified_search_box' )` without forking JS.

Default on a newly onboarded site: **header slot on** if `UNIFIED_SEARCH_RENDER=header`, else shortcode/block only.

The browser **only** calls **that site’s** WordPress REST:

`GET https://{current-host}/wp-json/unified-search/v1/query?q=`

WordPress server-side proxies to the Search API (timeout ~2.5s). JavaScript never sees the platform API key.

### 4.2 Origin site vs search scope

Each request sends:

- `origin_site_id` — the site **where the box was rendered** (analytics + “you are on Services”)
- `site_scope` — which indexed sites to search; default **`all` registered sites**, not “this site only”

Optional UI toggle: “This site only” sets `site_scope=[origin_site_id]`. Default for the KPI is **unified / all**.

### 4.3 Index this site (ingest)

On `save_post`, `deleted_post`, `transition_post_status` (public types only):

- If `UNIFIED_SEARCH_INDEX_THIS_SITE` is true, `POST` the Search API `/ingest/notify` with `{ site_id, post_id, url, event }`
- Search Platform **fetches** the public REST URL (`/wp-json/wp/v2/...`) and upserts/deletes in Elasticsearch
- Nightly: Platform crawls each registry sitemap for repair

Public REST must be available for the types you index (pages, posts, selected CPTs). `noindex` / `private` / `draft` must not be indexed.

---

## 5. Search Platform: site registry (required for future sites)

Do **not** hardcode hostnames in the plugin. Keep a registry the API loads on ingest and search.

Example record:

```json
{
  "site_id": "services",
  "site_label": "Services",
  "base_url": "https://services.example.com",
  "locale_default": "en-GB",
  "rest_namespace": "wp/v2",
  "index_enabled": true,
  "search_enabled": true,
  "content_types": ["page", "post", "faq"],
  "webhook_secret_id": "…",
  "added_at": "2026-08-15"
}
```

- `index_enabled`: ingest from this site  
- `search_enabled`: include in default `site_scope=all`  
- You can index a site before turning the **box** on, or render the box before that site’s content is fully in the index (results will simply omit it)

**Adding a site tomorrow = a new registry row + plugin install + first crawl.** No ES cluster, no new LLM app, no plugin fork.

---

## 6. Implementation sequence

### Phase A — Platform (once)

1. Elasticsearch cluster (BM25 + `dense_vector` chunks), as in the design spec.
2. Search API: `/search`, `/ingest/notify`, `/ingest/seed` (dev), `/sites` (registry CRUD, admin-auth).
3. Hybrid retrieval, grounded summary, action catalog.
4. Registry-driven `site_scope=all` (union of `search_enabled` sites).
5. Auth: per-site API keys mapped to `site_id` (a site cannot change another site’s registry row).

### Phase B — Plugin (once)

1. Canonical plugin repo: block + shortcode + header slot + REST proxy + publish hooks.
2. VIP-safe HTTP, sanitise `q`, feature flags, no secrets in JS.
3. Fallback: if Search API fails, `WP_Query` **on the current site only** (honest fallback; do not pretend it is unified).
4. Version the plugin (`0.1.0`, `0.2.0`). VIP apps pin a version.

### Phase C — Pilot two sites (prove pluggable)

1. Install plugin on **Site A** and **Site B** (not only “main”).
2. Register both in the registry; ingest both.
3. Render the box on **both** headers.
4. From Site B, query “lost passport” and confirm hits from A and B with site badges.
5. Unpublish a page on B; confirm it drops from search on A.

**Pilot exit:** same plugin, two VIP apps, one index, box visible on both.

### Phase D — Roll out and future sites

Use the onboarding runbook in section 7 for each additional VIP app. No new development unless the site has a new content type.

---

## 7. Onboarding runbook (every new VIP site)

Copy this checklist. Time-box it as operations, not a project.

1. **Allocate `site_id`** — stable slug, never reuse (`brand-uk`, `careers`, …).
2. **Add registry row** on Search Platform (`index_enabled=true`, `search_enabled=false` until crawl is green).
3. **Vendor plugin** into the new VIP app at the approved version (Composer/submodule).
4. **Set VIP env:** API URL, site key, `site_id`, `INDEX_THIS_SITE=true`, `RENDER=off`.
5. **Deploy** to VIP non-prod; confirm `/wp-json/wp/v2/pages` is publicly readable for published content.
6. **Trigger first crawl** (`POST /ingest/reindex {site_id}`) on the platform; wait until document count ≈ public URL count.
7. **Spot-check** search from an already-live site: new site’s pages appear with the new badge.
8. **Turn on UI:** `RENDER=header` (or place the block in the header template) on prod.
9. **Set `search_enabled=true`** so default unified scope includes it.
10. **Smoke test** from the new site and from an old site (both directions).
11. **Record** in the site list (wiki/CMDB): `site_id`, VIP app name, plugin version, date.

**Rollback:** `RENDER=off` and/or `search_enabled=false`. Leave the plugin installed. To drop content: `index_enabled=false` + delete-by-query `site_id`.

---

## 8. Theme and IA rules (so “any site” actually works)

- Do **not** rebuild the search UI in each theme. Themes may **place** the slot; they may override CSS variables (colors, width), not markup/JS.
- Provide CSS custom properties: `--unified-search-accent`, `--unified-search-bg`, font inherit from theme.
- Header: reserve a consistent place (utility bar or primary nav). If a site has no global header, editors use the block.
- Results page: optional route `?unified-search=1` or `/search/` template that only prints the block. If a site has no `/search/`, the overlay/dropdown on the header is enough for MVP.
- Locale: send `get_locale()` as `locale`. Index field `locale` must be set at ingest. Until you have a language strategy, search `locale` of the origin site **or** all locales — pick one default (`origin locale`) and document it.

---

## 9. Elasticsearch and ingest (multi-site, future-proof)

- Every chunk/page document has `site_id`, `site_label`, `canonical_url`.
- Filters: `site_id IN site_scope`. Default `site_scope` = all `search_enabled` registry ids.
- Reindex one site without touching others: delete-by-query + crawl that `site_id`.
- Mapping stays generic (`content_type` keyword). New CPTs = registry `content_types` + ingest mapping, not a new index per site.
- One cluster unless you later split by compliance region (that is an ops decision, not a plugin change).

VIP Enterprise Search stays **per-site fallback / WP admin**. It is not the unified index.

---

## 10. Security and VIP operations

- Platform allows only registered `base_url` hosts for ingest fetch (SSRF).
- Rotate per-site API keys without redeploying other sites.
- Rate-limit `/search` per `origin_site_id` + IP.
- Do not index password posts, private CPTs, or non-production VIP env URLs (guard with `wp_get_environment_type() === 'production'` on hooks, or separate registry rows for staging).
- Staging: separate Elasticsearch index prefix `staging_` so prod search never shows staging URLs.
- Plugin updates: bump version in the canonical repo, then raise the pin on each VIP app (can be batched).

---

## 11. Analytics (same events on every site)

Every query event includes `origin_site_id`, `site_scope`, `q_hash` or redacted `q`, `mode`, `result_site_ids`.

That is how you prove the widget is used **across** properties, not only on one homepage.

---

## 12. What “done” means for this requirement

| Criterion | Pass |
|---|---|
| One plugin codebase | No per-site forks of JS/PHP |
| Renderable anywhere | Block, shortcode, and header slot work on a second VIP app |
| Unified corpus | Query from site B returns site A URLs |
| Future site | Completing section 7 adds a site with **no** Search API feature work |
| Kill switches | UI off, index off, and API fallback independently |
| Secrets | No LLM/ES keys in theme or client JS |

---

## 13. Suggested ownership

| Work | Owner |
|---|---|
| Canonical plugin + VIP pins | WordPress / VIP engineering |
| Search Platform + Elasticsearch + registry | Search / platform engineering |
| Registry rows, labels, action catalog | Content / product |
| Each new VIP app onboarding | Site’s WP owner + platform (checklist) |
| Legal disclaimer / logging | Legal + security |

---

## 14. Prompt for a coding model (optional)

```
Implement pluggable WordPress VIP unified AI search as specified in
docs/use-case-1-pluggable-vip-implementation-guide.md.

Constraints:
- One plugin, installable on any VIP site (block + shortcode + header slot).
- Browser calls only that site’s WP REST; WP proxies to one Search API.
- One Elasticsearch cluster; documents keyed by site_id.
- Site registry so new VIP sites are onboarded without forking the plugin.
- Follow docs/use-case-1-mvp-implementation-guide.md for API, ES mapping,
  grounding, and actions, except: the UI is not main-site-only.

Do not build a chatbot. Do not create one search cluster per WordPress site.
```
