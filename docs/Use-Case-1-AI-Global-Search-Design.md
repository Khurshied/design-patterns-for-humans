<!--
CLAUDE / DOCX CONVERSION PROMPT
Copy everything below this comment (or this whole file) into Claude and say:

Convert this markdown into a professional Microsoft Word .docx design specification.
- Title page: KPI AI Use Case 1
- Headings as Word Heading 1 / Heading 2
- Tables as Word tables with a dark navy header row and white header text
- Code/JSON in Consolas, light grey background
- Footer on every page: Use Case 1 — AI-Powered Global Website Search | Confidential | Design specification
- Body font Calibri 11, heading colour navy
- Keep all sections, tables, JSON, and the ASCII chat layout exactly
- Do not summarise or omit pipelines, Elasticsearch, embeddings, or the pluggable chat screen
- Output/download file name: Use-Case-1-AI-Global-Search-Design.docx
-->

# KPI AI Use Case 1 · Design specification

# AI-Powered Global Website Search

**Unified Elasticsearch, embeddings, data pipelines, and a globally pluggable chat search interface**

WordPress VIP · Single repository, multiple sites (multisite network) · One search platform · One Elasticsearch cluster

**Status:** Design for implementation  
**Audience:** Engineering, content, architecture, KPI owners  
**Version:** 1.0

---

## 1. Purpose and locked decisions

This document specifies how visitors on any public WordPress VIP site in the network can search across all participating sites using natural language, receive relevant results, a grounded summary, and suggested next actions, through a chat-style search panel that can be plugged into any site or page.

### Locked decisions

- **Estate:** one WordPress VIP Git repository containing multiple sites (WordPress **multisite**). New sites are added in the same network, not as new repositories.
- **Search is unified:** one Elasticsearch cluster holds content from all indexed sites. Each document is tagged with `site_id`, `blog_id`, and canonical URL.
- **Visitor UI:** a **globally pluggable chat search screen** (panel / overlay / block). It is not a classic keyword-only box and not an unbounded multi-turn chatbot with tools and memory.
- The chat UI can be rendered on **any** network site (header, block, shortcode, theme slot, or floating launcher). Themes only **place** the component; they do not fork the JavaScript.
- Clicks always open the **owning site’s canonical URL**. Page bodies are not copied onto a hub site.
- AI summaries are **grounded** in retrieved passages only. Next actions come from a **controlled catalog**, never invented URLs.
- WordPress remains the content system of record. Elasticsearch, embeddings, and the LLM run in a **Search Platform beside VIP** — not inside the PHP request.

---

## 2. Scope

### 2.1 In scope

| Capability | Description |
|---|---|
| Unified hybrid search | Keyword (BM25) plus semantic (kNN on embeddings) across all indexed network sites. |
| Chat search screen | Pluggable conversational UI: query, grounded answer, citations, next actions, result list. |
| Global embed | Same component on any site: Gutenberg block, shortcode, header slot, optional floating launcher. |
| Data pipelines | Publish-time notify, full reindex, nightly repair, delete on unpublish/trash. |
| Elasticsearch | Primary retrieval engine: pages index + chunks index with `dense_vector`. |
| Embeddings | Chunk and query vectors in Elasticsearch; same model at ingest and query time. |
| Grounded generation | Optional LLM summary with citations; suppressed when evidence is weak. |
| Next actions | 0–3 catalog actions (apply, download, contact, book, read) mapped to real URLs. |

### 2.2 Out of scope

- Use Case 2 (GEO / AI crawler visibility), except that cleaner content helps this index.
- Authenticated portal data, case status, payments, or other live transactional systems.
- PDF ingest in the first slice (optional later).
- Training or fine-tuning a custom foundation model.
- A free-form website chatbot that answers from general knowledge or holds session memory.
- One Elasticsearch cluster (or plugin fork) per WordPress site.

---

## 3. Architecture overview

There are exactly two software surfaces:

1. A **network-activated plugin** in the existing VIP repository.
2. A **Search Platform** (API, ingest workers, Elasticsearch, embeddings, optional LLM).

The browser never holds Elasticsearch or LLM credentials. On every site, JavaScript talks only to that site’s WordPress REST proxy.

### Logical flow

