# Use Case 1: AI-Powered Global Website Search

## Design specification

| Field | Value |
|---|---|
| Status | Draft for alignment |
| Use case | AI-Powered Global Website Search Experience |
| Primary surface | Pluggable search box on **any** participating WordPress VIP site |
| Corpus | Unified index of designated WordPress VIP sites (more sites added over time) |
| Audience | Public website visitors |
| Related use case | Use Case 2 (GEO) is out of scope for this build; it can improve corpus quality later |
| MVP build guide | `docs/use-case-1-mvp-implementation-guide.md` |
| VIP multi-site guide | `docs/use-case-1-pluggable-vip-implementation-guide.md` |
| Word / Claude source | `docs/Use-Case-1-AI-Global-Search-Design.md` (paste into Claude to generate .docx) |

---

## 1. Purpose

Enable visitors on **any participating WordPress VIP site** to search across the unified corpus using natural language, and receive:

1. **Relevant results** from the unified corpus (not keyword-only matches).
2. **A short grounded summary** of what to do next, with citations to official pages.
3. **Suggested next actions** (service page, form, contact, download, appointment) mapped to real URLs.

This improves content discovery, reduces effort, and routes people to the right service, page, form, or contact path.

---

## 2. Assumptions (locked for this design)

1. CMS properties are hosted on **WordPress VIP** in **one Git repository with multiple sites** (multisite network). More sites will be added in that same network.
2. The search UI is a **pluggable component** (block, shortcode, header slot), **network-activated**, renderable on **any** site in the repo — not main-site-only.
3. Search is **unified**: one query can return content from any indexed VIP site.
4. Result clicks open the **canonical URL on the owning site** (no copied article body).
5. One plugin codebase and one Search Platform; a new site is **onboarded**, not rebuilt.
6. This work runs **in parallel** with BAU, enhancements, and other delivery.

---

## 3. Goals and non-goals

### Goals (v1)

- Pluggable global search entry on any participating VIP site (header, block, or shortcode).
- Natural-language queries in the pilot language.
- Hybrid retrieval over a unified index of named VIP sites.
- Grounded summary with citations; no answer when evidence is weak.
- Next actions from a controlled catalog, not free-form model invention.
- Classic keyword results as fallback if AI or the vector index is unavailable.
- Analytics for query, result click, action click, and “was this helpful.”

### Non-goals (v1)

- A different search product or plugin fork per VIP site.
- Authenticated / logged-in portal content.
- Live transactional data (case status, payments, account balances).
- Replacing WordPress VIP or replacing Enterprise Search as the CMS search engine of record.
- Training or fine-tuning a custom foundation model.
- Use Case 2 (GEO / AI-crawler visibility) as a delivery dependency.
- Unbounded multi-turn “website chatbot” with memory and tool use beyond search.

---

## 4. Users and jobs to be done

| User | Job |
|---|---|
| Public visitor | Find the right page or service without knowing official titles. |
| Public visitor | Understand in one short summary what to do, then take an action. |
| Content owner | Keep search results aligned with published pages; unpublished content disappears. |
| Support / contact centre | Reduce contacts that are already answered on the site. |
| KPI / product owner | Evidence that AI search improves discovery and task completion. |

**Example queries the system must handle**

- “I lost my passport and need to travel next week”
- “How do I apply for X?”
- “Where is the form for Y?”
- “Contact the team that handles Z”
- Exact page titles and error codes (classic search must still work)

---

## 5. Experience design

### 5.1 Placement

- Header search on the **main site** (existing search affordance, replaced or extended).
- Full results route on the main site, e.g. `/search/?q=`.
- Mobile: same entry; results are stacked (summary → actions → list).

### 5.2 Results layout (main site)

```
Query
────────────────────────────────────────
AI summary (only if grounded)
  • Citation chips → official URLs
Suggested next actions (0–3)
  [Apply] [Download form] [Contact]
Results from all included sites
  Title | Site label | Snippet | URL
────────────────────────────────────────
Fallback: keyword-only list if AI is off
```

