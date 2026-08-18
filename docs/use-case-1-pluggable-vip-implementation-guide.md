# Implementation guide: pluggable AI search on WordPress VIP

## How to ship one search box on every site in a single VIP repo (and sites added later)

Use this document as the build and onboarding guide. Architecture details and Elasticsearch contracts remain in `docs/use-case-1-ai-global-search-design-spec.md`. Local MVP code shape remains in `docs/use-case-1-mvp-implementation-guide.md`.

**If documents disagree, this guide wins for: where the box renders, how sites are added, and how WordPress VIP is packaged.**

---

## 1. Requirement (locked)

All public sites are **WordPress VIP**, in **one Git repository** that contains **multiple sites** (typical VIP **multisite network**: one deploy, many domains/sites). More sites will be added later **in that same repo/network**, not as new search products.

The AI search experience is a **pluggable, reusable WordPress component**. It must be **renderable on any participating site in the network**, not only a main site. Every instance talks to **one Search Platform** and **one Elasticsearch cluster** (unified index). Visitors search from **the site they are on**. Results may come from **any indexed site**. Clicks open the **canonical URL** on the owning site.

Adding a new site must be an **onboarding task** (create the site in the network, register `site_id`, ingest, enable UI). It must **not** require a new plugin, a new repository, or a new Elasticsearch cluster.

---

## 2. What you are building (three pieces)

```mermaid
flowchart TB
  subgraph vipRepo["One WordPress VIP repository / one deploy"]
    ms["Multisite network"]
    s1["Site A"]
    s2["Site B"]
    s3["Site C"]
    sN["Future site in the same network"]
    plug["Unified Search plugin<br/>once in plugins/ or client-mu-plugins/<br/>network-activated"]
    ms --> s1
    ms --> s2
    ms --> s3
    ms --> sN
    plug --> s1
    plug --> s2
    plug --> s3
    plug --> sN
  end

  subgraph plugin["Plugin jobs"]
    ui["Block / shortcode / header slot"]
    proxy["WP REST proxy"]
    hooks["Publish hooks + export"]
  end

  subgraph platform["Search Platform — one"]
    registry["Site registry"]
    api["Search API"]
    ingest["Ingest workers"]
    es["Elasticsearch<br/>unified BM25 + kNN"]
    llm["Approved LLM"]
    catalog["Action catalog"]
  end

  plug --> plugin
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
| Unified Search **plugin** | **One copy** in the **single VIP repo** | `plugins/unified-ai-search` or `client-mu-plugins/`; **network-activated** |
| **Search Platform** | **One** API + workers | Your cloud, not inside VIP PHP |
| **Elasticsearch** | **One** cluster, many `site_id`s | Same cloud |
| **Site registry** | One row per **network site** (`blog_id` / slug / domain) | Search Platform |

Do **not** stand up Elasticsearch per WordPress site. Do **not** call the LLM from the browser. Do **not** copy page bodies onto a “main” site.

---

## 3. WordPress VIP packaging (single repo, multiple sites)

**Locked topology:** one VIP Git repository, one VIP application, **multiple sites** in that codebase — almost always a **WordPress multisite** network (domain mapping or subdirectories), with per-site themes allowed.

You do **not** vendor the plugin into N repos. You add it **once**. Every current and future site in the network can render it after network activation (and per-site flags).

### 3.1 Where the plugin lives

Put `unified-ai-search` in the existing VIP repo:

- `plugins/unified-ai-search` and **network-activate**, or
- `client-mu-plugins/unified-ai-search` if it must load on all sites without an activate click

Follow [VIP plugin](https://docs.wpvip.com/wordpress-on-vip/plugin-management/) rules: no `eval`, no writing to disk, timeouts on HTTP (`wp_remote_*` / VIP-safe helpers).

**Do not** put LLM or Elasticsearch passwords in a theme or in JavaScript.  
**Do not** fork the plugin per site theme. Themes only **place** the box (header action, block, or shortcode) and may set CSS variables.

### 3.2 Network-level vs per-site config

| Network-level (once, `vip-config` or network admin) | Per site (`blog_id` options / site settings) |
|---|---|
| `UNIFIED_SEARCH_API_URL` | `site_id` — default to blog **slug** or mapped hostname label (`services`, `help`) |
| `UNIFIED_SEARCH_API_KEY` (one network credential is enough) | `index_this_site` (bool) |
| Global kill switch | `render` (`header` / `shortcode_only` / `off`) |
| | `search_enabled` (include in default unified scope) |

`origin_site_id` at query time = `get_site_option` / slug for **`get_current_blog_id()`**. Never hardcode a list of sites in PHP; enumerate with `get_sites()` and keep the Search Platform registry in sync.

### 3.3 How a future site appears

In this topology, a new site is **Add Site** in Network Admin (new domain/path + theme), **not** a new GitHub repository.

The plugin is already in the repo. Onboarding is: registry row + first crawl + turn render on for that `blog_id`.

### 3.4 If the repo is a monorepo but not WP multisite

If “multiple sites” means **several themes in one repo on a single site** (not a network), the box is still one plugin, but `site_id` cannot be `blog_id`. Stop and split content into a real multisite **or** tag documents another way. This guide assumes **real WordPress sites** (URLs/domains), i.e. **multisite**.

### 3.5 Alternate topology (not yours)

Multiple VIP **applications** (one repo per brand) would vendor the same plugin into each app. **That is not this project.** Do not design Composer-per-app packaging unless the estate splits later.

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

- If that site’s `index_this_site` is true, `POST` the Search API `/ingest/notify` with `{ site_id, blog_id, post_id, url, event }`
- Search Platform **fetches** that site’s public REST URL (`https://{mapped-domain}/wp-json/wp/v2/...`) and upserts/deletes in Elasticsearch
- Nightly repair: either crawl each site’s sitemap **or** call a network export route that `switch_to_blog`s (plugin implements `GET /wp-json/unified-search/v1/export` for the current site; platform loops registry `base_url`s)

