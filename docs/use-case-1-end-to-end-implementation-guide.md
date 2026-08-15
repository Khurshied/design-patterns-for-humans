# Use Case 1 — End-to-end implementation guide

**AI-powered unified search on WordPress VIP (one repo, many sites)**

This is the document to follow from kickoff to production. Use the others as appendices:

| Document | Use for |
|---|---|
| **This file** | Sequence, owners, VIP multisite steps, cutover |
| `docs/use-case-1-ai-global-search-design-spec.md` | Architecture, grounding rules, NFRs |
| `docs/use-case-1-mvp-implementation-guide.md` | Exact API JSON, ES mapping, LLM prompt, tests, Docker MVP |
| `docs/use-case-1-pluggable-vip-implementation-guide.md` | Plugin slots, registry, add-site runbook |

**Conflict rule:** topology and packaging → pluggable VIP guide. API/ES/LLM contracts → MVP guide. Day-to-day build order → **this file**.

---

## 0. Locked product decisions

1. **Estate:** one WordPress VIP **Git repository**, **multiple sites** (WordPress **multisite** network, mapped domains or paths).
2. **UI:** one **pluggable** search component (block + shortcode + header slot), renderable on **any** network site, including sites added later.
3. **Corpus:** **one Elasticsearch cluster**; every document has `site_id` + `blog_id` + canonical URL.
4. **Query:** from whatever site the user is on, default scope is **all indexed sites**. Clicks go to the **owning site’s URL**.
5. **AI:** hybrid retrieval (BM25 + kNN) then optional **grounded** summary + **catalog** next actions. No chatbot. No invented URLs.
6. **Fallback:** Search API down → current blog `WP_Query` only (do not call it unified). VIP Enterprise Search stays WP-admin / last-resort, not the unified index.
7. **New site:** Network Admin **Add Site** + registry + crawl + enable render. No new repo, plugin, or cluster.

---

## 1. What “end to end” means

A visitor on **any** network domain:

1. Sees the search box (header, block, or shortcode).
2. Types natural language.
3. Browser calls **that domain’s** `/wp-json/unified-search/v1/query`.
4. WordPress (plugin) proxies to the **Search API** with `origin_site_id` + locale.
5. API queries **Elasticsearch** (hybrid).
6. If evidence is strong and LLM is configured: summary + citations + 0–3 catalog actions.
7. UI shows summary, actions, and a result list with **site badges**.
8. User opens a canonical URL (may be another site in the network).

A publisher on any site:

1. Publishes/updates/trashes a public post.
2. Plugin notifies Search API (`blog_id`, `post_id`, permalink, event).
3. API fetches public REST for that site, chunks, embeds, upserts ES.
4. Search on **every** site reflects the change within the freshness SLO (target: &lt; 15 minutes; nightly full repair).

---

## 2. System picture

```mermaid
flowchart TB
  subgraph vip["ONE WordPress VIP repo — multisite"]
    themes["Per-site themes<br/>only place the box"]
    plug["plugins/unified-ai-search<br/>or client-mu-plugins<br/>NETWORK-ACTIVATED"]
    rest["/wp-json/unified-search/v1/*"]
    themes --> plug
    plug --> rest
  end

  subgraph cloud["Search Platform"]
    api["FastAPI Search API"]
    reg["Site registry"]
    act["Action catalog"]
    es["Elasticsearch 8<br/>pages + chunks + dense_vector"]
    emb["Embedding model"]
    llm["Approved LLM"]
    api --> reg
    api --> act
    api --> es
    api --> emb
    api --> llm
  end

  visitor["Visitor on any site"] --> themes
  rest -->|"X-Api-Key, 2.5s timeout"| api
  plug -->|"ingest notify on save_post"| api
```

**Two codebases only**

| Repo | Contents |
|---|---|
| Existing VIP Git repo | Plugin + theme placement of the slot |
| New `search-platform` repo (or `mvp/search-api` to start) | API, ingest, ES mappings, registry, LLM, catalog |

Do not run Elasticsearch or the LLM inside the VIP PHP request.

---

## 3. Teams, access, and prerequisites (complete before coding)

### 3.1 Named owners