### 5.3 Behavioural rules

| Condition | Behaviour |
|---|---|
| Strong retrieval (enough on-corpus evidence) | Show summary + citations + actions + ranked results |
| Weak retrieval | **No generated summary**; show ranked results only |
| Zero results | Empty state + contact / browse shortcuts from catalog |
| AI / LLM timeout or quota | Keyword results from Enterprise Search (or equivalent) |
| Query looks like PII-heavy personal case | Do not echo sensitive data in the summary; prefer contact action |

### 5.4 Cross-site result treatment

Each hit shows:

- Page title
- **Source site label** (so users know they will leave the main site)
- Snippet
- Language / locale if mixed
- Canonical URL (outbound)

The main site does not host a duplicate of the remote page.

---

## 6. System architecture

Search **UX lives on WordPress VIP**. Indexing, hybrid retrieval, ranking, and LLM orchestration live in a **Search Platform** beside WordPress. **Elasticsearch is the unified search engine** for that platform (keyword BM25 + vectors in one cluster). WordPress remains the content system of record; it must not run heavy model inference or host a custom Elasticsearch cluster.

This split matches VIP constraints (request timeouts, no custom ES on the WordPress app, plugin review). There are **two Elastic layers**, with different jobs:

| Layer | What it is | Role in Use Case 1 |
|---|---|---|
| **Elasticsearch (Search Platform)** | Dedicated cluster (Elastic Cloud or approved self-managed / Elastic-compatible) | **Primary** unified index across all included VIP sites. Hybrid query: BM25 + kNN / ELSER. Filters by `site_id` and locale. |
| **VIP Enterprise Search** | Elasticsearch that WordPress VIP already runs **per site** | **Fallback** if the Search API is down, plus editorial/in-CMS search. Not the cross-site unified index. |

Do not query every site’s VIP Enterprise Search and merge in the browser. That is not unified ranking. Ingest into **one Elasticsearch cluster** instead.

### 6.1 Logical architecture

```mermaid
flowchart TB
  visitor["Public visitor"]

  subgraph mainVip["Main WordPress VIP site"]
    ui["Search UI<br/>header + results"]
    plugin["Search Connector plugin<br/>auth, cache, feature flags"]
    theme["Theme / templates"]
    vipEs["VIP Enterprise Search<br/>per-site Elasticsearch fallback"]
    ui --> plugin
    theme --> ui
    plugin --> vipEs
  end

  subgraph otherVip["Other WordPress VIP sites"]
    rest["WP REST / GraphQL / sitemap"]
    webhooks["Publish / unpublish hooks"]
  end

  subgraph searchPlatform["Search Platform (cloud)"]
    api["Search API"]
    retrieve["Retrieval service"]
    gen["Grounded generation<br/>summaries + citations"]
    actions["Next-action matcher"]
    elastic["Elasticsearch cluster<br/>unified index: BM25 + vectors"]
    ingest["Ingestion workers"]
    catalog["Action catalog"]
  end

  llm["Approved LLM API"]
  analytics["Analytics"]

  visitor --> ui
  plugin --> api
  otherVip --> ingest
  mainVip --> ingest
  ingest --> elastic
  api --> retrieve
  retrieve --> elastic
  retrieve --> gen
  gen --> llm
  api --> actions
  actions --> catalog
  api --> analytics
  plugin --> analytics
```

### 6.2 Component diagram

