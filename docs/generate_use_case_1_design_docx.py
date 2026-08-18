#!/usr/bin/env python3
"""Generate the Use Case 1 Word design document."""

from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


NAVY = RGBColor(0x0B, 0x2E, 0x4A)
ACCENT = RGBColor(0x0F, 0x5F, 0x8A)
DARK = RGBColor(0x22, 0x22, 0x22)
MUTED = RGBColor(0x44, 0x44, 0x44)


def set_run_font(run, size=11, bold=False, color=DARK, name="Calibri"):
    run.font.name = name
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    r = run._element
    rPr = r.get_or_add_rPr()
    rFonts = rPr.get_or_add_rFonts()
    rFonts.set(qn("w:eastAsia"), name)


def shade_cell(cell, hex_color: str):
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), hex_color)
    shd.set(qn("w:val"), "clear")
    tcPr.append(shd)


def set_cell_text(cell, text, bold=False, color=DARK, size=10):
    cell.text = ""
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.space_before = Pt(0)
    run = p.add_run(text)
    set_run_font(run, size=size, bold=bold, color=color)


def add_heading_styled(doc, text, level=1):
    h = doc.add_heading(text, level=level)
    for run in h.runs:
        run.font.color.rgb = NAVY if level == 1 else ACCENT
        run.font.name = "Calibri"
    return h


def add_para(doc, text, *, bold=False, size=11, space_after=8, italic=False):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
    run = p.add_run(text)
    set_run_font(run, size=size, bold=bold)
    run.italic = italic
    return p


def add_bullet(doc, text, level=0):
    p = doc.add_paragraph(style="List Bullet")
    p.clear()
    p.paragraph_format.left_indent = Inches(0.25 + 0.25 * level)
    p.paragraph_format.space_after = Pt(3)
    run = p.add_run(text)
    set_run_font(run, size=11)
    return p


def add_table(doc, headers, rows, col_widths=None):
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.style = "Table Grid"
    table.autofit = True
    for i, h in enumerate(headers):
        set_cell_text(table.rows[0].cells[i], h, bold=True, color=RGBColor(255, 255, 255), size=10)
        shade_cell(table.rows[0].cells[i], "0B2E4A")
    for r_i, row in enumerate(rows):
        for c_i, val in enumerate(row):
            set_cell_text(table.rows[r_i + 1].cells[c_i], val, size=10)
            if r_i % 2 == 1:
                shade_cell(table.rows[r_i + 1].cells[c_i], "F3F7FA")
    if col_widths:
        for row in table.rows:
            for i, w in enumerate(col_widths):
                row.cells[i].width = Inches(w)
    doc.add_paragraph()
    return table


def add_code_block(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(10)
    p.paragraph_format.left_indent = Inches(0.15)
    run = p.add_run(text)
    set_run_font(run, size=9, name="Consolas", color=RGBColor(0x1A, 0x1A, 0x1A))
    pPr = p._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), "EEF2F5")
    shd.set(qn("w:val"), "clear")
    pPr.append(shd)
    return p