| Role | Delivers |
|---|---|
| WP/VIP engineer | Plugin, network activate, theme slots, REST proxy |
| Search/platform engineer | ES, API, ingest, embeddings |
| Content/product | Site labels, action catalog, eval queries, which CPTs are public |
| Security/legal | LLM vendor, logging/PII, disclaimer, high-risk URLs |
| KPI owner | Accepts pilot (two sites) and rollout |

### 3.2 Access checklist

- [ ] Git write on the VIP repo + VIP non-prod deploy
- [ ] Network Admin on non-prod multisite
- [ ] List of sites: `blog_id`, slug, public domain, theme name, locale
- [ ] Cloud account for ES + API (region matches data policy)
- [ ] Approved LLM endpoint (or proceed results-only until key exists)
- [ ] Allowlist: VIP egress to Search API host; Search API ingress from VIP + ingest fetch of public site domains

### 3.3 Content inventory (spreadsheet)

For each network site:

`blog_id | site_id (slug) | domain | index? | render? | public CPTs | exclude rules (noindex, landing chrome)`

Pilot: pick **two** sites (not only the “main” blog).

### 3.4 Eval set (before UI polish)

50+ real questions (search logs, contact centre). Each row: `q`, `must_include_url`, `must_not_rank_first`. You cannot tune hybrid search without this.

---

## 4. Environments

| Env | WordPress | Elasticsearch index prefix | LLM |
|---|---|---|---|
| Local | `wp-env` or VIP local with multisite | `local_` | optional |
| VIP develop / preprod | existing VIP non-prod | `staging_` | staging key / cheaper model |
| VIP production | prod network | `prod_` | prod key, rate limits, logging policy |

Never let staging URLs into `prod_` indexes. Registry `base_url` must match the environment.

---

## 5. Build sequence (do in this order)

Do not start the WordPress UI before retrieval works. Do not call the LLM before retrieval quality is acceptable.

```
0 Inventory + legal
1 Search Platform skeleton + ES
2 Seed/hybrid search (no WP)
3 Site registry
4 Ingest from WP REST
5 WordPress plugin: proxy + flags
6 Pluggable UI on two sites
7 Grounded summary + actions
8 Freshness hooks + nightly repair
9 Hardening, analytics, prod
10 Roll out remaining sites
```

---

## 6. Phase 0 — Inventory and guardrails

**Duration mindset:** this is the go/no-go, not optional.

1. Export `get_sites()`: id, domain, path, public, archived, deleted, spam.
2. Drop archived/spam from scope.
3. Assign stable `site_id` = blog slug (never reuse slugs).
4. Legal: can page text leave VIP region for embeddings/LLM? Query log retention?
5. High-risk URL list (`ai_summary: false`) if needed (legal, fees).
6. Disclaimer copy: *“AI summary is guidance. The official page is the source of truth.”*
7. Write the two-site pilot names in the project brief.

**Exit:** signed site list + vendor/region + two pilot blogs.

---

## 7. Phase 1 — Search Platform and Elasticsearch

Follow `docs/use-case-1-mvp-implementation-guide.md` for file tree, mapping, and Docker.

### 7.1 Stand up

1. Elasticsearch 8.x (Elastic Cloud or Docker). `dense_vector` dims must match the embedder (MVP: 384, `all-MiniLM-L6-v2`; production may switch to a vendor embedding — **then change mapping dims and reindex**).
2. Indexes: `{env}_pages`, `{env}_chunks` (same mapping as MVP, plus `blog_id` keyword).
3. FastAPI app: `/health`, `/search`, `/ingest/seed`, `/ingest/notify`, `/ingest/reindex`, `/sites`.
4. Auth: `X-Api-Key`. One network key for MVP; rotate via env.

### 7.2 Hybrid retrieval (required)

For each query:

1. Embed query.
2. kNN on `chunks.embedding` (filter `locale`, `site_id IN site_scope`).
3. BM25 `multi_match` on `title^3`, `heading^2`, `body`.
4. RRF collapse to **page URL**.
5. Return top 8 pages + best-chunk snippet.

**Exit:** `POST /search` against seed JSON returns the lost-passport page in top 3. Tests in the MVP guide pass.

---

## 8. Phase 2 — Site registry

Registry is how future sites work without code changes.