```
Visitor on ANY network site
  → Pluggable chat search screen (block / shortcode / header / launcher)
  → WordPress REST  GET/POST  /wp-json/unified-search/v1/query
  → Search Connector plugin (API key, timeout 2.5s, feature flags)
  → Search API
       → Embed query
       → Elasticsearch hybrid (BM25 + kNN) filtered by site_scope + locale
       → Optional grounded LLM summary + citation check
       → Action catalog matcher
  → Chat screen renders summary, citations, actions, ranked results with site badges
  → User opens canonical URL on the owning site
```

### Component map

| Layer | Component | Where it lives |
|---|---|---|
| Presentation | Chat search screen (pluggable) | VIP plugin assets; rendered on any site |
| WordPress | REST proxy, settings, ingest hooks | `plugins/unified-ai-search` (network-activated) |
| WordPress | Per-site themes | Place the slot only; no search JS forks |
| Platform | Search API | Cloud (FastAPI or equivalent) |
| Platform | Ingest / embed workers | Same cloud |
| Platform | Site registry + action catalog | Platform config / datastore |
| Data | Elasticsearch 8+ (pages + chunks) | Elastic Cloud or approved cluster |
| AI | Embedding model | Local model or approved embedding API |
| AI | Chat/completions LLM | Approved vendor; optional for results-only mode |
| Fallback | `WP_Query` on current blog | Plugin, if Search API is down |

---

## 4. Data pipelines

All content movement is pipeline-based. WordPress does **not** write to Elasticsearch directly. The Search Platform is the only writer to the cluster. Pipelines are idempotent and keyed by `site_id` + `canonical_url` (and `chunk_id` for passages).

### 4.1 Pipeline A — Full crawl / reindex (bootstrap and repair)

Used for first load of a site, nightly repair, and after mapping or embedding-model changes (full reindex required if vector dimensions change).

- **Trigger:** `POST /ingest/reindex { "site_id": "…" }` or scheduled nightly job per `index_enabled` site.
- Read site registry: `base_url`, `content_types`, `locale_default`, `blog_id`.
- Fetch public WordPress REST for that mapped domain: `/wp-json/wp/v2/{type}?status=publish` (paginated).
- Filter out drafts, private, password, noindex, and disallowed CPTs.
- Clean HTML (strip chrome, scripts, cookie banners); keep title, headings, body, excerpt.
- Upsert one page document; split body into chunks; embed each chunk; bulk index.
- Reindex of one site: delete-by-query on that `site_id`, then reload — other sites in the cluster are untouched.

| Stage | Input | Output |
|---|---|---|
| Discover | Registry row | REST endpoints for one site |
| Extract | WP REST JSON | Raw title, HTML, link, modified |
| Transform | HTML | Plain text, headings, locale, content_type |
| Chunk | Page text | Overlapping passages (~500 chars, 80 overlap) |
| Embed | Chunk text | `dense_vector` (same dims as mapping) |
| Load | Page + chunk docs | Elasticsearch pages + chunks indexes |

### 4.2 Pipeline B — Incremental publish (near-real-time)

Keeps the unified index fresh when editors publish on any site in the network. WordPress hooks already run in the **current blog** context on multisite.

- Triggers: `save_post`, `transition_post_status`, `before_delete_post` (skip autosave and revisions).
- If that blog has `index_this_site` enabled, the plugin POSTs `/ingest/notify` with `site_id`, `blog_id`, `post_id`, canonical URL, and event (`publish` \| `update` \| `trash`).
- The platform fetches that URL’s public REST representation (SSRF-safe: only registry `base_url` hosts), then upserts or deletes in both indexes.
- Notify failure must **not** block the editor save. Nightly Pipeline A heals drift.

*Freshness target: publish-to-searchable under 15 minutes on the notify path.*

### 4.3 Pipeline C — Query-time retrieval and generation

- Chat screen sends the user utterance to the **current site’s** WP REST proxy.
- Proxy forwards `q`, `locale`, `origin_site_id`, and `site_scope` (default: all `search_enabled` sites).
- Search API embeds the query with the **same embedding model** used at ingest.
- Elasticsearch runs BM25 and kNN (or two queries fused with Reciprocal Rank Fusion).
- Hits collapse to canonical URL; top pages become the result list and the LLM passage set.
- If evidence is strong: LLM produces a short summary using **only** those passages; citations are validated against passage URLs; invalid URLs are stripped; if none remain, **no summary** is shown.
- Action matcher attaches 0–3 catalog actions from retrieved URLs and intent keys.
- Response modes: `grounded` \| `results_only` \| `fallback_keyword` \| `empty` \| `error`.

### 4.4 Pipeline D — Delete, unpublish, and site offboarding