```mermaid
flowchart LR
  subgraph presentation["Presentation — main VIP site"]
    SearchBox
    ResultsPage
    SummaryCard
    ActionChips
    ResultList
    SiteBadge
  end

  subgraph wpConnect["WordPress connector"]
    SearchProxy
    FeatureFlags
    ResponseCache
    FallbackQuery
  end

  subgraph platform["Search Platform"]
    QueryAPI
    QueryUnderstanding
    HybridRetriever
    Reranker
    GroundedSummarizer
    ActionResolver
    Indexer
    EmbeddingWorker
    CatalogService
    EvalHarness
  end

  subgraph data["Data"]
    Elasticsearch["Elasticsearch<br/>pages + chunks + vectors"]
    ActionCatalog
    EvalSet
  end

  subgraph sources["Sources"]
    MainWP
    SiblingWPs
    Sitemaps
  end

  SearchBox --> SearchProxy
  ResultsPage --> SearchProxy
  SearchProxy --> QueryAPI
  SearchProxy --> FallbackQuery
  QueryAPI --> QueryUnderstanding
  QueryUnderstanding --> HybridRetriever
  HybridRetriever --> Elasticsearch
  HybridRetriever --> Reranker
  Reranker --> GroundedSummarizer
  Reranker --> ActionResolver
  ActionResolver --> ActionCatalog
  Indexer --> Elasticsearch
  EmbeddingWorker --> Elasticsearch
  MainWP --> Indexer
  SiblingWPs --> Indexer
  Sitemaps --> Indexer
```

### 6.3 Sequence: successful grounded search

```mermaid
sequenceDiagram
  actor User
  participant UI as Main site Search UI
  participant WP as Search Connector plugin
  participant API as Search API
  participant R as Hybrid retriever
  participant ES as Elasticsearch
  participant LLM as Approved LLM
  participant A as Action resolver

  User->>UI: Natural language query
  UI->>WP: GET/POST search
  WP->>API: Normalized query + locale + site scope
  API->>R: Retrieve top chunks + pages
  R->>ES: Hybrid query BM25 + kNN
  ES-->>R: Hits with site_id and URLs
  R-->>API: Ranked evidence with URLs
  alt Sufficient evidence
    API->>LLM: Summarize using retrieved chunks only
    LLM-->>API: Summary + citation IDs
    API->>A: Map intents to catalog
    A-->>API: 0–3 actions
    API-->>WP: Summary, citations, actions, results
  else Weak evidence
    API-->>WP: Results only (no summary)
  end
  WP-->>UI: Render
  UI-->>User: Summary, actions, cross-site results
```

### 6.4 Sequence: ingest and freshness

```mermaid
sequenceDiagram
  participant CMS as WordPress VIP site
  participant Hook as Publish webhook / cron
  participant Ingest as Ingestion worker
  participant Clean as Clean + chunk
  participant Emb as Embedding worker
  participant Idx as Elasticsearch

  CMS->>Hook: Publish, update, or unpublish
  Hook->>Ingest: Site ID + post ID + URL
  Ingest->>CMS: Fetch rendered content via REST/GraphQL
  Ingest->>Clean: Boilerplate strip, language, canonical URL
  Clean->>Idx: Upsert page record + chunks
  Clean->>Emb: Embed chunks
  Emb->>Idx: Upsert vectors
  Note over CMS,Idx: Unpublish or trash deletes the document from the index
```

### 6.5 Deployment view

```mermaid
flowchart TB
  subgraph vipOrg["WordPress VIP"]
    main["Main site app<br/>theme + Search Connector plugin"]
    siteB["VIP site B"]
    siteC["VIP site C"]
  end

  subgraph cloud["Approved cloud account"]
    apiSvc["Search API"]
    workers["Ingest / embed workers"]
    elastic["Elasticsearch cluster<br/>unified BM25 + vector index"]
    secrets["Secrets / keys"]
  end

  llm["Vendor LLM endpoint"]
  obs["Logs, traces, cost meters"]

  main -->|"private HTTPS"| apiSvc
  siteB -->|"REST + webhook"| workers
  siteC -->|"REST + webhook"| workers
  main -->|"REST + webhook"| workers
  workers --> elastic
  apiSvc --> elastic
  apiSvc --> llm
  apiSvc --> obs
  main --> obs
```

---

## 7. Component specifications

### 7.1 Search UI (main site)