```json
{
  "site_id": "services",
  "blog_id": 7,
  "site_label": "Services",
  "base_url": "https://services.example.com",
  "locale_default": "en-GB",
  "index_enabled": true,
  "search_enabled": true,
  "content_types": ["page", "post"],
  "render_default": "header"
}
```

- `GET/PUT /sites` (admin auth).
- Default `site_scope` for search = all `search_enabled` ids.
- On ingest notify, reject unknown `site_id` / `blog_id` mismatch.

Seed the registry from the Phase 0 spreadsheet.

**Exit:** two pilot rows; search with `site_scope: ["services"]` only returns that site.

---

## 9. Phase 3 — Ingest live WordPress content

### 9.1 What to pull

For each registry site, public REST:

`{base_url}/wp-json/wp/v2/{type}?status=publish&per_page=100`

Types from `content_types`. Skip `password`, private, `noindex` (Yoast/Rank Math meta if present).

Canonical URL = `link` from REST (must be the **mapped domain**, not network root).

### 9.2 Transform

1. Strip menus, scripts, cookie HTML.
2. Chunk ~500 chars, overlap 80, prefix `title — heading`.
3. Embed each chunk; bulk index pages + chunks.
4. Delete-by-query on `canonical_url` or `post_id`+`site_id` before upsert to avoid orphans.

### 9.3 Full reindex

`POST /ingest/reindex { "site_id": "services" }`

- delete-by-query `site_id`
- paginate REST
- bulk index

Run this for both pilot sites.

### 9.4 Notify path (wire in Phase 5 plugin)

`POST /ingest/notify`

```json
{
  "site_id": "services",
  "blog_id": 7,
  "post_id": 123,
  "url": "https://services.example.com/passport/lost",
  "event": "publish | update | trash"
}
```

`trash` / unpublish → delete from both indexes.

**Exit:** ES document counts ≈ published public URLs for pilot sites. Changing a title in WP and calling notify updates search (can be manual curl until plugin exists).

---

## 10. Phase 4 — WordPress plugin (in the existing VIP repo)

### 10.1 Placement

```
plugins/unified-ai-search/
  unified-ai-search.php
  includes/class-plugin.php
  includes/class-settings-network.php
  includes/class-settings-site.php
  includes/class-rest-proxy.php
  includes/class-ingest-hooks.php
  includes/class-render.php
  assets/search.js
  assets/search.css
  blocks/search-box/
```

Or `client-mu-plugins/unified-ai-search/` if it must load without Activate.

**Network-activate** the plugin.

### 10.2 Network settings (once)

Stored as **network** options or VIP env in `vip-config/vip-config.php`:

```php
define( 'UNIFIED_SEARCH_API_URL', 'https://search-api.internal.example' );
define( 'UNIFIED_SEARCH_API_KEY', getenv( 'UNIFIED_SEARCH_API_KEY' ) );
```

VIP: put secrets in VIP environment variables, not in Git.

### 10.3 Per-site settings (`blog_id`)

Network admin UI **or** `get_blog_option( $blog_id, ... )`:

| Option | Default |
|---|---|
| `unified_search_site_id` | blog slug |
| `unified_search_index` | false until crawl green |
| `unified_search_render` | `off` / `header` / `shortcode_only` |
| `unified_search_label` | blog name |

`origin_site_id` in API calls = `unified_search_site_id` for `get_current_blog_id()`.

### 10.4 REST proxy (critical)

Register on each site (multisite REST is per-site domain):

`GET /wp-json/unified-search/v1/query?q=`

Server-side:

1. `sanitize_text_field( $q )`, reject empty / &gt; 500 chars.
2. `wp_remote_post( UNIFIED_SEARCH_API_URL . '/search', [ 'timeout' => 2.5, 'headers' => [ 'X-Api-Key' => ... ], 'body' => json ] )`.
3. Body includes `q`, `locale` (`get_locale()`), `origin_site_id`, `site_scope: all` (or query flag `this_site=1`).
4. On error: if fallback enabled, `WP_Query` **current blog**, map to the same JSON shape, `mode=fallback_keyword`.
5. Return JSON to the browser.

**JavaScript must only call this WP route**, never ES, never LLM, never the Search API host.

### 10.5 Ingest hooks

