# IMPLEMENTATION PROMPT: Use Case 1 MVP — AI Unified Website Search

Copy this entire document into any coding model. Instruct it: **implement the MVP exactly as specified; do not invent extra products, chatbots, or CMS replacements.**

---

## 0. Who you are and what to build

You are implementing a **working MVP** (minimum viable product / capability) of:

**AI-Powered Global Website Search: a pluggable WordPress plugin on any VIP site, searching one unified Elasticsearch index.**

The visitor uses the **same search box on whichever VIP site they are on**. Results may come from several sites. Clicks go to the **canonical URL** on the site that owns the page. If retrieval is strong, show a **short grounded summary** and **0–3 next actions** from a catalog. If retrieval is weak or the LLM is down, show **ranked results only**. If Elasticsearch is down, fall back to simple keyword search over a local cache or WordPress search.

This is **not** a multi-turn chatbot. This is **not** GEO (Use Case 2). This is **not** an admin CMS.

Parent architecture: `docs/use-case-1-ai-global-search-design-spec.md`.  
VIP packaging and future-site onboarding: `docs/use-case-1-pluggable-vip-implementation-guide.md`.  
If this MVP guide and those specs disagree on **API/ES/LLM**, this MVP guide wins for the first code slice. If they disagree on **where the box renders**, the pluggable VIP guide wins.

---

## 1. MVP definition of done (must all pass)

A reviewer must be able to:

1. `docker compose up --build` from the repo root (or `mvp/` folder you create).
2. Run ingest against **seed content for 3 fake sites** (`main`, `services`, `help`).
3. Open the demo UI (or the plugin on any site) and search: `I lost my passport and need to travel next week`.
4. See **results from more than one `site_id`**, each with a site badge and a real URL.
5. If `OPENAI_API_KEY` (or compatible) is set: see a **summary + citations** whose URLs are a subset of result URLs, plus **at least one catalog action**.
6. If the LLM key is missing: still see results; `mode` is `results_only` (never crash).
7. If Elasticsearch is stopped: UI still returns **something** (`mode` = `fallback_keyword`) or a clear empty/error state, not a white screen.
8. Automated tests: ingest + hybrid retrieval + grounding suppression + action matching + API contract.
9. A WordPress plugin that proxies `GET /wp-json/unified-search/v1/query` to the Search API, with **block + shortcode + header slot**, so it can be installed on **any** VIP site (VIP-safe: no LLM keys in JS, timeouts, feature flag).

**Out of first code slice (do not build yet):**

- PDF ingest
- Auth / logged-in content
- Fine-tuning models
- Multi-turn chat memory
- Production SSO, WAF, full observability stack
- Replacing VIP Enterprise Search inside WordPress VIP’s platform
- Perfect multilingual routing (one locale: `en-GB`)

---

## 2. Locked stack (do not change unless a library is unavailable)

| Piece | Choice |
|---|---|
| Search API | Python 3.12, FastAPI, Uvicorn |
| Search engine | Elasticsearch **8.15+** single node (Docker), security off for local MVP only |
| Embeddings | `sentence-transformers` model `all-MiniLM-L6-v2` (384-d) so ingest works **offline**. If `OPENAI_API_KEY` set, you MAY add an optional OpenAI embeddings path behind env flag; default is local. |
| LLM summaries | OpenAI-compatible Chat Completions (`OPENAI_BASE_URL` default `https://api.openai.com/v1`, model `gpt-4o-mini` or `gpt-4.1-mini`). If no key: skip generation. |
| WP connector | PHP 8.2 plugin, vanilla JS, WordPress REST route |
| Demo UI | Static HTML/CSS/JS served by FastAPI at `GET /` for people without WordPress |
| Config | `.env` + `pydantic-settings` |
| Tests | `pytest` |
| Packaging | `mvp/docker-compose.yml` |

Do **not** add Pinecone, Weaviate, Redis, Kafka, Celery, Next.js, or a second vector DB. Elasticsearch holds **BM25 + dense_vector**.

---

## 3. Repository layout to create

Create this tree (do not dump MVP files into unrelated existing project files):