- `trash` / unpublish / private: delete-by-query on `site_id` + `post_id` (pages and chunks).
- Turn `search_enabled` off: site remains in ES but drops out of default `site_scope`.
- Offboard: `index_enabled` false + delete-by-query `site_id`; chat UI can stay or set `render=off`.

### 4.5 Data contracts (pipeline payloads)

**Notify (WordPress → platform)**

```json
{
  "site_id": "services",
  "blog_id": 7,
  "post_id": 123,
  "url": "https://services.example.com/passport/lost",
  "event": "publish"
}
```

**Indexed chunk (platform → Elasticsearch)**

```json
{
  "chunk_id": "services:a1b2c3d4:0",
  "site_id": "services",
  "blog_id": 7,
  "site_label": "Services",
  "canonical_url": "https://services.example.com/passport/lost",
  "content_type": "page",
  "locale": "en-GB",
  "title": "Lost or stolen passport",
  "heading": "What to do",
  "body": "If your passport is lost or stolen...",
  "embedding": [0.12, 0.04]
}
```

(`embedding` is a full vector; 384 dimensions in the MVP mapping.)

---

## 5. Elasticsearch usage

Elasticsearch is the **primary retrieval engine** for Use Case 1.

VIP Enterprise Search (also Elasticsearch, but **per WordPress site**) is **not** the unified index. It remains available for WP admin / last-resort fallback. Do **not** federate per-site VIP ES from the browser.

### 5.1 Cluster and indexes

| Index | Grain | Role |
|---|---|---|
| `{env}_pages` | One document per canonical URL | Listing, filters, site facets, keyword fallback at page level |
| `{env}_chunks` | One document per passage | Hybrid retrieval: BM25 on text + kNN on embedding |

Environment prefixes (`local_`, `staging_`, `prod_`) prevent staging URLs from appearing in production search. Replica and shard counts follow Elastic Cloud sizing; local MVP uses 1 shard and 0 replicas.

### 5.2 Mapping essentials (chunks)

- `site_id`, `blog_id`, `content_type`, `locale`, `canonical_url`: **keyword** (filters and collapse).
- `title`, `heading`, `body`: **text** (BM25). Boost `title^3`, `heading^2` at query time.
- `embedding`: **dense_vector**, `index: true`, cosine similarity. `dims` must match the embedding model (MVP: **384** for `all-MiniLM-L6-v2`). Changing the model requires a new mapping and a full Pipeline A reindex.

### 5.3 Query strategy (hybrid)

Natural-language questions fail on keyword-only search. Official names, form numbers, and acronyms fail on vector-only search. Elasticsearch therefore always runs both:

- **Lexical:** `multi_match` BM25 on title, heading, body, filtered by locale and `site_id` list.
- **Semantic:** kNN on `embedding` (`k≈20`, `num_candidates≈50`) with the same filters.
- **Fusion:** Reciprocal Rank Fusion in the API (or ES RRF retriever on 8.x+), collapse to URL.
- Optional rerank of the top N if eval shows a gain.

`site_scope` default is all registry sites with `search_enabled=true`. The chat UI may pass `this_site=1` to restrict to `origin_site_id`. `origin_site_id` is always recorded for analytics even when scope is global.

### 5.4 Operations

- Reindex one site without touching others (delete-by-query `site_id` + Pipeline A).
- New public CPT: add to registry `content_types` and plugin allowlist, then reindex that site.
- Do **not** create a new Elasticsearch cluster per WordPress site.
- Monitor: indexing lag, query p95, kNN errors, disk, and document-count drift versus WP REST.

---

## 6. Embeddings

Embeddings turn pages and user questions into vectors so Elasticsearch can retrieve by meaning (for example “I lost my passport and need to travel” matching “Lost or stolen passport”). They do **not** replace BM25; they sit beside it in the same cluster.

### 6.1 What is embedded

- **At ingest:** each chunk, prefixed with `{title} — {heading}: {passage}` so context is in the vector.
- **At query time:** the raw user utterance from the chat screen (after trim / length cap).
- The **same model** and the **same dimension** must be used on both paths.

### 6.2 Model choice

| Phase | Model | Notes |
|---|---|---|
| MVP / local | sentence-transformers `all-MiniLM-L6-v2` (384-d) | Runs offline; good enough to prove hybrid search and the chat UI. |
| Production | Approved organisational embedding API (Azure OpenAI, Bedrock, etc.) | Must match data-residency policy. Lock dims in the ES mapping before first prod crawl. |