On `save_post`, `before_delete_post`, `transition_post_status`:

- If not `unified_search_index` for this blog, return.
- If not a public type in the allowlist, return.
- Skip autosave/revisions.
- POST `/ingest/notify` with permalink from `get_permalink()` (correct blog).
- Fire **after** publish so REST already shows the new body.
- Failures: log; do not block save. Nightly reindex heals.

### 10.6 VIP constraints

- Timeouts on all HTTP.
- No `file_get_contents` of remote files, no `eval`.
- No writing to the filesystem.
- Sanitize/escape output in the UI.
- Plugin review before prod if required by your VIP process.

**Exit:** from a REST client, `GET https://pilot-b.example/wp-json/unified-search/v1/query?q=lost+passport` returns unified hits including pilot A. Browser still unused.

---

## 11. Phase 5 — Pluggable UI on any site

### 11.1 Three render APIs (all required)

1. **Block** `unified-search/search-box` — headers built in the editor, landing pages.
2. **Shortcode** `[unified_ai_search]` — classic/widgets.
3. **PHP slot** `do_action( 'unified_search_box' )` — parent/child themes.

`class-render.php`: if `unified_search_render === 'header'`, hook `wp_body_open` or a theme-agreed hook (document the hook name in the VIP repo README). If `off`, block/shortcode still work so editors can opt in.

### 11.2 Front-end behaviour

- Enqueue CSS/JS only when the box is on the page.
- Loading / grounded / results_only / empty / error / fallback states.
- Citation chips = result URLs only.
- Action buttons: `target=_blank` rel `noopener`.
- Site badge on every hit (`site_label`).
- Disclaimer under the summary.
- Inherit theme fonts; expose `--unified-search-accent` etc. **No per-site JS forks.**

### 11.3 Theme work (each pilot theme)

In that site’s header template (or block theme header template part):

```php
<?php do_action( 'unified_search_box' ); ?>
```

If a site uses a full-site-editing header, insert the block there instead.

**Exit:** box visible on **two** domains; query on B lists A’s URLs with badges; theme CSS only changes colors.

---

## 12. Phase 6 — Summaries and next actions

Do this only after Phase 5 ranking is acceptable on the eval set.

### 12.1 Grounding

- Call LLM only if RRF/evidence threshold met (see MVP guide).
- Prompt verbatim from MVP guide; passages only.
- Strip citations not in the passage URL set; if none left, `mode=results_only`.
- Timeout 8s → results only.
- Respect `ai_summary: false` pages: omit from passage list.

### 12.2 Action catalog

Store `actions.json` (or CMS later) on the platform. Match:

1. `page_urls` ∩ result URLs  
2. else `intent_keys` vs query  
3. max 3; never LLM-invented URLs  

Content team fills real apply/contact/download URLs from the network.

**Exit:** lost-passport query shows summary citing services URL + “Report lost passport” action. LLM key removed → results still work.

---

## 13. Phase 7 — Freshness, repair, and new CPTs

1. Confirm `save_post` notify in preprod (publish, update, trash).
2. Nightly job: reindex each `index_enabled` site (Search Platform cron, not WP-cron for the heavy crawl).
3. Alert if `indexed_count` vs REST count drifts &gt; 5%.
4. New public CPT: add to registry `content_types` + plugin allowlist; reindex that site. No new index.

**Exit:** unpublish on site B disappears from site A search within SLO.

---

## 14. Phase 8 — Analytics, security, production

### 14.1 Analytics

Events (from WP or API): `search_submitted`, `summary_shown`, `citation_clicked`, `action_clicked`, `result_clicked`, `fallback_used`, `origin_site_id`, `result_site_ids`.

KPI: usage **per site**, not only the main domain.

### 14.2 Security

- SSRF: API may fetch only registry `base_url` hosts.
- Rate limit `/search` per IP + `origin_site_id`.
- Redact emails/phones in logs.
- Staging index isolated.
- WAF: WP REST query route public; Search API private (VIP + CI only).

### 14.3 Production cutover

1. Prod ES + API + secrets in VIP prod env.
2. Registry with **prod** domains.
3. Reindex all `index_enabled` sites (off-peak).
4. Plugin already in repo from preprod; set network API URL to prod.
5. Enable render on the two pilot **prod** sites first.
6. Watch error rate, latency p95, LLM cost, fallback rate.
7. Then enable remaining sites via section 16.