```
mvp/
  README.md
  docker-compose.yml
  .env.example
  Makefile
  search-api/
    Dockerfile
    pyproject.toml  (or requirements.txt)
    app/
      main.py
      settings.py
      models.py
      es_client.py
      mappings.py
      ingest.py
      embeddings.py
      retrieve.py
      generate.py
      actions.py
      fallback.py
      seed_data.py
    tests/
      test_retrieve.py
      test_generate.py
      test_actions.py
      test_api.py
  wordpress-plugin/
    unified-ai-search/
      unified-ai-search.php
      includes/class-search-proxy.php
      assets/search.js
      assets/search.css
  data/
    sites.json
    pages.json
    actions.json
    eval-queries.json
```

---

## 4. Product behaviour (exact)

### 4.1 UX on main site / demo UI

Single page:

- Search input + submit
- States: idle, loading, `grounded`, `results_only`, `fallback_keyword`, `empty`, `error`
- If `summary` present: show text + citation chips (links)
- If `actions` present: 0–3 buttons (label + type), `target=_blank` to catalog URL
- Result list: title, snippet, **site_label badge**, URL
- Checkbox or note: “Searching main, services, and help”
- Disclaimer line: “AI summary is guidance. The official page is the source of truth.”

### 4.2 Grounding rules (hard)

- The LLM may use **only** the `passages[]` you send (id, title, url, site_label, text).
- Every citation URL in the response **must** equal one of those passage URLs.
- If the model returns extra URLs, **strip them**. If no citations remain, **drop the summary** and set `mode=results_only`.
- If top hybrid score `< MIN_EVIDENCE_SCORE` (default `0.35` after min-max of the returned set, or if `len(results) < 2` and max `_score` is low), **do not call the LLM**.
- Never put fees, eligibility, or legal outcomes in the summary unless those **exact facts appear in passages**. Instruct the model accordingly; still strip uncited claims if the model returns `citations: []`.
- Max summary ~100 words.

### 4.3 Next actions (hard)

Load `data/actions.json`. Do **not** let the LLM invent URLs.

Match in this order, max 3:

1. Any action whose `page_urls` intersect retrieved result URLs.
2. Else any action whose `intent_keys` have a token/phrase overlap with the query (casefold, simple contains).
3. Else none.

If the LLM is used, it may only **reorder** action ids you already selected; it cannot add ids.

---

## 5. Data files (implement these exactly)

### `data/sites.json`

```json
[
  {"site_id": "main", "site_label": "Main", "base_url": "https://www.example.com"},
  {"site_id": "services", "site_label": "Services", "base_url": "https://services.example.com"},
  {"site_id": "help", "site_label": "Help Centre", "base_url": "https://help.example.com"}
]
```

### `data/pages.json`

Include **at least 12 pages**. Required pages (you must include these plus extras for news/about so noise exists):

```json
[
  {
    "site_id": "services",
    "content_type": "page",
    "title": "Lost or stolen passport",
    "url": "https://services.example.com/passport/lost",
    "locale": "en-GB",
    "headings": ["What to do", "Apply for a replacement"],
    "body": "If your passport is lost or stolen, report it as soon as possible and apply for a replacement. Replacement times vary. Do not book travel until you have a valid passport. Use the online report form then complete the replacement application."
  },
  {
    "site_id": "services",
    "content_type": "page",
    "title": "Renew an adult passport",
    "url": "https://services.example.com/passport/renew",
    "locale": "en-GB",
    "headings": ["Who can renew", "How to apply"],
    "body": "You can renew an adult passport online if it is undamaged and in your name. This page is not for lost passports. Lost passports must be reported first."
  },
  {
    "site_id": "main",
    "content_type": "page",
    "title": "Contact passport support",
    "url": "https://www.example.com/contact/passport",
    "locale": "en-GB",
    "headings": ["Phone and form"],
    "body": "Contact the passport support team if you cannot complete your application online. Do not send original documents unless asked."
  },
  {
    "site_id": "help",
    "content_type": "faq",
    "title": "How long does a passport replacement take?",
    "url": "https://help.example.com/faq/passport-replacement-time",
    "locale": "en-GB",
    "headings": ["Timescales"],
    "body": "Standard replacement can take several weeks. A fast-track option may be available. Check the lost or stolen passport service page for the application."
  },
  {
    "site_id": "services",
    "content_type": "page",
    "title": "Book a driving test",
    "url": "https://services.example.com/driving/book-test",
    "locale": "en-GB",
    "headings": ["Book"],
    "body": "Book a practical driving test online. You need your provisional licence number."
  },
  {
    "site_id": "main",
    "content_type": "page",
    "title": "About us",
    "url": "https://www.example.com/about",
    "locale": "en-GB",
    "headings": ["Who we are"],
    "body": "This is the main public website. Use search to find services, forms, and contact paths."
  }
]
```