*Do not add a second vector database (Pinecone, Weaviate, etc.) in v1. Elasticsearch `dense_vector` is the store.*

### 6.3 Quality and safety

- Chunk size ~500 characters with ~80 overlap; heading-aware splits.
- Do not embed navigation chrome or cookie banners.
- Re-embed a page when its cleaned text changes; do not re-embed the whole corpus on every query.
- Query embeddings are ephemeral (not stored as user PII). Ingest embeddings are content, not users.
- If the embedder is down: BM25-only query still runs; chat screen stays in `results_only` or `fallback_keyword`.

---

## 7. Globally pluggable chat search screen

The visitor interface is a **chat-style search screen** that can be plugged into **any site** in the WordPress VIP network. It is the global front door for Use Case 1.

It is **not** a general chatbot: it does not browse the open web, does not keep long-term memory, and does not invent services. Each user message is a **search against the unified Elasticsearch index**, followed by an optional grounded reply.

### 7.1 Why a chat screen (not only a search box)

- The KPI requires natural language, a summary, and suggested next actions — a chat layout fits that.
- Users can refine (“what about a fast-track option?”) as a **new grounded search**, not as hidden agent state.
- The same component works in the header, on landing pages, and as a floating launcher.

### 7.2 Pluggable placement (global on the site / network)

One plugin, **network-activated** in the single VIP repo. Any site can render the chat screen without a new deploy of Search Platform code. All four placement options are required:

| Interface | How editors / engineers use it | Typical use |
|---|---|---|
| PHP slot | `do_action( 'unified_search_box' );` in a header or footer template | Global chrome on a site theme |
| Gutenberg block | Block `unified-search/chat-screen` | Landing pages, help hubs, full-site editing headers |
| Shortcode | `[unified_ai_search]` | Classic content and widgets |
| Floating launcher | Per-site flag `render=launcher` | Persistent “Ask” button on every page of that site |

Network default can enable a launcher on all sites; each blog can set render to `header`, `launcher`, `shortcode_only`, or `off`. Themes may change CSS variables (`--unified-search-accent`, background, radius) but **must not** replace the chat client JavaScript.

### 7.3 Screen layout

```
┌─────────────────────────────────────────────┐
│  Ask us  ·  Searching all sites             │
│  [ This site only ]                         │
├─────────────────────────────────────────────┤
│  User: I lost my passport and need to fly   │
│                                             │
│  Assistant (grounded):                      │
│  Report the loss and apply for a replacement│
│  before you travel.  [Lost passport ↗]      │
│                                             │
│  Next: [Report lost passport] [Contact]     │
│                                             │
│  Sources                                    │
│  • Lost or stolen passport     [Services]   │
│  • Replacement times           [Help]       │
│  • Contact passport support    [Main]       │
│                                             │
│  AI summary is guidance. Official page wins.│
├─────────────────────────────────────────────┤
│  [ Ask another question…            Send ]  │
└─────────────────────────────────────────────┘
```

### 7.4 Behavioural rules for the chat UI

| Condition | What the chat screen shows |
|---|---|
| Strong retrieval | Grounded assistant message + citation chips + 0–3 actions + source list |
| Weak retrieval | No generated answer; ranked sources only (`results_only`) |
| Zero hits | Empty state + catalog shortcuts (contact / browse) if configured |
| LLM timeout or no key | Sources only; do not fake a chat reply |
| Search API down | `fallback_keyword` from current blog `WP_Query`; banner: “Showing this site only” |
| High-risk page | Excluded from passage list; may still appear as a source link if retrieved |

- Each “turn” is a new `/search` call. Optional: show the last 3 user questions in the panel for UX only; they are not sent as unconstrained chat history to the LLM unless added as the current query, and **passages still gate** the answer.
- JavaScript calls **only** `/wp-json/unified-search/v1/query` on the current host.
- No Elasticsearch URL, no LLM API key, and no platform key in the browser.

### 7.5 Front-end technical contract

**WordPress REST request (from the chat screen)**

```http
POST /wp-json/unified-search/v1/query
```

```json
{
  "q": "I lost my passport and need to travel next week",
  "this_site": false
}
```

**Plugin → Search API (server side)**

```json
{
  "q": "I lost my passport and need to travel next week",
  "locale": "en-GB",
  "origin_site_id": "help",
  "site_scope": ["main", "services", "help"],
  "features": { "summary": true, "actions": true }
}
```