**Responsibility:** Capture the query; render summary, citations, actions, and the result list; send analytics events.

**Notes**

- Implement in the main site theme (or a VIP-approved block/plugin assets bundle).
- Progressive enhancement: if the Search API fails, submit to classic VIP search.
- Show a source-site badge on every non-main-site hit.
- Do not stream unconstrained model tokens into the page without a citation payload.

**Key states:** loading, grounded answer, results-only, empty, error/fallback.

### 7.2 Search Connector plugin (main WordPress VIP)

**Responsibility:** Thin adapter between WordPress and the Search Platform.

| Capability | Detail |
|---|---|
| Proxy | Forward query, locale, and session-anonymous id; attach service auth |
| Timeouts | Fail fast to Enterprise Search / keyword fallback |
| Cache | Short TTL cache for identical public queries (respect unpublished updates via purge) |
| Feature flags | Kill switch: AI off, summaries off, actions off |
| Allowlist | Only the Search API host; no browser-side LLM keys |
| Privacy | Strip obvious PII patterns from logs per policy |

This plugin **does not** embed documents or call the LLM directly.

### 7.3 Ingestion workers

**Responsibility:** Keep the unified index aligned with published VIP content.

**Inputs per site**

- Sitemap and/or WP REST (`/wp-json/wp/v2/`) / WPGraphQL
- Publish/update/trash webhooks (preferred) plus a nightly full reconcile

**Per document stored**

- `site_id`, `site_label`, `canonical_url`, `content_type` (page, post, faq, form, attachment-text if in scope)
- `locale`, `published_at`, `updated_at`
- Title, headings, cleaned body, excerpt
- Chunks (heading-aware, overlap)
- Optional CMS tags used for next actions

**Must exclude:** drafts, private, password, `noindex`, non-public CPTs unless listed in scope, navigation chrome, cookie banners.

### 7.4 Elasticsearch (unified index)

**Responsibility:** Single search engine for all included VIP sites. This is the **primary retrieval store** for Use Case 1.

**Cluster:** Elastic Cloud (preferred) or an approved Elastic-compatible cluster in the same region as the LLM/policy allows. Not hosted on the WordPress VIP app.

**Indexes (logical)**

| Index | Documents | Query |
|---|---|---|
| `pages` | One doc per canonical URL (`site_id`, title, url, type, locale) | Listing, filters, site facets |
| `chunks` | Heading-aware passages with `dense_vector` (and/or ELSER sparse vector) | Semantic + BM25 hybrid |

**v1 query:** Elasticsearch hybrid search

1. Lexical: BM25 on title, headings, body, form numbers, acronyms  
2. Semantic: kNN on chunk embeddings (and/or Elastic ELSER)  
3. Combine with RRF (`retriever` / RRF in ES 8.x+)  
4. Filter: `site_id` in allowed list, `locale`, public-only  
5. Optional rerank on top N  

**Why Elastic here:** one engine for exact names *and* natural language; one place to apply `site_id` so unified ranking is real, not a merge of per-site VIP indexes.

**VIP Enterprise Search (also Elasticsearch):** remains on each WordPress site. The connector uses it only when the Search API / this cluster is unavailable. Editors can keep using it inside WP admin.

**Index mapping (illustrative chunk doc)**

```json
{
  "chunk_id": "services:123:c4",
  "site_id": "services",
  "site_label": "Services",
  "page_id": 123,
  "canonical_url": "https://services.example.com/passport/lost",
  "locale": "en-GB",
  "content_type": "page",
  "title": "Lost or stolen passport",
  "heading": "What to do if your passport is lost",
  "body": "Report the loss and apply for a replacement...",
  "embedding": [0.12, 0.04]
}
```

Do **not** run a second standalone vector DB in v1 unless Elastic cannot meet latency/kNN needs after a spike test. Prefer one Elasticsearch cluster for BM25 + vectors.

### 7.5 Query understanding

Lightweight, deterministic first:

- Locale from the main site context (do not silently mix languages in v1 unless configured).
- Site filter: all included sites, or a user facet.
- Query rewrite only if eval shows gain (spell, expand acronyms). Keep this optional.

### 7.6 Grounded summarizer

**Responsibility:** Produce a short summary **only from retrieved chunks**.

**Hard rules**

- Prompt includes retrieved passages and their URLs; the model may not use outside knowledge.
- Every factual sentence should map to at least one citation URL in the index.
- If the model cannot cite, the API returns **no summary**.
- No fees, eligibility, legal outcomes, or deadlines unless those strings appear in retrieved text.
- Max length: ~80–120 words.
- Language: same as the UI locale.

### 7.7 Next-action resolver

**Responsibility:** Attach 0–3 actions from a **controlled catalog**, not from unconstrained generation.

Catalog record example:

| Field | Example |
|---|---|
| `action_id` | `apply-passport-renewal` |
| `label` | Apply online |
| `type` | apply / download / contact / book / read |
| `url` | Canonical VIP URL |
| `site_id` | Owning VIP site |
| `intent_keys` | passport renewal, lost passport |
| `page_ids` | Indexed pages that justify this action |

Matching order: CMS tags on retrieved pages → catalog intent keys → (optional) model chooses among **already retrieved** catalog ids only.

### 7.8 Analytics and evaluation

**Product events:** `search_submitted`, `summary_shown`, `citation_clicked`, `action_clicked`, `result_clicked`, `fallback_used`, `feedback_yes_no`.

**Offline eval:** 50–100 labelled questions with expected URLs; measure recall@10, citation validity, “summary shown only when correct,” action precision.

---

## 8. WordPress VIP implications

| Topic | Design choice |
|---|---|
| Where code runs | UI + connector plugin on the **main** VIP app; Search Platform outside VIP |
| Other sites | No AI plugin required in v1; they expose public content and a webhook or crawl target |
| VIP Enterprise Search | Per-site Elasticsearch already on VIP. **Fallback + WP admin search only** |
| Elasticsearch (platform) | **Primary** unified cluster: ingest all sites, hybrid BM25 + kNN. Not installed on the VIP PHP app |
| Secrets | LLM and index credentials in the Search Platform vault; WP holds only the connector credential |
| Performance | Connector timeout budget ~1.5–2.5s to first useful payload; UI may show results first, summary second |
| Compliance | Follow VIP plugin review, no unbounded remote includes, no storing raw user PII in WP options |
| Multisite vs many apps | **This estate: one VIP repo, multiple sites (multisite).** One plugin, network-activated. Ingest per `blog_id` / mapped domain. Do not assume one GitHub repo per site. |
| PDFs | v1 optional; if included, extract text in the worker, not in WordPress request lifecycle |

---

## 9. Data contracts (illustrative)

### 9.1 Search request

```json
{
  "q": "I lost my passport and need to travel next week",
  "locale": "en-GB",
  "site_scope": ["main", "services", "travel"],
  "features": { "summary": true, "actions": true }
}
```

### 9.2 Search response

```json
{
  "mode": "grounded",
  "summary": {
    "text": "If your passport is lost, you should report it and apply for a replacement...",
    "citations": [
      { "title": "Lost or stolen passport", "url": "https://services.example.com/passport/lost", "site_label": "Services" }
    ]
  },
  "actions": [
    { "label": "Report lost passport", "type": "apply", "url": "https://services.example.com/passport/lost" },
    { "label": "Contact passport support", "type": "contact", "url": "https://www.example.com/contact/passport" }
  ],
  "results": [
    {
      "title": "Lost or stolen passport",
      "url": "https://services.example.com/passport/lost",
      "site_id": "services",
      "site_label": "Services",
      "snippet": "How to report a lost passport and apply for a replacement.",
      "score": 0.91
    }
  ],
  "fallback": false
}
```

`mode` is `grounded` | `results_only` | `fallback_keyword` | `empty`.