def build():
    doc = Document()

    section = doc.sections[0]
    section.top_margin = Inches(0.9)
    section.bottom_margin = Inches(0.9)
    section.left_margin = Inches(1.0)
    section.right_margin = Inches(1.0)

    footer = section.footer
    fp = footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = fp.add_run(
        "Use Case 1 — AI-Powered Global Website Search  |  Confidential  |  Design specification"
    )
    set_run_font(r, size=8, color=MUTED)

    # Cover
    kicker = doc.add_paragraph()
    kicker.alignment = WD_ALIGN_PARAGRAPH.LEFT
    kr = kicker.add_run("KPI AI USE CASE 1  ·  DESIGN SPECIFICATION")
    set_run_font(kr, size=12, bold=True, color=ACCENT)

    title = doc.add_paragraph()
    tr = title.add_run(
        "AI-Powered Global Website Search\n"
        "Unified Elasticsearch, embeddings, data pipelines,\n"
        "and a globally pluggable chat search interface"
    )
    set_run_font(tr, size=26, bold=True, color=NAVY)

    add_para(
        doc,
        "WordPress VIP  ·  Single repository, multiple sites (multisite network)  ·  "
        "One search platform  ·  One Elasticsearch cluster",
        italic=True,
        size=12,
        space_after=6,
    )
    add_para(
        doc,
        "Status: Design for implementation  |  Audience: engineering, content, architecture, KPI owners  |  "
        "Version: 1.0",
        size=10,
        space_after=18,
    )

    add_heading_styled(doc, "1. Purpose and locked decisions", 1)
    add_para(
        doc,
        "This document specifies how visitors on any public WordPress VIP site in the network can search "
        "across all participating sites using natural language, receive relevant results, a grounded summary, "
        "and suggested next actions, through a chat-style search panel that can be plugged into any site or page.",
    )
    add_para(doc, "Locked decisions", bold=True, space_after=4)
    add_bullet(
        doc,
        "Estate: one WordPress VIP Git repository containing multiple sites (WordPress multisite). "
        "New sites are added in the same network, not as new repositories.",
    )
    add_bullet(
        doc,
        "Search is unified: one Elasticsearch cluster holds content from all indexed sites. "
        "Each document is tagged with site_id, blog_id, and canonical URL.",
    )
    add_bullet(
        doc,
        "The visitor-facing experience is a globally pluggable chat search screen (panel / overlay / block), "
        "not a classic keyword-only box and not an unbounded multi-turn chatbot with tools and memory.",
    )
    add_bullet(
        doc,
        "The chat UI can be rendered on any network site (header, block, shortcode, or theme slot). "
        "Themes only place the component; they do not fork the JavaScript.",
    )
    add_bullet(
        doc,
        "Clicks always open the owning site’s canonical URL. Page bodies are not copied onto a hub site.",
    )
    add_bullet(
        doc,
        "AI summaries are grounded in retrieved passages only. Next actions come from a controlled catalog, "
        "never invented URLs.",
    )
    add_bullet(
        doc,
        "WordPress remains the content system of record. Elasticsearch, embeddings, and the LLM run in a "
        "Search Platform beside VIP — not inside the PHP request.",
    )

    add_heading_styled(doc, "2. Scope", 1)
    add_heading_styled(doc, "2.1 In scope", 2)
    add_table(
        doc,
        ["Capability", "Description"],
        [
            [
                "Unified hybrid search",
                "Keyword (BM25) plus semantic (kNN on embeddings) across all indexed network sites.",
            ],
            [
                "Chat search screen",
                "Pluggable conversational UI: query, grounded answer, citations, next actions, result list.",
            ],
            [
                "Global embed",
                "Same component on any site: Gutenberg block, shortcode, header slot, optional floating launcher.",
            ],
            [
                "Data pipelines",
                "Publish-time notify, full reindex, nightly repair, delete on unpublish/trash.",
            ],
            [
                "Elasticsearch",
                "Primary retrieval engine: pages index + chunks index with dense_vector.",
            ],
            [
                "Embeddings",
                "Chunk and query vectors in Elasticsearch; same model at ingest and query time.",
            ],
            [
                "Grounded generation",
                "Optional LLM summary with citations; suppressed when evidence is weak.",
            ],
            [
                "Next actions",
                "0–3 catalog actions (apply, download, contact, book, read) mapped to real URLs.",
            ],
        ],
    )
    add_heading_styled(doc, "2.2 Out of scope", 2)
    add_bullet(doc, "Use Case 2 (GEO / AI crawler visibility), except that cleaner content helps this index.")
    add_bullet(doc, "Authenticated portal data, case status, payments, or other live transactional systems.")
    add_bullet(doc, "PDF ingest in the first slice (optional later).")
    add_bullet(doc, "Training or fine-tuning a custom foundation model.")
    add_bullet(doc, "A free-form website chatbot that answers from general knowledge or holds session memory.")
    add_bullet(doc, "One Elasticsearch cluster (or plugin fork) per WordPress site.")

    add_heading_styled(doc, "3. Architecture overview", 1)
    add_para(
        doc,
        "There are exactly two software surfaces: (1) a network-activated plugin in the existing VIP repository, "
        "and (2) a Search Platform (API, ingest workers, Elasticsearch, embeddings, optional LLM). "
        "The browser never holds Elasticsearch or LLM credentials. On every site, JavaScript talks only to that "
        "site’s WordPress REST proxy.",
    )
    add_para(doc, "Logical flow", bold=True, space_after=4)
    add_code_block(
        doc,
        "Visitor on ANY network site\n"
        "  → Pluggable chat search screen (block / shortcode / header / launcher)\n"
        "  → WordPress REST  GET/POST  /wp-json/unified-search/v1/query\n"
        "  → Search Connector plugin (API key, timeout 2.5s, feature flags)\n"
        "  → Search API\n"
        "       → Embed query\n"
        "       → Elasticsearch hybrid (BM25 + kNN) filtered by site_scope + locale\n"
        "       → Optional grounded LLM summary + citation check\n"
        "       → Action catalog matcher\n"
        "  → Chat screen renders summary, citations, actions, ranked results with site badges\n"
        "  → User opens canonical URL on the owning site",
    )
    add_para(doc, "Component map", bold=True, space_after=4)
    add_table(
        doc,
        ["Layer", "Component", "Where it lives"],
        [
            ["Presentation", "Chat search screen (pluggable)", "VIP plugin assets; rendered on any site"],
            ["WordPress", "REST proxy, settings, ingest hooks", "plugins/unified-ai-search (network-activated)"],
            ["WordPress", "Per-site themes", "Place the slot only; no search JS forks"],
            ["Platform", "Search API", "Cloud (FastAPI or equivalent)"],
            ["Platform", "Ingest / embed workers", "Same cloud"],
            ["Platform", "Site registry + action catalog", "Platform config / datastore"],
            ["Data", "Elasticsearch 8+ (pages + chunks)", "Elastic Cloud or approved cluster"],
            ["AI", "Embedding model", "Local model or approved embedding API"],
            ["AI", "Chat/completions LLM", "Approved vendor; optional for results-only mode"],
            ["Fallback", "WP_Query on current blog", "Plugin, if Search API is down"],
        ],
    )

    add_heading_styled(doc, "4. Data pipelines", 1)
    add_para(
        doc,
        "All content movement is pipeline-based. WordPress does not write to Elasticsearch directly. "
        "The Search Platform is the only writer to the cluster. Pipelines are idempotent and keyed by "
        "site_id + canonical_url (and chunk_id for passages).",
    )

    add_heading_styled(doc, "4.1 Pipeline A — Full crawl / reindex (bootstrap and repair)", 2)
    add_para(
        doc,
        "Used for first load of a site, nightly repair, and after mapping or embedding-model changes "
        "(full reindex required if vector dimensions change).",
    )
    add_bullet(doc, "Trigger: POST /ingest/reindex { site_id } or scheduled nightly job per index_enabled site.")
    add_bullet(doc, "Read site registry: base_url, content_types, locale_default, blog_id.")
    add_bullet(
        doc,
        "Fetch public WordPress REST for that mapped domain: /wp-json/wp/v2/{type}?status=publish, paginated.",
    )
    add_bullet(doc, "Filter out drafts, private, password, noindex, and disallowed CPTs.")
    add_bullet(doc, "Clean HTML (strip chrome, scripts, cookie banners); keep title, headings, body, excerpt.")
    add_bullet(doc, "Upsert one page document; split body into chunks; embed each chunk; bulk index.")
    add_bullet(
        doc,
        "Reindex of one site: delete-by-query on that site_id, then reload — other sites in the cluster are untouched.",
    )
    add_table(
        doc,
        ["Stage", "Input", "Output"],
        [
            ["Discover", "Registry row", "REST endpoints for one site"],
            ["Extract", "WP REST JSON", "Raw title, HTML, link, modified"],
            ["Transform", "HTML", "Plain text, headings, locale, content_type"],
            ["Chunk", "Page text", "Overlapping passages (~500 chars, 80 overlap)"],
            ["Embed", "Chunk text", "dense_vector (same dims as mapping)"],
            ["Load", "Page + chunk docs", "Elasticsearch pages + chunks indexes"],
        ],
    )

    add_heading_styled(doc, "4.2 Pipeline B — Incremental publish (near-real-time)", 2)
    add_para(
        doc,
        "Keeps the unified index fresh when editors publish on any site in the network. "
        "WordPress hooks already run in the current blog context on multisite.",
    )
    add_bullet(
        doc,
        "Triggers on the current site: save_post, transition_post_status, before_delete_post "
        "(skip autosave and revisions).",
    )
    add_bullet(
        doc,
        "If that blog has index_this_site enabled, the plugin POSTs /ingest/notify with "
        "site_id, blog_id, post_id, canonical url, and event (publish | update | trash).",
    )
    add_bullet(
        doc,
        "The platform fetches that URL’s public REST representation (SSRF-safe: only registry base_url hosts), "
        "then upserts or deletes in both indexes.",
    )
    add_bullet(doc, "Notify failure must not block the editor save. Nightly Pipeline A heals drift.")
    add_para(doc, "Freshness target: publish-to-searchable under 15 minutes on the notify path.", italic=True)

    add_heading_styled(doc, "4.3 Pipeline C — Query-time retrieval and generation", 2)
    add_bullet(doc, "Chat screen sends the user utterance to the current site’s WP REST proxy.")
    add_bullet(doc, "Proxy forwards q, locale, origin_site_id, and site_scope (default: all search_enabled sites).")
    add_bullet(doc, "Search API embeds the query with the same embedding model used at ingest.")
    add_bullet(doc, "Elasticsearch runs BM25 and kNN (or two queries fused with Reciprocal Rank Fusion).")
    add_bullet(doc, "Hits collapse to canonical URL; top pages become the result list and the LLM passage set.")
    add_bullet(
        doc,
        "If evidence is strong: LLM produces a short summary using only those passages; citations are validated "
        "against passage URLs; invalid URLs are stripped; if none remain, no summary is shown.",
    )
    add_bullet(doc, "Action matcher attaches 0–3 catalog actions from retrieved URLs and intent keys.")
    add_bullet(doc, "Response modes: grounded | results_only | fallback_keyword | empty | error.")

    add_heading_styled(doc, "4.4 Pipeline D — Delete, unpublish, and site offboarding", 2)
    add_bullet(doc, "trash / unpublish / private: delete-by-query on site_id + post_id (pages and chunks).")
    add_bullet(doc, "Turn search_enabled off: site remains in ES but drops out of default site_scope.")
    add_bullet(doc, "Offboard: index_enabled false + delete-by-query site_id; chat UI can stay or set render=off.")

    add_heading_styled(doc, "4.5 Data contracts (pipeline payloads)", 2)
    add_para(doc, "Notify (WordPress → platform)", bold=True, space_after=4)
    add_code_block(
        doc,
        "{\n"
        '  "site_id": "services",\n'
        '  "blog_id": 7,\n'
        '  "post_id": 123,\n'
        '  "url": "https://services.example.com/passport/lost",\n'
        '  "event": "publish"\n'
        "}",
    )
    add_para(doc, "Indexed chunk (platform → Elasticsearch)", bold=True, space_after=4)
    add_code_block(
        doc,
        "{\n"
        '  "chunk_id": "services:a1b2c3d4:0",\n'
        '  "site_id": "services",\n'
        '  "blog_id": 7,\n'
        '  "site_label": "Services",\n'
        '  "canonical_url": "https://services.example.com/passport/lost",\n'
        '  "content_type": "page",\n'
        '  "locale": "en-GB",\n'
        '  "title": "Lost or stolen passport",\n'
        '  "heading": "What to do",\n'
        '  "body": "If your passport is lost or stolen...",\n'
        '  "embedding": [0.12, 0.04, "...384 dimensions..."]\n'
        "}",
    )

    add_heading_styled(doc, "5. Elasticsearch usage", 1)
    add_para(
        doc,
        "Elasticsearch is the primary retrieval engine for Use Case 1. "
        "VIP Enterprise Search (also Elasticsearch, but per WordPress site) is not the unified index. "
        "It remains available for WP admin / last-resort fallback. Do not federate per-site VIP ES from the browser.",
    )
    add_heading_styled(doc, "5.1 Cluster and indexes", 2)
    add_table(
        doc,
        ["Index", "Grain", "Role"],
        [
            [
                "{env}_pages",
                "One document per canonical URL",
                "Listing, filters, site facets, keyword fallback at page level",
            ],
            [
                "{env}_chunks",
                "One document per passage",
                "Hybrid retrieval: BM25 on text + kNN on embedding",
            ],
        ],
    )
    add_para(
        doc,
        "Environment prefixes (local_, staging_, prod_) prevent staging URLs from appearing in production search. "
        "Replica and shard counts follow Elastic Cloud sizing; local MVP uses 1 shard and 0 replicas.",
    )
    add_heading_styled(doc, "5.2 Mapping essentials (chunks)", 2)
    add_bullet(doc, "site_id, blog_id, content_type, locale, canonical_url: keyword (filters and collapse).")
    add_bullet(doc, "title, heading, body: text (BM25). Boost title^3, heading^2 at query time.")
    add_bullet(
        doc,
        "embedding: dense_vector, index true, cosine similarity. dims must match the embedding model "
        "(MVP: 384 for all-MiniLM-L6-v2). Changing the model requires a new mapping and full Pipeline A reindex.",
    )
    add_heading_styled(doc, "5.3 Query strategy (hybrid)", 2)
    add_para(
        doc,
        "Natural-language questions fail on keyword-only search. Official names, form numbers, and acronyms fail on "
        "vector-only search. Elasticsearch therefore always runs both:",
    )
    add_bullet(doc, "Lexical: multi_match BM25 on title, heading, body, filtered by locale and site_id list.")
    add_bullet(doc, "Semantic: kNN on embedding (k≈20, num_candidates≈50) with the same filters.")
    add_bullet(doc, "Fusion: Reciprocal Rank Fusion in the API (or ES RRF retriever on 8.x+), collapse to URL.")
    add_bullet(doc, "Optional rerank of the top N if eval shows a gain.")
    add_para(
        doc,
        "site_scope default is all registry sites with search_enabled=true. The chat UI may pass this_site=1 "
        "to restrict to origin_site_id. origin_site_id is always recorded for analytics even when scope is global.",
    )
    add_heading_styled(doc, "5.4 Operations", 2)
    add_bullet(doc, "Reindex one site without touching others (delete-by-query site_id + Pipeline A).")
    add_bullet(doc, "New public CPT: add to registry content_types and plugin allowlist, then reindex that site.")
    add_bullet(doc, "Do not create a new Elasticsearch cluster per WordPress site.")
    add_bullet(doc, "Monitor: indexing lag, query p95, kNN errors, disk, and document-count drift versus WP REST.")

    add_heading_styled(doc, "6. Embeddings", 1)
    add_para(
        doc,
        "Embeddings turn pages and user questions into vectors so Elasticsearch can retrieve by meaning "
        "(for example “I lost my passport and need to travel” matching “Lost or stolen passport”). "
        "They do not replace BM25; they sit beside it in the same cluster.",
    )
    add_heading_styled(doc, "6.1 What is embedded", 2)
    add_bullet(doc, "At ingest: each chunk, prefixed with “{title} — {heading}: {passage}” so context is in the vector.")
    add_bullet(doc, "At query time: the raw user utterance from the chat screen (after trim / length cap).")
    add_bullet(doc, "The same model and the same dimension must be used on both paths.")
    add_heading_styled(doc, "6.2 Model choice", 2)
    add_table(
        doc,
        ["Phase", "Model", "Notes"],
        [
            [
                "MVP / local",
                "sentence-transformers all-MiniLM-L6-v2 (384-d)",
                "Runs offline; good enough to prove hybrid search and the chat UI.",
            ],
            [
                "Production",
                "Approved organisational embedding API (Azure OpenAI, Bedrock, etc.)",
                "Must match data-residency policy. Lock dims in the ES mapping before first prod crawl.",
            ],
        ],
    )
    add_para(
        doc,
        "Do not add a second vector database (Pinecone, Weaviate, etc.) in v1. Elasticsearch dense_vector is the store.",
        italic=True,
    )
    add_heading_styled(doc, "6.3 Quality and safety", 2)
    add_bullet(doc, "Chunk size ~500 characters with ~80 overlap; heading-aware splits.")
    add_bullet(doc, "Do not embed navigation chrome or cookie banners.")
    add_bullet(doc, "Re-embed a page when its cleaned text changes; do not re-embed the whole corpus on every query.")
    add_bullet(doc, "Query embeddings are ephemeral (not stored as user PII). Ingest embeddings are content, not users.")
    add_bullet(
        doc,
        "If the embedder is down: BM25-only query still runs; chat screen stays in results_only or fallback_keyword.",
    )

    add_heading_styled(doc, "7. Globally pluggable chat search screen", 1)
    add_para(
        doc,
        "The visitor interface is a chat-style search screen that can be plugged into any site in the WordPress VIP "
        "network. It is the global “front door” for Use Case 1. It is not a general chatbot: it does not browse the "
        "open web, does not keep long-term memory, and does not invent services. Each user message is a search "
        "against the unified Elasticsearch index, followed by an optional grounded reply.",
    )
    add_heading_styled(doc, "7.1 Why a chat screen (not only a search box)", 2)
    add_bullet(doc, "KPI requires natural language, a summary, and suggested next actions — a chat layout fits that.")
    add_bullet(doc, "Users can refine (“what about a fast-track option?”) as a new grounded search, not as hidden state.")
    add_bullet(doc, "The same component works in the header, on landing pages, and as a floating launcher.")
    add_heading_styled(doc, "7.2 Pluggable placement (global on the site / network)", 2)
    add_para(
        doc,
        "One plugin, network-activated in the single VIP repo. Any site can render the chat screen without a new deploy "
        "of Search Platform code. Placement options (all required):",
    )
    add_table(
        doc,
        ["Interface", "How editors / engineers use it", "Typical use"],
        [
            [
                "PHP slot",
                "do_action( 'unified_search_box' ); in a header or footer template",
                "Global chrome on a site theme",
            ],
            [
                "Gutenberg block",
                "Block unified-search/chat-screen",
                "Landing pages, help hubs, full-site editing headers",
            ],
            [
                "Shortcode",
                "[unified_ai_search]",
                "Classic content and widgets",
            ],
            [
                "Floating launcher",
                "Per-site flag render=launcher",
                "Persistent “Ask” button on every page of that site",
            ],
        ],
    )
    add_para(
        doc,
        "Network default can enable a launcher on all sites; each blog can set render to header, launcher, "
        "shortcode_only, or off. Themes may change CSS variables (--unified-search-accent, background, radius) "
        "but must not replace the chat client JavaScript.",
    )
    add_heading_styled(doc, "7.3 Screen layout", 2)
    add_code_block(
        doc,
        "┌─────────────────────────────────────────────┐\n"
        "│  Ask us  ·  Searching all sites             │\n"
        "│  [ This site only ]                         │\n"
        "├─────────────────────────────────────────────┤\n"
        "│  User: I lost my passport and need to fly   │\n"
        "│                                             │\n"
        "│  Assistant (grounded):                      │\n"
        "│  Report the loss and apply for a replacement│\n"
        "│  before you travel.  [Lost passport ↗]      │\n"
        "│                                             │\n"
        "│  Next: [Report lost passport] [Contact]     │\n"
        "│                                             │\n"
        "│  Sources                                    │\n"
        "│  • Lost or stolen passport     [Services]   │\n"
        "│  • Replacement times           [Help]       │\n"
        "│  • Contact passport support    [Main]       │\n"
        "│                                             │\n"
        "│  AI summary is guidance. Official page wins.│\n"
        "├─────────────────────────────────────────────┤\n"
        "│  [ Ask another question…            Send ]  │\n"
        "└─────────────────────────────────────────────┘",
    )
    add_heading_styled(doc, "7.4 Behavioural rules for the chat UI", 2)
    add_table(
        doc,
        ["Condition", "What the chat screen shows"],
        [
            ["Strong retrieval", "Grounded assistant message + citation chips + 0–3 actions + source list"],
            ["Weak retrieval", "No generated answer; ranked sources only (results_only)"],
            ["Zero hits", "Empty state + catalog shortcuts (contact / browse) if configured"],
            ["LLM timeout or no key", "Sources only; do not fake a chat reply"],
            ["Search API down", "fallback_keyword from current blog WP_Query; banner: “Showing this site only”"],
            ["High-risk page", "Excluded from passage list; may still appear as a source link if retrieved"],
        ],
    )
    add_bullet(doc, "Each “turn” is a new /search call. Optional: show the last 3 user questions in the panel for UX only; they are not sent as unconstrained chat history to the LLM unless explicitly added as the current query context, and passages still gate the answer.")
    add_bullet(doc, "JavaScript calls only /wp-json/unified-search/v1/query on the current host.")
    add_bullet(doc, "No Elasticsearch URL, no LLM API key, and no platform key in the browser.")
    add_heading_styled(doc, "7.5 Front-end technical contract", 2)
    add_para(doc, "WordPress REST request (from the chat screen)", bold=True, space_after=4)
    add_code_block(
        doc,
        "POST /wp-json/unified-search/v1/query\n"
        '{ "q": "I lost my passport and need to travel next week",\n'
        '  "this_site": false }',
    )
    add_para(doc, "Plugin → Search API (server side)", bold=True, space_after=4)
    add_code_block(
        doc,
        "{\n"
        '  "q": "I lost my passport and need to travel next week",\n'
        '  "locale": "en-GB",\n'
        '  "origin_site_id": "help",\n'
        '  "site_scope": ["main", "services", "help"],\n'
        '  "features": { "summary": true, "actions": true }\n'
        "}",
    )
    add_para(
        doc,
        "The JSON response shape (mode, summary, citations, actions, results, disclaimer) is unchanged "
        "whether the UI is a header field or a chat panel — the chat screen is a presentation of the same API.",
    )

    add_heading_styled(doc, "8. WordPress VIP packaging (single repo, many sites)", 1)
    add_bullet(doc, "Plugin path: plugins/unified-ai-search or client-mu-plugins/; network-activate.")
    add_bullet(doc, "Network config (once): UNIFIED_SEARCH_API_URL, UNIFIED_SEARCH_API_KEY (VIP env, not Git).")
    add_bullet(
        doc,
        "Per blog: site_id (slug), index on/off, render mode (off | header | launcher | shortcode_only), site_label.",
    )
    add_bullet(doc, "origin_site_id = current blog’s site_id from get_current_blog_id().")
    add_bullet(
        doc,
        "New site: Network Admin Add Site → registry row → Pipeline A reindex → place chat slot in that theme "
        "or enable launcher → search_enabled true. No new Git repository and no new Elasticsearch cluster.",
    )

    add_heading_styled(doc, "9. Security, privacy, and fallback", 1)
    add_bullet(doc, "Public content only in Elasticsearch. No password or private posts.")
    add_bullet(doc, "Ingest fetch allowlisted to registry base_url hosts (SSRF).")
    add_bullet(doc, "Rate-limit /search per IP and origin_site_id.")
    add_bullet(doc, "Redact emails, phones, and IDs in query logs per legal policy.")
    add_bullet(doc, "Retrieved HTML is untrusted; the LLM system prompt is not taken from page content.")
    add_bullet(doc, "Accessibility: keyboard, focus, screen readers; sources list always present if a summary is shown.")
    add_bullet(
        doc,
        "Degradation: embedder down → BM25 only; LLM down → results_only; API down → current-site WP_Query; "
        "never a blank header or dead launcher.",
    )

    add_heading_styled(doc, "10. Dependency order of components", 1)
    add_para(doc, "Implement bottom-up. Do not ship the chat screen before hybrid retrieval works via API.", italic=True)
    add_table(
        doc,
        ["Order", "Component", "Depends on"],
        [
            ["0", "WordPress VIP multisite + public REST", "Existing estate"],
            ["1", "Elasticsearch cluster + embedding model", "Infrastructure and model dims"],
            ["2", "Site registry (+ action catalog in parallel)", "Site list from WordPress"],
            ["3", "Ingest pipelines A/B (chunk, embed, load)", "0, 1, 2"],
            ["4", "Search API hybrid retrieval (Pipeline C without LLM)", "Filled Elasticsearch"],
            ["5", "Grounded summarizer + action matcher", "4 + catalog + LLM vendor"],
            ["6", "WP plugin proxy, flags, notify hooks", "4"],
            ["7", "Pluggable chat search screen", "6"],
            ["8", "Theme / launcher placement on each site", "7"],
            ["9", "Analytics (origin_site_id, mode, clicks)", "7"],
        ],
    )

    add_heading_styled(doc, "11. Delivery slices", 1)
    add_table(
        doc,
        ["Slice", "Outcome"],
        [
            [
                "A — Retrieval",
                "Two network sites ingested; curl /search returns cross-site hits from Elasticsearch.",
            ],
            [
                "B — Chat UI",
                "Chat screen on both pilot sites; query on site B opens a site A URL; results_only is enough.",
            ],
            [
                "C — AI layer",
                "Grounded summaries, citations, catalog actions; weak evidence suppresses generation.",
            ],
            [
                "D — Network",
                "Launcher or header on remaining sites via flags; add-site runbook with no platform feature work.",
            ],
        ],
    )

    add_heading_styled(doc, "12. Definition of done", 1)
    add_bullet(doc, "One plugin in the single VIP repo, network-activated.")
    add_bullet(doc, "Chat search screen can be placed globally (slot, block, shortcode, launcher) on any network site.")
    add_bullet(doc, "One Elasticsearch cluster; documents for multiple blog_id values; hybrid BM25 + embeddings.")
    add_bullet(doc, "Pipelines A–D documented and running (reindex, notify, query, delete).")
    add_bullet(doc, "Query from a non-main site returns other sites’ URLs with badges.")
    add_bullet(doc, "Summaries only with validated citations; actions only from the catalog.")
    add_bullet(doc, "A third site can be added with Add Site + registry + reindex + enable chat UI.")
    add_bullet(doc, "Kill switches: per-site render off, summaries off, network API off.")

    add_heading_styled(doc, "13. Related detailed appendices (in repository)", 1)
    add_bullet(doc, "docs/use-case-1-end-to-end-implementation-guide.md — build order and runbooks.")
    add_bullet(doc, "docs/use-case-1-mvp-implementation-guide.md — API JSON, mapping, LLM prompt, tests.")
    add_bullet(doc, "docs/use-case-1-pluggable-vip-implementation-guide.md — VIP multisite packaging.")
    add_bullet(doc, "docs/use-case-1-ai-global-search-design-spec.md — full architecture specification.")

    add_heading_styled(doc, "14. Recommendation", 1)
    add_para(
        doc,
        "Implement unified search as a Search Platform centred on Elasticsearch hybrid retrieval and chunk embeddings, "
        "fed by WordPress REST ingest pipelines, and exposed on every network site through one pluggable chat search "
        "screen. Keep WordPress as CMS of record, keep generation strictly grounded, and onboard future sites through "
        "the registry — not through new search products.",
    )

    out = Path("/workspace/docs/Use-Case-1-AI-Global-Search-Design.docx")
    doc.save(out)
    print(out)


if __name__ == "__main__":
    build()