Hooks already run in the **current blog context** on multisite — you do not install a second plugin. `home_url()` / `get_permalink()` must be the **mapped domain** for that site (canonical URLs in ES).

Public REST must be available for the types you index (pages, posts, selected CPTs). `noindex` / `private` / `draft` must not be indexed.

---

## 5. Search Platform: site registry (required for future sites)

Do **not** hardcode hostnames in the plugin. Keep a registry the API loads on ingest and search.

Example record:

```json
{
  "site_id": "services",
  "blog_id": 7,
  "site_label": "Services",
  "base_url": "https://services.example.com",
  "locale_default": "en-GB",
  "rest_namespace": "wp/v2",
  "index_enabled": true,
  "search_enabled": true,
  "content_types": ["page", "post", "faq"],
  "added_at": "2026-08-15"
}
```

- `index_enabled`: ingest from this site  
- `search_enabled`: include in default `site_scope=all`  
- You can index a site before turning the **box** on, or render the box before that site’s content is fully in the index (results will simply omit it)

**Adding a site tomorrow = Network Admin “Add Site” + registry row + first crawl + enable render.** No new Git repo, no ES cluster, no new LLM app, no plugin fork.

---

## 6. Implementation sequence

### Phase A — Platform (once)

1. Elasticsearch cluster (BM25 + `dense_vector` chunks), as in the design spec.
2. Search API: `/search`, `/ingest/notify`, `/ingest/seed` (dev), `/sites` (registry CRUD, admin-auth).
3. Hybrid retrieval, grounded summary, action catalog.
4. Registry-driven `site_scope=all` (union of `search_enabled` sites).
5. Auth: one network API key is enough; optional per-site keys later.

### Phase B — Plugin (once, in the existing VIP repo)

1. Add plugin to `plugins/` or `client-mu-plugins/`: block + shortcode + header slot + REST proxy + publish hooks.
2. Network-activate. Per-site flags for index/render.
3. VIP-safe HTTP, sanitise `q`, no secrets in JS.
4. Fallback: if Search API fails, `WP_Query` **on the current blog only**.
5. Optional: on `wp_initialize_site`, auto-create a registry draft (`search_enabled=false`) so new sites are not forgotten.

### Phase C — Pilot two network sites (prove pluggable)