The JSON response shape (`mode`, `summary`, `citations`, `actions`, `results`, `disclaimer`) is unchanged whether the UI is a header field or a chat panel — the chat screen is a **presentation of the same API**.

---

## 8. WordPress VIP packaging (single repo, many sites)

- Plugin path: `plugins/unified-ai-search` or `client-mu-plugins/`; **network-activate**.
- Network config (once): `UNIFIED_SEARCH_API_URL`, `UNIFIED_SEARCH_API_KEY` (VIP env, **not Git**).
- Per blog: `site_id` (slug), index on/off, render mode (`off` \| `header` \| `launcher` \| `shortcode_only`), `site_label`.
- `origin_site_id` = current blog’s `site_id` from `get_current_blog_id()`.
- **New site:** Network Admin Add Site → registry row → Pipeline A reindex → place chat slot in that theme or enable launcher → `search_enabled` true. **No new Git repository and no new Elasticsearch cluster.**

---

## 9. Security, privacy, and fallback

- Public content only in Elasticsearch. No password or private posts.
- Ingest fetch allowlisted to registry `base_url` hosts (SSRF).
- Rate-limit `/search` per IP and `origin_site_id`.
- Redact emails, phones, and IDs in query logs per legal policy.
- Retrieved HTML is untrusted; the LLM system prompt is not taken from page content.
- Accessibility: keyboard, focus, screen readers; sources list always present if a summary is shown.
- Degradation: embedder down → BM25 only; LLM down → `results_only`; API down → current-site `WP_Query`; never a blank header or dead launcher.

---

## 10. Dependency order of components

*Implement bottom-up. Do not ship the chat screen before hybrid retrieval works via API.*

| Order | Component | Depends on |
|---|---|---|
| 0 | WordPress VIP multisite + public REST | Existing estate |
| 1 | Elasticsearch cluster + embedding model | Infrastructure and model dims |
| 2 | Site registry (+ action catalog in parallel) | Site list from WordPress |
| 3 | Ingest pipelines A/B (chunk, embed, load) | 0, 1, 2 |
| 4 | Search API hybrid retrieval (Pipeline C without LLM) | Filled Elasticsearch |
| 5 | Grounded summarizer + action matcher | 4 + catalog + LLM vendor |
| 6 | WP plugin proxy, flags, notify hooks | 4 |
| 7 | Pluggable chat search screen | 6 |
| 8 | Theme / launcher placement on each site | 7 |
| 9 | Analytics (`origin_site_id`, mode, clicks) | 7 |

---

## 11. Delivery slices

| Slice | Outcome |
|---|---|
| A — Retrieval | Two network sites ingested; curl `/search` returns cross-site hits from Elasticsearch. |
| B — Chat UI | Chat screen on both pilot sites; query on site B opens a site A URL; `results_only` is enough. |
| C — AI layer | Grounded summaries, citations, catalog actions; weak evidence suppresses generation. |
| D — Network | Launcher or header on remaining sites via flags; add-site runbook with no platform feature work. |

---

## 12. Definition of done

- One plugin in the single VIP repo, network-activated.
- Chat search screen can be placed globally (slot, block, shortcode, launcher) on any network site.
- One Elasticsearch cluster; documents for multiple `blog_id` values; hybrid BM25 + embeddings.
- Pipelines A–D documented and running (reindex, notify, query, delete).
- Query from a non-main site returns other sites’ URLs with badges.
- Summaries only with validated citations; actions only from the catalog.
- A third site can be added with Add Site + registry + reindex + enable chat UI.
- Kill switches: per-site render off, summaries off, network API off.

---

## 13. Related detailed appendices (in repository)

- `docs/use-case-1-end-to-end-implementation-guide.md` — build order and runbooks.
- `docs/use-case-1-mvp-implementation-guide.md` — API JSON, mapping, LLM prompt, tests.
- `docs/use-case-1-pluggable-vip-implementation-guide.md` — VIP multisite packaging.
- `docs/use-case-1-ai-global-search-design-spec.md` — full architecture specification.

---

## 14. Recommendation

Implement unified search as a Search Platform centred on **Elasticsearch hybrid retrieval** and **chunk embeddings**, fed by **WordPress REST ingest pipelines**, and exposed on every network site through **one pluggable chat search screen**. Keep WordPress as CMS of record, keep generation strictly grounded, and onboard future sites through the **registry** — not through new search products.