**Rollback:** network kill switch or per-site `render=off`. API can set `features.summary=false` globally.

---

## 15. Test matrix (must pass before rollout)

| Test | Where |
|---|---|
| Hybrid ranking eval queries | Platform CI / preprod ES |
| Citation stripping unit tests | Platform |
| Action matcher unit tests | Platform |
| REST proxy 422 on empty q | WP |
| API timeout → fallback shape | WP |
| Query on site B includes site A | Preprod two domains |
| Unpublish drops from index | Preprod |
| Block + shortcode + header slot | Two themes |
| No API keys in `search.js` | Grep / code review |
| New site runbook (section 16) on a dummy blog | Preprod |

---

## 16. Adding a site later (repeatable)

1. Network Admin → Add Site (domain, theme).
2. Set `site_id` (slug), `index=true`, `render=off`.
3. `PUT /sites` registry row; `search_enabled=false`.
4. Confirm `{domain}/wp-json/wp/v2/pages`.
5. `POST /ingest/reindex` for that `site_id`.
6. Search from an old site: new badge appears.
7. Add `do_action( 'unified_search_box' )` to the new theme header **or** use the block.
8. `render=header`, `search_enabled=true`.
9. Smoke both directions.
10. Log `blog_id`, domain, date.

Optional: hook `wp_initialize_site` to create a registry draft so sites are not forgotten.

**Rollback:** `render=off`, `search_enabled=false`; delete-by-query `site_id` if needed.

---

## 17. Definition of done (whole programme)

- [ ] One plugin in the **single VIP repo**, network-activated  
- [ ] Box can render on **any** network site (three placement methods)  
- [ ] One ES cluster; all indexed blogs present  
- [ ] Query from a non-main site returns other sites’ URLs  
- [ ] Grounded summary only with valid citations (or results-only)  
- [ ] Next actions from catalog only  
- [ ] Fallback does not white-screen the header  
- [ ] Two-site prod pilot live + analytics  
- [ ] Section 16 executed once on a third site with **no** platform feature work  
- [ ] Runbooks: reindex, kill switch, key rotation  

---

## 18. Suggested timeline of work packages (technical, not calendar)

| WP | Output |
|---|---|
| WP0 | Inventory, legal, two-site pilot named |
| WP1 | ES + API + seed hybrid search |
| WP2 | Registry + WP REST ingest + reindex |
| WP3 | Plugin proxy + hooks + network/site settings |
| WP4 | UI slots in two themes |
| WP5 | LLM + actions + eval gate |
| WP6 | Prod cutover pilots |
| WP7 | Remaining network sites via runbook |

---

## 19. Prompt to give a coding model

```
Implement Use Case 1 end-to-end using
docs/use-case-1-end-to-end-implementation-guide.md as the build order.

Topology: one WordPress VIP git repo, WordPress multisite, many sites.
Plugin: plugins/unified-ai-search, network-activated, pluggable UI
(block + shortcode + do_action('unified_search_box')).
Search platform: FastAPI + Elasticsearch 8 hybrid BM25+kNN as in
docs/use-case-1-mvp-implementation-guide.md (API, mappings, prompts, tests).
Packaging and onboarding: docs/use-case-1-pluggable-vip-implementation-guide.md.

Do not build a chatbot, GEO, per-site ES clusters, or extra Git repos per site.
Start with platform + seed, then ingest, then plugin, then two-site UI.
```

---

## 20. First week concrete tasks (start here Monday)

1. Dump `get_sites()` into the inventory sheet; pick two pilots.  
2. Scaffold `search-platform` from the MVP guide; `docker compose up`; seed; curl lost-passport.  
3. Scaffold `plugins/unified-ai-search` in the VIP repo (proxy + settings stubs).  
4. Network-activate on **non-prod**; point API URL at the platform.  
5. Reindex two blogs from public REST; curl WP query route on both domains.  
6. Add `do_action( 'unified_search_box' )` to both header templates.  
7. Demo to KPI owner: search on site B, click a site A result.  
8. Only then enable summaries.