---

## 10. Security, privacy, and guardrails

- Public content only in the index.
- No LLM API keys in theme JavaScript.
- Connector authenticates to Search API with a rotating service credential.
- Rate-limit by IP / edge (VIP + API).
- Query logs: retain per legal policy; redact emails, IDs, phone numbers.
- Prompt injection: retrieved HTML is treated as untrusted text; instructions live in the system prompt, not in page content.
- Disallow summarising pages flagged `ai_summary: false` (legal, pricing tables if required).
- Accessibility: full keyboard use, visible focus, summary not the only carrier of information (results list always present).

---

## 11. Non-functional requirements

| Area | v1 target |
|---|---|
| Availability | Search UI degrades to keyword; never a blank header search |
| Latency | p95 results &lt; 2s; summary may arrive slightly later |
| Freshness | Publish-to-index &lt; 15 minutes for webhook path; nightly full repair |
| Scale | Size for peak main-site traffic plus bot abuse controls |
| Cost | Hard monthly cap and per-query token budget; cache repeated queries |
| Locales | One pilot locale; index fields ready for more locales |

---

## 12. Phased delivery

### Phase 0 — Discovery (prerequisites)

- Named site list: main site + included VIP sources
- In/out content types
- Approved LLM and hosting region
- Legal: logging, disclaimer, high-risk page list
- 50–100 eval queries
- Action catalog for top intents (10–30)

### Phase 1 — Unified retrieval on main site

- Ingest main + sibling VIP sites **into Elasticsearch**
- Hybrid BM25 + kNN query on the unified cluster
- Main-site UI: result list + source badges
- Keyword fallback via **VIP Enterprise Search** if the cluster or API is down

**Exit:** eval recall is acceptable; unpublished pages drop out of the index.

### Phase 2 — Grounded summary + next actions

- Summarizer with citations
- Weak-evidence suppression
- Action catalog matcher
- Feedback control

**Exit:** citation URLs always resolve to indexed pages; no summary on weak hits.

### Phase 3 — Harden and measure

- Cost controls, cache, abuse limits
- KPI dashboard
- Playbook for index outages
- Decision on rolling the UI to other VIP sites (out of v1)

---

## 13. Ownership (RACI sketch)

| Workstream | Responsible | Accountable | Consulted |
|---|---|---|---|
| Search UI on main site | Web / VIP theme | Engineering lead | Brand, a11y |
| Connector plugin | WordPress engineering | Engineering lead | VIP platform |
| Index + ingest + Elasticsearch | Search / platform engineering | Engineering lead | CMS owners, VIP platform |
| Grounding rules | Product + legal | KPI owner | Comms |
| Action catalog | Content / product | KPI owner | Service owners |
| Eval set and KPI | Product analytics | KPI owner | Contact centre |

---

## 14. Open items (do not block the spec; block build start)

1. Exact list of VIP site hostnames in the first unified index.
2. Multisite network vs separate VIP applications.
3. Pilot locale.
4. Approved LLM vendor and data-residency constraint.
5. Whether PDFs and downloadable forms are in v1 ingest.
6. High-risk URL list that must never be summarised.
8. Elasticsearch hosting: Elastic Cloud vs existing org cluster; region; who pays and operates.
9. Confirm kNN / ELSER is available on that Elastic version (8.x+).

---

## 15. Recommendation

Implement **one search experience on the main WordPress VIP site**, backed by a **Search Platform whose retrieval engine is Elasticsearch**. Ingest all included VIP sites into **one Elastic cluster** and query it with **hybrid BM25 + vectors**. Keep WordPress as content source of record. Keep **VIP Enterprise Search** (the per-site Elasticsearch VIP already provides) as fallback only. Add AI summaries and next actions only when Elastic retrieval evidence is strong.

This is the smallest architecture that satisfies the KPI without putting a custom Elasticsearch cluster or LLM orchestration inside WordPress VIP request handling.