Add more pages: council tax, parking permit, contact general, cookies, news article about a festival (noise), accessibility statement, apply for a parking permit.

### `data/actions.json`

```json
[
  {
    "action_id": "report-lost-passport",
    "label": "Report lost passport",
    "type": "apply",
    "url": "https://services.example.com/passport/lost",
    "site_id": "services",
    "intent_keys": ["lost passport", "stolen passport", "passport missing"],
    "page_urls": ["https://services.example.com/passport/lost"]
  },
  {
    "action_id": "contact-passport",
    "label": "Contact passport support",
    "type": "contact",
    "url": "https://www.example.com/contact/passport",
    "site_id": "main",
    "intent_keys": ["passport contact", "passport help", "passport phone"],
    "page_urls": ["https://www.example.com/contact/passport"]
  },
  {
    "action_id": "renew-passport",
    "label": "Renew passport",
    "type": "apply",
    "url": "https://services.example.com/passport/renew",
    "site_id": "services",
    "intent_keys": ["renew passport", "passport renewal"],
    "page_urls": ["https://services.example.com/passport/renew"]
  },
  {
    "action_id": "book-driving-test",
    "label": "Book a driving test",
    "type": "book",
    "url": "https://services.example.com/driving/book-test",
    "site_id": "services",
    "intent_keys": ["driving test", "book test"],
    "page_urls": ["https://services.example.com/driving/book-test"]
  }
]
```

### `data/eval-queries.json`

```json
[
  {
    "q": "I lost my passport and need to travel next week",
    "must_include_url_any": [
      "https://services.example.com/passport/lost",
      "https://help.example.com/faq/passport-replacement-time"
    ],
    "must_not_rank_first": "https://services.example.com/driving/book-test"
  },
  {
    "q": "book a practical driving test",
    "must_include_url_any": ["https://services.example.com/driving/book-test"]
  }
]
```

---

## 6. Elasticsearch

### 6.1 Index names

- `mvp_pages` — one doc per URL  
- `mvp_chunks` — one doc per chunk (use this for hybrid retrieval)

### 6.2 Chunking

- Split `body` on sentences / ~500 characters, overlap 80 characters.
- Always keep title + heading prefix in the chunk text: `"{title} — {heading}: {chunk}"`.
- `chunk_id` = `{site_id}:{sha256(url)[:8]}:{index}`.

### 6.3 `mvp_chunks` mapping (use this)

```json
{
  "settings": {
    "number_of_shards": 1,
    "number_of_replicas": 0
  },
  "mappings": {
    "properties": {
      "chunk_id": { "type": "keyword" },
      "site_id": { "type": "keyword" },
      "site_label": { "type": "keyword" },
      "canonical_url": { "type": "keyword" },
      "content_type": { "type": "keyword" },
      "locale": { "type": "keyword" },
      "title": { "type": "text", "fields": { "raw": { "type": "keyword" } } },
      "heading": { "type": "text" },
      "body": { "type": "text" },
      "embedding": {
        "type": "dense_vector",
        "dims": 384,
        "index": true,
        "similarity": "cosine"
      }
    }
  }
}
```

Also create `mvp_pages` with the same metadata without `embedding`, plus `body` full text for fallback keyword.

### 6.4 Hybrid query (implement this algorithm)

For query `q`, locale `en-GB`, `site_scope` list:

1. Embed `q` with the same embedding model as ingest.
2. ES `knn` on `embedding` (`k=20`, `num_candidates=50`) filtered by `locale` and `site_id`.
3. ES `multi_match` BM25 on `title^3`, `heading^2`, `body` with the same filters, `size=20`.
4. Reciprocal rank fusion: `score = Σ 1/(60 + rank)` across the two lists, keyed by `canonical_url` (collapse chunks to best chunk per URL).
5. Return top 8 pages. Snippet = best chunk `body` truncated to 240 chars.
6. `evidence_score` = RRF of the top URL. If `< 0.02` (RRF scale) **or** fewer than 1 hit: `results_only` / `empty`, skip LLM.