1. Enable index + render on **Site A** and **Site B** (two blogs in the same repo), not only the main site.
2. Register both (`blog_id` + slug + `base_url`); ingest both.
3. Show the box on **both** headers (shared action or each theme’s header).
4. From Site B, query “lost passport” and confirm hits from A and B with site badges.
5. Unpublish a page on B; confirm it drops from search on A.

**Pilot exit:** one plugin in one repo, two sites, one index, box visible on both.

### Phase D — Roll out and future sites

Use section 7. No new development unless the site introduces a new public content type.

---

## 7. Onboarding runbook (every new site in the same repo)

Copy this checklist. This is **network operations**, not a new repo.

1. **Create the site** in Network Admin (domain/path, theme, HTTPS). Deploy is already the same VIP app.
2. **Allocate `site_id`** — stable slug, never reuse; store with `blog_id`.
3. **Add registry row** (`index_enabled=true`, `search_enabled=false` until crawl is green).
4. **Per-site flags:** `index_this_site=true`, `render=off`. Network API URL/key already set.
5. **Confirm** `https://{new-domain}/wp-json/wp/v2/pages` returns published pages.
6. **First crawl** `POST /ingest/reindex { "site_id": "…" }`; document count ≈ public URLs.
7. **Spot-check** from an existing site: new pages appear with the new badge.
8. **Turn on UI** for that site (`render=header` and/or block in that site’s header template).
9. **`search_enabled=true`** so default unified scope includes it.
10. **Smoke test** from the new site and from an old site (both directions).
11. **Record** `site_id`, `blog_id`, domain, theme, date.

**Rollback:** `render=off` and/or `search_enabled=false`. Plugin stays network-active. Drop content: `index_enabled=false` + delete-by-query `site_id`.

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
- Rotate the **network** API key in VIP config (all sites pick it up on next deploy/cache).
- Rate-limit `/search` per `origin_site_id` + IP.
- Do not index password posts, private CPTs, or non-production URLs (`wp_get_environment_type()`).
- Staging: index prefix `staging_` so prod search never shows staging URLs.
- Plugin updates: one PR on the **single VIP repo**; all sites receive it on that deploy.

---

## 11. Analytics (same events on every site)

Every query event includes `origin_site_id`, `site_scope`, `q_hash` or redacted `q`, `mode`, `result_site_ids`.

That is how you prove the widget is used **across** properties, not only on one homepage.

---

## 12. What “done” means for this requirement

| Criterion | Pass |
|---|---|
| One plugin in **one VIP repo** | Network-activated; no per-site PHP/JS forks |
| Renderable on any **network site** | Block, shortcode, header slot work on a second blog |
| Unified corpus | Query from site B returns site A URLs |
| Future site | Network Admin add site + section 7; **no new repo** |
| Kill switches | UI off, index off, API fallback independently |
| Secrets | No LLM/ES keys in theme or client JS |

---

## 13. Suggested ownership

| Work | Owner |
|---|---|
| Plugin in the VIP repo + network activate | WordPress / VIP engineering |
| Search Platform + Elasticsearch + registry | Search / platform engineering |
| Registry rows, labels, action catalog | Content / product |
| Each new **network site** | Site owner + platform (section 7) |
| Legal disclaimer / logging | Legal + security |

---

## 14. Prompt for a coding model (optional)

```
Implement pluggable WordPress VIP unified AI search as specified in
docs/use-case-1-pluggable-vip-implementation-guide.md.

Constraints:
- WordPress VIP: ONE git repository, MULTIPLE sites (multisite network).
- One plugin in that repo, network-activated (block + shortcode + header slot).
- origin_site_id from get_current_blog_id() / site slug.
- Browser calls only that site’s WP REST; WP proxies to one Search API.
- One Elasticsearch cluster; documents keyed by site_id (+ blog_id).
- New sites: Add Site in Network Admin + registry + crawl; no new repo.
- Follow docs/use-case-1-mvp-implementation-guide.md for API, ES mapping,
  grounding, and actions, except: UI is not main-site-only.

Do not build a chatbot. Do not create one search cluster per site.
Do not vendor the plugin into multiple GitHub repos.
```