Use a knn+BM25 hybrid. If the ES version cannot combine knn and BM25 in one request, run **two requests** and RRF in Python (this is the default MVP approach — simpler and fine).

---

## 7. HTTP API (Search Platform)

Base URL: `http://localhost:8080`

Auth for MVP: header `X-Api-Key: $SEARCH_API_KEY` (default `dev-key`). Demo UI may send it from server-rendered config, **never** from a public LLM key. WordPress plugin stores the key in `wp_options` (not in JS). For local demo, FastAPI can also accept the key as a query skipped — **prefer header**. If `SEARCH_API_KEY` is empty, auth is off (local only).

### `GET /health`

`{"ok": true, "elasticsearch": true, "llm": false}`

### `POST /ingest/seed`

Rebuild indexes from `data/*.json`. Returns counts.

### `POST /ingest/page`

Body = one page object (same schema as `pages.json` item). Upsert page + chunks. For WordPress later.

### `POST /search`

Request:

```json
{
  "q": "string, required, 1-500 chars",
  "locale": "en-GB",
  "site_scope": ["main", "services", "help"],
  "features": { "summary": true, "actions": true }
}
```

Response **always** this shape:

```json
{
  "mode": "grounded | results_only | fallback_keyword | empty | error",
  "query": "…",
  "summary": {
    "text": "…",
    "citations": [{ "title": "…", "url": "…", "site_label": "…" }]
  },
  "actions": [{ "action_id": "…", "label": "…", "type": "apply", "url": "…", "site_id": "…" }],
  "results": [{
    "title": "…",
    "url": "…",
    "site_id": "…",
    "site_label": "…",
    "snippet": "…",
    "score": 0.0
  }],
  "fallback": false,
  "disclaimer": "AI summary is guidance. The official page is the source of truth."
}
```

If no summary, set `"summary": null`. If no actions, `"actions": []`.

### `GET /` and static demo UI

Serve the demo search page.

CORS: allow `http://localhost:8080` and `http://localhost:8888` (typical wp-env).

---

## 8. LLM prompt (use verbatim)

**System:**

```
You are a website search summarizer for a public organisation.
Use ONLY the provided passages.
Do not use outside knowledge.
Do not invent services, fees, dates, or eligibility.
If the passages are insufficient, set "enough": false and empty text.
Write in British English, max 100 words, second person.
Every sentence must be supportable by a passage URL.
Return JSON only.
```

**User template:**

```
Query: {q}

Passages:
{n}. title={title} url={url} site={site_label}
{text}

Return JSON:
{
  "enough": true,
  "text": "summary",
  "citations": [{"title": "", "url": "", "site_label": ""}]
}
```

Parse JSON (strip markdown fences if the model adds them). Validate citations ⊆ passage URLs. If `enough` is false or parse fails: `mode=results_only`.

Timeout: 8 seconds. On timeout: results only.

---

## 9. WordPress plugin (MVP)

Plugin name: `Unified AI Search`  
Slug: `unified-ai-search`  
Main file header: Plugin Name, Description, Version `0.1.0`, Requires PHP `8.2`.

Settings (Settings → Unified AI Search):

- Search API URL (default `http://search-api:8080` in Docker / `http://localhost:8080` locally)
- API key
- Enable AI summary (checkbox)
- Enable fallback to `WP_Query` if API errors

Behaviour:

- REST: `GET /wp-json/unified-search/v1/query?q=`
  - Server-side `wp_remote_get/post` to Search API `/search` with 2500 ms timeout
  - On WP_Error or 5xx: if fallback on, `WP_Query` s=`q`, map posts to the same `results` shape, `mode=fallback_keyword`
- Enqueue `search.js` / `search.css` wherever the block, shortcode, or header slot renders.
- Provide Gutenberg block `unified-search/search-box`, shortcode `[unified_ai_search]`, and `do_action( 'unified_search_box' )`.
- JS calls **the WordPress REST route on the current site**, never Elasticsearch, never OpenAI.
- No API keys in JavaScript.

VIP-oriented constraints: no `eval`, no remote file include, no writing to the theme, sanitise `q` with `sanitize_text_field`.

You do **not** need a running WordPress install for the Python MVP to be considered done; the plugin must still be complete and installable.

---

## 10. Docker Compose

Services:

- `elasticsearch` image `docker.elastic.co/elasticsearch/elasticsearch:8.15.0`  
  `discovery.type=single-node`  
  `xpack.security.enabled=false`  
  `ES_JAVA_OPTS=-Xms512m -Xmx512m`  
  port `9200`
- `search-api` build `./search-api`  
  depends_on elasticsearch healthy  
  env: `ELASTICSEARCH_URL=http://elasticsearch:9200`  
  port `8080:8080`  
  command: uvicorn, then optional auto-seed on startup if `AUTO_SEED=true`

Healthcheck ES until it responds.

`.env.example`:

```
ELASTICSEARCH_URL=http://localhost:9200
OPENAI_API_KEY=
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_MODEL=gpt-4o-mini
SEARCH_API_KEY=dev-key
AUTO_SEED=true
MIN_EVIDENCE_SCORE=0.02
```

`Makefile` targets: `up`, `down`, `test`, `seed`, `search` (curl example).

---

## 11. Implementation order (follow this; commit as you go)

1. Scaffold `mvp/` + compose + ES health.
2. `mappings.py` + `es_client.py` + create indexes.
3. `embeddings.py` + `seed_data.py` + `ingest.py`; `POST /ingest/seed`.
4. `retrieve.py` hybrid RRF; unit test with seeded index **or** mocked ES if CI has no ES — prefer real ES in compose test.
5. `POST /search` results_only without LLM.
6. `actions.py` + tests.
7. `generate.py` + citation stripping tests (no network: mock LLM).
8. Wire LLM behind env key.
9. Demo UI.
10. Fallback if ES down (`fallback.py`: in-memory copy of pages from seed file for keyword `whoosh` **or** simple Python `if token in body`). Keep it dumb.
11. WordPress plugin.
12. `mvp/README.md`: how to run, example curl, eval queries, architecture one-pager.
13. pytest in CI-friendly form (`pytest` without Docker may skip ES tests with `@pytest.mark.integration`).

---

## 12. Tests you must write

| Test | Assert |
|---|---|
| `test_chunking` | 12 pages produce > 12 chunks |
| `test_lost_passport_ranks_lost_page` | eval query 1 hits lost-passport URL in top 3 |
| `test_driving_not_first_for_passport` | driving test URL is not rank 1 for lost-passport query |
| `test_actions_lost_passport` | query contains “lost passport” → `report-lost-passport` in actions |
| `test_citation_strip` | LLM returns `https://evil.example` → summary discarded or citation removed; remaining citations must be in passages |
| `test_no_llm_key` | search works, `mode` in `results_only` or `grounded` never required |
| `test_api_validation` | empty `q` → 422 |
| `test_fallback_shape` | fallback response still has `results` array |

---

## 13. Coding standards

- Type hints on public functions.
- No secrets in git. `.env` gitignored; commit `.env.example`.
- Log query text at info **without** stuffing full prompt+passages at info (debug only).
- Fail closed: exceptions in generate → results_only; exceptions in ES → fallback_keyword; exceptions in fallback → `mode=error` JSON.
- Keep functions small. Do not build a framework.

---

## 14. README contents (write this for humans)

- What the MVP is (unified search, main site UI, ES hybrid, optional LLM)
- Architecture diagram in mermaid (Visitor → UI → FastAPI → Elasticsearch; FastAPI → LLM; WP plugin → FastAPI)
- `docker compose up --build`
- `curl` example for lost passport
- How to enable summaries (`OPENAI_API_KEY`)
- How to install the WP plugin
- What is not included (VIP production, PDFs, all locales)

---

## 15. Architecture to implement (do not “simplify away” Elasticsearch)

```mermaid
flowchart LR
  visitor --> demoUI[Demo UI or WP plugin]
  demoUI --> api[FastAPI Search API]
  api --> es[Elasticsearch 8<br/>mvp_chunks BM25 + knn]
  api --> llm[OpenAI-compatible LLM]
  api --> catalog[actions.json]
  seed[pages.json] --> api
```

WordPress VIP production would keep this same API beside WordPress. The MVP **is** that API + demo UI + plugin stub.

---

## 16. When you are finished

Print:

- How to run
- Example request/response for the lost-passport query
- List of files created
- Anything skipped (must be empty unless a dependency was missing)

Do not implement Use Case 2. Do not add a chatbot widget. Do not skip Elasticsearch.
)
