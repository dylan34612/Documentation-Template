/**
 * Site-wide hybrid search (MiniSearch keyword + embedding cosine).
 * Opens with Ctrl/⌘ K or the nav search button.
 */
(function () {
    'use strict';

    const INDEX_NAME = 'search-index.json';
    const INDEX_JS_NAME = 'js/search-index-data.js';
    const MINISEARCH_LOCAL = 'js/minisearch.min.js';
    const MINISEARCH_CDN = 'https://cdn.jsdelivr.net/npm/minisearch@7.1.2/dist/umd/index.min.js';
    const MAX_RESULTS = 12;
    const RELATED_SHOW = 5;
    const ASK_TOP_HITS = 6;
    const ASK_TOP_SENTENCES = 5;
    const ASK_MODEL_ID = 'Xenova/LaMini-Flan-T5-248M';
    const ASK_TIMEOUT_MS = 45000;

    let indexData = null;
    let mini = null;
    let loadPromise = null;
    let embedderPromise = null;
    let selectedIdx = 0;
    let lastHits = [];
    let lastRelated = [];
    let focusZone = 'primary'; // primary | related
    let uiMode = 'search'; // search | ask
    let askAnswerMode = 'mixed'; // mixed | extractive | abstractive
    let askWorker = null;
    let askWorkerReady = false;
    let askWorkerFailed = false;
    let askReqId = 0;
    let askGeneratorMain = null;
    let lastAskTokens = null;
    const TRANSFORMERS_CDN = 'https://cdn.jsdelivr.net/npm/@xenova/transformers@2.17.2';
    const ASK_MODE_STORAGE_KEY = 'archdocs.siteAskAnswerMode';

    function loadAskAnswerMode() {
        try {
            let v = localStorage.getItem(ASK_MODE_STORAGE_KEY);
            if (v === 'auto') v = 'mixed'; // migrate former Auto → Mixed
            if (v === 'mixed' || v === 'extractive' || v === 'abstractive') return v;
        } catch (_) {
            /* ignore */
        }
        return 'mixed';
    }

    function saveAskAnswerMode(mode) {
        askAnswerMode = mode;
        try {
            localStorage.setItem(ASK_MODE_STORAGE_KEY, mode);
        } catch (_) {
            /* ignore */
        }
        syncAskAnswerModeUI();
    }

    function syncAskAnswerModeUI() {
        document.querySelectorAll('.site-ask-mode-btn').forEach((btn) => {
            const on = btn.getAttribute('data-ask-mode') === askAnswerMode;
            btn.classList.toggle('is-active', on);
            btn.setAttribute('aria-pressed', on ? 'true' : 'false');
        });
        const hint = document.getElementById('siteAskModeHint');
        if (hint) {
            if (askAnswerMode === 'extractive') {
                hint.textContent = 'Extractive — concatenate top evidence sentences.';
            } else if (askAnswerMode === 'abstractive') {
                hint.textContent = 'Abstractive — local LLM rewrite only (can be noisy on small models).';
            } else {
                hint.textContent =
                    'Hybrid (pointer-style) — copy distinct evidence spans and link them with light glue (no free-form LLM dump).';
            }
        }
        const footerAsk = document.getElementById('siteSearchFooterAsk');
        if (footerAsk) {
            const label = footerAsk.querySelector('[data-ask-footer-mode]');
            if (label) {
                label.textContent =
                    askAnswerMode === 'extractive'
                        ? 'Extractive answer'
                        : askAnswerMode === 'abstractive'
                          ? 'Abstractive answer'
                          : 'Hybrid pointer-style answer';
            }
        }
    }

    function assetsPrefix() {
        const script =
            document.querySelector('script[src*="search.js"]') ||
            document.querySelector('script[src*="navigation.js"]');
        if (!script) return 'assets/';
        return (script.getAttribute('src') || 'assets/js/search.js').replace(
            /js\/(?:search|navigation)\.js(\?.*)?$/i,
            ''
        );
    }

    function ensureSearchStylesheet() {
        if (document.querySelector('link[href*="search.css"]')) return;
        const link = document.createElement('link');
        link.rel = 'stylesheet';
        link.href = `${assetsPrefix()}css/search.css`;
        document.head.appendChild(link);
    }

    function loadScript(src) {
        return new Promise((resolve, reject) => {
            const s = document.createElement('script');
            s.src = src;
            s.async = true;
            s.onload = () => resolve();
            s.onerror = () => reject(new Error(`Failed to load script: ${src}`));
            document.head.appendChild(s);
        });
    }

    async function loadMiniSearch() {
        if (window.MiniSearch) return;
        const localSrc = `${assetsPrefix()}${MINISEARCH_LOCAL}`;
        try {
            await loadScript(localSrc);
            if (window.MiniSearch) return;
        } catch (_) {
            /* fall through to CDN */
        }
        await loadScript(MINISEARCH_CDN);
        if (!window.MiniSearch) throw new Error('Failed to load MiniSearch');
    }

    function attachIndex(data) {
        indexData = data;
        const pageMap = {};
        (indexData.pages || []).forEach((p) => {
            pageMap[p.path] = p;
        });
        indexData._pageMap = pageMap;
        mini = buildMiniSearch(pageMap);
        return indexData;
    }

    async function loadIndexData() {
        if (window.__SITE_SEARCH_INDEX__) {
            return window.__SITE_SEARCH_INDEX__;
        }

        // Prefer script payload — works for file://, Live Preview, and http.
        const jsSrc = `${assetsPrefix()}${INDEX_JS_NAME}`;
        try {
            await loadScript(jsSrc);
            if (window.__SITE_SEARCH_INDEX__) {
                return window.__SITE_SEARCH_INDEX__;
            }
        } catch (_) {
            /* try fetch next */
        }

        const jsonUrl = `${assetsPrefix()}${INDEX_NAME}`;
        try {
            const res = await fetch(jsonUrl);
            if (!res.ok) throw new Error(`Search index HTTP ${res.status}`);
            return await res.json();
        } catch (err) {
            const isFile = String(location.protocol || '').startsWith('file');
            if (isFile) {
                throw new Error(
                    'Search index could not load under file://. Ensure assets/js/search-index-data.js exists (run: python tools/build_search_index.py --keyword-only), or open via a local http server.'
                );
            }
            throw new Error(
                `Search index unavailable (${err && err.message ? err.message : 'fetch failed'}). Run: python tools/build_search_index.py`
            );
        }
    }

    function relUrl(path) {
        const prefix = assetsPrefix().replace(/assets\/?$/, '');
        return `${prefix}${path}`;
    }

    function dot(a, b) {
        let s = 0;
        const n = Math.min(a.length, b.length);
        for (let i = 0; i < n; i++) s += a[i] * b[i];
        return s;
    }

    function l2normalize(v) {
        let n = 0;
        for (let i = 0; i < v.length; i++) n += v[i] * v[i];
        n = Math.sqrt(n) || 1;
        return v.map((x) => x / n);
    }

    /** Lightweight bag-of-words embedding approx when query embedding unavailable.
     *  Uses mean of matching chunk embeddings weighted by term overlap — replaced
     *  by true query embedding via pseudo-query from best keyword hits + synonym expand.
     */
    function expandQuery(q, synonyms) {
        const lower = (q || '').toLowerCase();
        const tokens = lower.split(/[^a-z0-9_]+/).filter(Boolean);
        const extra = [];
        const syn = synonyms || {};
        const addSyn = (key) => {
            (syn[key] || []).forEach((s) => extra.push(s));
        };
        tokens.forEach((t) => {
            addSyn(t);
            Object.keys(syn).forEach((key) => {
                if (key === t) return;
                const compact = key.replace(/\s+/g, '');
                if (key.includes(t) || t.includes(compact)) addSyn(key);
            });
        });
        // Multi-word keys (e.g. "data quality", "test suite")
        Object.keys(syn).forEach((key) => {
            if (key.includes(' ') && lower.includes(key)) addSyn(key);
        });
        const expanded = [q, ...extra].join(' ');
        return { tokens, expanded, lower };
    }

    function intentBoostForPath(path, lowerQuery) {
        const boosts = (indexData && indexData.intent_boosts) || {};
        let boost = 0;
        Object.keys(boosts).forEach((intent) => {
            if (!lowerQuery.includes(intent)) return;
            (boosts[intent] || []).forEach((needle) => {
                if (path.includes(needle)) boost = Math.max(boost, 0.22);
            });
        });
        // Natural-language DQ / bronze↔gold validation phrasing
        const dqPhrase =
            /\b(dq|data quality|quality gate|reconcil|fidelity|validate|validation|ensure)\b/.test(
                lowerQuery
            );
        const layerPhrase = /\b(bronze|silver|gold|medallion|source)\b/.test(lowerQuery);
        if (dqPhrase && layerPhrase) {
            if (/automated-test-suite|audit-strategy|medallion-implementation/.test(path)) {
                boost = Math.max(boost, 0.28);
            }
        }
        return boost;
    }

    function estimateQueryEmbedding(expanded, chunks) {
        // Fallback when Transformers.js is unavailable: TF-weighted mean of
        // chunk embeddings that share terms (pseudo-relevance).
        const terms = new Set(
            expanded
                .toLowerCase()
                .split(/[^a-z0-9_]+/)
                .filter((t) => t.length > 2)
        );
        if (!terms.size || !chunks.length) return null;

        const acc = new Array(chunks[0].embedding.length).fill(0);
        let weight = 0;
        for (let i = 0; i < chunks.length; i++) {
            const c = chunks[i];
            const hay = `${c.heading || ''} ${c.text || ''}`.toLowerCase();
            let w = 0;
            terms.forEach((t) => {
                if (hay.includes(t)) w += 1;
            });
            if (w === 0) continue;
            w = w * w;
            const emb = c.embedding;
            for (let d = 0; d < emb.length; d++) acc[d] += emb[d] * w;
            weight += w;
            if (weight > 80) break;
        }
        if (weight === 0) return null;
        for (let d = 0; d < acc.length; d++) acc[d] /= weight;
        return l2normalize(acc);
    }

    function ensureQueryEmbedder() {
        if (embedderPromise) return embedderPromise;
        embedderPromise = import(TRANSFORMERS_CDN)
            .then(async ({ pipeline, env }) => {
                env.allowLocalModels = false;
                env.useBrowserCache = true;
                const extractor = await pipeline(
                    'feature-extraction',
                    'Xenova/all-MiniLM-L6-v2'
                );
                return async (text) => {
                    const out = await extractor(text, {
                        pooling: 'mean',
                        normalize: true,
                    });
                    return Array.from(out.data);
                };
            })
            .catch((err) => {
                console.warn('Site search: Transformers.js unavailable, using lexical semantic fallback', err);
                embedderPromise = null;
                return null;
            });
        return embedderPromise;
    }

    async function getQueryEmbedding(expanded) {
        const embed = await ensureQueryEmbedder();
        if (embed) {
            try {
                return await embed(expanded.slice(0, 512));
            } catch (err) {
                console.warn('Site search: query embed failed', err);
            }
        }
        return estimateQueryEmbedding(expanded, indexData.chunks || []);
    }

    function buildMiniSearch(pages) {
        const MiniSearch = window.MiniSearch;
        const ms = new MiniSearch({
            fields: ['title', 'heading', 'text', 'tags', 'description', 'breadcrumb'],
            storeFields: ['page_id', 'title', 'heading', 'text', 'domain', 'category', 'breadcrumb', 'path'],
            searchOptions: {
                boost: { title: 6, heading: 3, tags: 2.5, description: 2, breadcrumb: 1.5, text: 1 },
                fuzzy: 0.2,
                prefix: true,
            },
        });
        const docs = [];
        (indexData.chunks || []).forEach((ch) => {
            const page = pages[ch.page_id];
            if (!page) return;
            docs.push({
                id: ch.id,
                page_id: ch.page_id,
                path: page.path,
                title: page.title,
                heading: ch.heading || '',
                text: ch.text || '',
                tags: page.tags || '',
                description: page.description || '',
                breadcrumb: page.breadcrumb || '',
                domain: page.domain || '',
                category: page.category || '',
            });
        });
        ms.addAll(docs);
        return ms;
    }

    async function ensureIndex() {
        if (indexData && mini) return indexData;
        if (loadPromise) return loadPromise;

        loadPromise = (async () => {
            await loadMiniSearch();
            const data = await loadIndexData();
            return attachIndex(data);
        })().catch((err) => {
            loadPromise = null;
            throw err;
        });

        return loadPromise;
    }

    function normalizeScores(items, key) {
        if (!items.length) return;
        let max = 0;
        items.forEach((it) => {
            if (it[key] > max) max = it[key];
        });
        if (max <= 0) return;
        items.forEach((it) => {
            it[key] = it[key] / max;
        });
    }

    async function search(query) {
        const q = (query || '').trim();
        if (!q || !indexData || !mini) {
            return { hits: [], related: [] };
        }

        const { tokens, expanded, lower } = expandQuery(q, indexData.synonyms);
        const shortQuery = tokens.length <= 2 && q.length <= 12;

        const kwRaw = mini.search(expanded, {
            boost: { title: 6, heading: 3, tags: 2.5, description: 2, breadcrumb: 1.5, text: 1 },
            fuzzy: shortQuery ? 0.15 : 0.2,
            prefix: true,
        });

        const byPage = new Map();
        kwRaw.forEach((r) => {
            const pageId = r.page_id;
            const prev = byPage.get(pageId);
            const score = r.score || 0;
            if (!prev || score > prev.kw) {
                byPage.set(pageId, {
                    path: r.path,
                    title: r.title,
                    heading: r.heading,
                    snippet: (r.text || '').slice(0, 180),
                    domain: r.domain,
                    category: r.category,
                    breadcrumb: r.breadcrumb,
                    kw: score,
                    sem: 0,
                    reason: 'keyword',
                });
            }
        });

        // Prefer true query embedding on the raw question (not synonym soup).
        const qEmb = (await getQueryEmbedding(q)) || (await getQueryEmbedding(expanded));
        if (qEmb) {
            (indexData.chunks || []).forEach((ch) => {
                if (!ch.embedding) return;
                const sem = dot(qEmb, ch.embedding);
                if (sem < 0.22) return;
                const page = indexData._pageMap[ch.page_id];
                if (!page) return;
                const prev = byPage.get(ch.page_id);
                if (!prev) {
                    byPage.set(ch.page_id, {
                        path: page.path,
                        title: page.title,
                        heading: ch.heading,
                        snippet: (ch.text || '').slice(0, 180),
                        domain: page.domain,
                        category: page.category,
                        breadcrumb: page.breadcrumb,
                        kw: 0,
                        sem,
                        reason: 'semantic',
                    });
                } else if (sem > prev.sem) {
                    prev.sem = sem;
                    if (sem >= (prev.kw || 0) * 0.5) {
                        prev.snippet = (ch.text || '').slice(0, 180);
                        prev.heading = ch.heading;
                    }
                }
            });
            // Also score page-level embeddings (helps hub pages surface).
            (indexData.pages || []).forEach((page) => {
                if (!page.embedding) return;
                const sem = dot(qEmb, page.embedding);
                if (sem < 0.28) return;
                const prev = byPage.get(page.path);
                if (!prev) {
                    byPage.set(page.path, {
                        path: page.path,
                        title: page.title,
                        heading: page.title,
                        snippet: (page.body_preview || page.description || '').slice(0, 180),
                        domain: page.domain,
                        category: page.category,
                        breadcrumb: page.breadcrumb,
                        kw: 0,
                        sem,
                        reason: 'semantic',
                    });
                } else {
                    prev.sem = Math.max(prev.sem || 0, sem);
                }
            });
        }

        const hits = Array.from(byPage.values());
        normalizeScores(hits, 'kw');
        normalizeScores(hits, 'sem');

        const wSem = shortQuery ? 0.35 : 0.55;
        const wKw = 1 - wSem;
        hits.forEach((h) => {
            const intent = intentBoostForPath(h.path, lower);
            h.score = wKw * (h.kw || 0) + wSem * (h.sem || 0) + intent;
            if (intent > 0 && (h.sem || 0) > 0.01) h.reason = 'hybrid';
            else if ((h.kw || 0) > 0.01 && (h.sem || 0) > 0.01) h.reason = 'hybrid';
            else if ((h.sem || 0) >= (h.kw || 0)) h.reason = 'semantic';
            else h.reason = 'keyword';
        });
        hits.sort((a, b) => b.score - a.score);
        const top = hits.slice(0, MAX_RESULTS);

        let related = [];
        if (top[0] && indexData.related) {
            related = (indexData.related[top[0].path] || [])
                .filter((r) => !top.some((h) => h.path === r.path))
                .slice(0, RELATED_SHOW);
        }

        return { hits: top, related };
    }

    function escapeHtml(s) {
        return String(s || '')
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;');
    }

    function reasonLabel(reason) {
        if (reason === 'semantic') return 'Related';
        if (reason === 'hybrid') return 'Match';
        return 'Keyword';
    }

    function splitSentences(text) {
        const cleaned = String(text || '').replace(/\s+/g, ' ').trim();
        if (!cleaned) return [];
        return cleaned
            .split(/(?<=[.!?])\s+(?=[A-Z0-9"'])/)
            .map((s) => s.trim())
            .filter((s) => s.length >= 40 && s.length <= 420);
    }

    function chunksForPage(path) {
        return (indexData.chunks || []).filter((c) => c.page_id === path);
    }

    /** how/ensure/validate… vs what-is/overview — used only as a soft ranking prior */
    function questionStyle(lowerQuery) {
        if (
            /\b(how|ensure|enforce|validate|validation|verify|test|measure|check|configure|implement|wire|run|detect|monitor)\b/.test(
                lowerQuery
            )
        ) {
            return 'procedural';
        }
        if (/\b(what is|what's|overview|explain|why|architecture of|definition)\b/.test(lowerQuery)) {
            return 'definitional';
        }
        return 'general';
    }

    function proceduralPathPrior(path) {
        const p = path || '';
        if (/\/implementation\/|checklist|audit|recon|contract|test-suite|runbook|playbook/.test(p)) {
            return 0.12;
        }
        if (/\/architecture\/|theoretical|medallion-details/.test(p)) {
            return -0.06;
        }
        return 0;
    }

    function styleAffinity(sentence, style) {
        const s = (sentence || '').toLowerCase();
        const procedural =
            (s.match(
                /\b(check|compare|sample|run|test|gate|sla|probe|match|validate|verify|assert|fail|tolerance|job|notebook|step|measure|monitor|detect|enforce)\b/g
            ) || []).length;
        const definitional =
            (s.match(
                /\b(separation of concerns|principle|overview|provides a|is a|are a|philosophy|north star|clean separation)\b/g
            ) || []).length;
        if (style === 'procedural') return procedural * 0.07 - definitional * 0.1;
        if (style === 'definitional') return definitional * 0.05 - Math.max(0, procedural - 2) * 0.02;
        return procedural * 0.02;
    }

    function significantTerms(text) {
        return new Set(
            String(text || '')
                .toLowerCase()
                .split(/[^a-z0-9_]+/)
                .filter((t) => t.length > 3)
        );
    }

    async function extractiveAnswer(question, hits) {
        const qEmb = await getQueryEmbedding(question);
        const lowerQ = (question || '').toLowerCase();
        const style = questionStyle(lowerQ);
        const candidates = [];
        const topHits = (hits || []).slice(0, ASK_TOP_HITS);

        topHits.forEach((hit, hitIdx) => {
            const chunks = chunksForPage(hit.path);
            const texts = chunks.length
                ? chunks.map((c) => `${c.heading || ''} ${c.text}`)
                : [hit.snippet || hit.heading || ''];
            texts.forEach((text) => {
                splitSentences(text).forEach((sentence) => {
                    candidates.push({
                        sentence,
                        path: hit.path,
                        title: hit.title,
                        hitScore: hit.score || 0,
                        hitIdx,
                    });
                });
            });
        });

        if (!candidates.length) {
            return { sentences: [], confidence: 0 };
        }

        const qTerms = significantTerms(lowerQ);

        candidates.forEach((c) => {
            const sLower = c.sentence.toLowerCase();
            let lex = 0;
            qTerms.forEach((t) => {
                if (sLower.includes(t)) lex += 1;
            });
            c.lex = lex;
            c.styleBonus =
                styleAffinity(c.sentence, style) +
                (style === 'procedural' ? proceduralPathPrior(c.path) : 0);
            c.score =
                lex * 0.15 +
                0.03 * (ASK_TOP_HITS - c.hitIdx) +
                (c.hitScore || 0) * 0.1 +
                c.styleBonus;
        });
        candidates.sort((a, b) => b.score - a.score);
        const embedPool = candidates.slice(0, 36);

        const embedFn = await ensureQueryEmbedder();
        if (embedFn && qEmb) {
            for (let i = 0; i < embedPool.length; i++) {
                try {
                    const sEmb = await embedFn(embedPool[i].sentence.slice(0, 400));
                    embedPool[i].score =
                        dot(qEmb, sEmb) +
                        0.04 * (embedPool[i].lex || 0) +
                        (embedPool[i].styleBonus || 0);
                } catch (_) {
                    /* keep lexical score */
                }
            }
            embedPool.sort((a, b) => b.score - a.score);
            candidates.length = 0;
            embedPool.forEach((c) => candidates.push(c));
        } else {
            candidates.sort((a, b) => b.score - a.score);
        }

        // Keep diversity across pages; slightly favor higher-scoring pages.
        const picked = [];
        const perPage = {};
        for (let i = 0; i < candidates.length && picked.length < ASK_TOP_SENTENCES; i++) {
            const c = candidates[i];
            perPage[c.path] = (perPage[c.path] || 0) + 1;
            if (perPage[c.path] > 2) continue;
            if (picked.some((p) => p.sentence === c.sentence)) continue;
            picked.push(c);
        }

        const confidence = picked.length ? picked[0].score : 0;
        return { sentences: picked, confidence };
    }

    function formatExtractiveContext(sentences) {
        // Keep context short — long technical bullets make small T5s loop.
        return (sentences || [])
            .slice(0, 3)
            .map((s, i) => {
                const sent = String(s.sentence || '').replace(/\s+/g, ' ').trim().slice(0, 220);
                return `- [${i + 1}] ${s.title}: ${sent}`;
            })
            .join('\n');
    }

    function stitchExtractiveAnswer(sentences) {
        if (!sentences || !sentences.length) return '';
        return sentences
            .slice(0, 3)
            .map((s) => s.sentence.replace(/\s+/g, ' ').trim())
            .join(' ');
    }

    function looksLikeRefusal(text) {
        const t = String(text || '').toLowerCase();
        if (!t.trim()) return true;
        return (
            /does not (provide|contain|include)|no information|not enough information|cannot find|can't find|insufficient context|context (is )?(empty|insufficient)|i (do not|don't) know/.test(
                t
            ) && t.length < 280
        );
    }

    /** Detect degenerate loops like "matrix matrix is readable…" */
    function looksLikeDegenerate(text) {
        const t = String(text || '').replace(/\s+/g, ' ').trim();
        if (!t) return true;
        if (t.length < 40) return false;
        const words = t.toLowerCase().split(/[^a-z0-9]+/).filter(Boolean);
        if (words.length < 12) return false;
        // Repeated bigrams
        const bigrams = {};
        for (let i = 0; i < words.length - 1; i++) {
            const bg = `${words[i]} ${words[i + 1]}`;
            bigrams[bg] = (bigrams[bg] || 0) + 1;
        }
        const maxBg = Math.max(...Object.values(bigrams));
        if (maxBg >= 5) return true;
        // Same 6-gram window repeated
        for (let n = 4; n <= 8; n++) {
            for (let i = 0; i + n * 2 <= words.length; i++) {
                const a = words.slice(i, i + n).join(' ');
                const b = words.slice(i + n, i + n * 2).join(' ');
                if (a === b) return true;
            }
        }
        // Unique word ratio too low
        const unique = new Set(words).size;
        if (unique / words.length < 0.35 && words.length > 20) return true;
        return false;
    }

    function shouldKeepAbstractive(text) {
        return Boolean(text) && !looksLikeRefusal(text) && !looksLikeDegenerate(text);
    }

    function buildAskPrompt(question, context, mode) {
        // Flan/LaMini-style instruction — keep short; long prompts hurt small T5s.
        if (mode === 'mixed') {
            return (
                'In one or two short sentences, introduce how the evidence answers the question. ' +
                'Do not list bullets. Do not repeat phrases. Use only the evidence.\n\n' +
                `Evidence:\n${context}\n\n` +
                `Question: ${question}\n` +
                'Answer:'
            );
        }
        return (
            'Summarize the evidence into a short answer to the question. ' +
            'Write 2-3 fluent sentences (paraphrase; do not copy lists; do not repeat phrases). ' +
            'Use only the evidence.\n\n' +
            `Evidence:\n${context}\n\n` +
            `Question: ${question}\n` +
            'Answer:'
        );
    }

    function tokenizeForOverlap(text) {
        return new Set(
            String(text || '')
                .toLowerCase()
                .split(/[^a-z0-9_]+/)
                .filter((t) => t.length > 3)
        );
    }

    function jaccardOverlap(a, b) {
        const A = tokenizeForOverlap(a);
        const B = tokenizeForOverlap(b);
        if (!A.size || !B.size) return 0;
        let inter = 0;
        A.forEach((t) => {
            if (B.has(t)) inter += 1;
        });
        return inter / (A.size + B.size - inter);
    }

    function cleanPointerSpan(text) {
        let t = String(text || '').replace(/\s+/g, ' ').trim();
        // Drop checklist-y leading labels that read like raw table dumps.
        t = t.replace(/^(live medallion dq\s*l4\s*)/i, '');
        if (t.length > 220) t = t.slice(0, 217).trim() + '…';
        if (t && !/[.!?]$/.test(t)) t += '.';
        return t;
    }

    /**
     * Pointer-style composition (See et al. idea, without a trained pointer-generator):
     * - pointer: copy selected evidence spans
     * - generator: only closed-set glue phrases
     * - coverage: skip near-duplicate spans
     *
     * A full neural pointer-generator is not available in Transformers.js / browser.
     */
    function selectPointerSpans(sentences, maxSpans) {
        const picked = [];
        for (let i = 0; i < (sentences || []).length && picked.length < maxSpans; i++) {
            const s = sentences[i];
            const span = cleanPointerSpan(s.sentence);
            if (span.length < 35) continue;
            const dup = picked.some(
                (p) =>
                    jaccardOverlap(p.sentence, span) > 0.42 ||
                    (p.path === s.path && jaccardOverlap(p.sentence, span) > 0.28)
            );
            if (dup) continue;
            picked.push({
                path: s.path,
                title: s.title,
                sentence: span,
            });
        }
        return picked;
    }

    function pointerGlue(question, index, total) {
        const lower = (question || '').toLowerCase();
        const procedural = /\b(how|ensure|enforce|validate|verify|test|check|measure|configure|implement)\b/.test(
            lower
        );
        if (index === 0) {
            return procedural
                ? 'The docs point to these controls:'
                : 'The docs cover this as follows:';
        }
        if (index === total - 1 && total > 2) return 'Finally:';
        return 'Also:';
    }

    function composePointerAnswer(question, sentences) {
        const spans = selectPointerSpans(sentences, 3);
        if (!spans.length) return stitchExtractiveAnswer(sentences) || '';

        // Readable blocks: glue + copied span (pointer), with source — newlines for scanability.
        return spans
            .map((s, i) => {
                const glue = pointerGlue(question, i, spans.length);
                return `${glue}\n${s.sentence} — ${s.title}`;
            })
            .join('\n\n');
    }

    /** @deprecated kept for fallbacks — prefer composePointerAnswer for hybrid */
    function composeHybridAnswer(absText, sentences) {
        // Ignore LLM framing when it overlaps copied evidence (main cause of repetition).
        const pointer = composePointerAnswer('', sentences);
        if (!shouldKeepAbstractive(absText)) return pointer;
        const overlap = jaccardOverlap(absText, pointer);
        if (overlap > 0.22 || looksLikeDegenerate(absText)) return pointer;
        let frame = String(absText).replace(/\s+/g, ' ').trim();
        if (!/[.!?]$/.test(frame)) frame += '.';
        return pointer ? `${frame} ${pointer}` : frame;
    }

    function cleanGeneratedAnswer(text) {
        let t = String(text || '').trim();
        if (!t) return '';
        // Drop echoed prompt tails if the model repeats instructions.
        const answerMarker = t.match(/\bAnswer:\s*/i);
        if (answerMarker && answerMarker.index != null) {
            const after = t.slice(answerMarker.index + answerMarker[0].length).trim();
            if (after.length > 20) t = after;
        }
        t = t.replace(/^(sure[,.]?\s+|here(?:'s| is)\s+)/i, '').trim();
        return t;
    }

    function ensureAskWorker() {
        if (askWorker || askWorkerFailed) return askWorker;
        try {
            const url = `${assetsPrefix()}js/ask-worker.js`;
            askWorker = new Worker(url, { type: 'module' });
            askWorker.onmessage = (ev) => {
                const msg = ev.data || {};
                if (msg.type === 'status' && msg.status === 'model-ready') {
                    askWorkerReady = true;
                }
                const pending = ensureAskWorker._pending;
                if (pending && msg.id === pending.id) {
                    clearTimeout(pending.timer);
                    ensureAskWorker._pending = null;
                    if (msg.ok) pending.resolve(msg.text || '');
                    else pending.reject(new Error(msg.error || 'Abstractive failed'));
                }
            };
            askWorker.onerror = () => {
                askWorkerFailed = true;
                askWorker = null;
            };
            // Warm model in background
            askWorker.postMessage({ type: 'warmup', id: 'warmup' });
        } catch (_) {
            askWorkerFailed = true;
            askWorker = null;
        }
        return askWorker;
    }

    function generateViaWorker(question, context) {
        const worker = ensureAskWorker();
        if (!worker) return Promise.reject(new Error('Worker unavailable'));
        const id = `ask-${++askReqId}`;
        return new Promise((resolve, reject) => {
            const timer = setTimeout(() => {
                if (ensureAskWorker._pending && ensureAskWorker._pending.id === id) {
                    ensureAskWorker._pending = null;
                    reject(new Error('Abstractive timed out'));
                }
            }, ASK_TIMEOUT_MS);
            ensureAskWorker._pending = { id, resolve, reject, timer };
            worker.postMessage({ id, type: 'generate', question, context, mode: askAnswerMode });
        });
    }

    async function generateViaMainThread(question, context, mode) {
        if (!askGeneratorMain) {
            const mod = await import(TRANSFORMERS_CDN);
            mod.env.allowLocalModels = false;
            mod.env.useBrowserCache = true;
            askGeneratorMain = await mod.pipeline('text2text-generation', ASK_MODEL_ID);
        }
        const prompt = buildAskPrompt(question, context, mode || askAnswerMode);
        const out = await askGeneratorMain(prompt, {
            max_new_tokens: mode === 'mixed' ? 64 : 96,
            do_sample: false,
            repetition_penalty: 1.35,
            no_repeat_ngram_size: 3,
        });
        const raw = Array.isArray(out) ? out[0]?.generated_text || '' : String(out || '');
        return cleanGeneratedAnswer(raw);
    }

    async function generateAbstractive(question, context, mode) {
        const m = mode || askAnswerMode;
        try {
            return cleanGeneratedAnswer(await generateViaWorker(question, context));
        } catch (_) {
            return generateViaMainThread(question, context, m);
        }
    }

    function setMode(mode) {
        uiMode = mode === 'ask' ? 'ask' : 'search';
        const modal = document.getElementById('siteSearchModal');
        if (!modal) return;
        modal.dataset.mode = uiMode;
        modal.querySelectorAll('.site-search-tab').forEach((tab) => {
            const on = tab.getAttribute('data-mode') === uiMode;
            tab.classList.toggle('is-active', on);
            tab.setAttribute('aria-selected', on ? 'true' : 'false');
        });
        const input = document.getElementById('siteSearchInput');
        if (input) {
            input.placeholder =
                uiMode === 'ask'
                    ? 'Ask a question about the docs…'
                    : 'Search documentation…';
        }
        const searchPane = document.getElementById('siteSearchPane');
        const askPane = document.getElementById('siteAskPane');
        if (searchPane) searchPane.hidden = uiMode !== 'search';
        if (askPane) askPane.hidden = uiMode !== 'ask';
        const footerSearch = document.getElementById('siteSearchFooterSearch');
        const footerAsk = document.getElementById('siteSearchFooterAsk');
        if (footerSearch) footerSearch.hidden = uiMode !== 'search';
        if (footerAsk) footerAsk.hidden = uiMode !== 'ask';

        if (uiMode === 'ask') {
            // Keep Search DOM from leaking into the Ask view.
            const results = document.getElementById('siteSearchResults');
            const relatedWrap = document.getElementById('siteSearchRelatedWrap');
            const related = document.getElementById('siteSearchRelated');
            if (results) results.innerHTML = '';
            if (related) related.innerHTML = '';
            if (relatedWrap) relatedWrap.hidden = true;
            syncAskAnswerModeUI();
            if (askAnswerMode === 'abstractive') ensureAskWorker();
            const status = document.getElementById('siteSearchStatus');
            if (status && !(input && input.value.trim())) {
                status.textContent =
                    'Ask mode — Hybrid uses pointer-style copy+glue; Abstractive uses the local LLM';
            }
            if (input && input.value.trim()) runAsk(input.value);
        } else if (input) {
            runQuery(input.value);
        }
    }

    function evidenceListHtml(sentences, label) {
        if (!sentences || !sentences.length) return '';
        return (
            `<div class="site-ask-section-label">${escapeHtml(label)}</div><ul class="site-ask-evidence">` +
            sentences
                .map(
                    (s) => `
                <li>
                    <button type="button" class="site-ask-cite-link" data-path="${escapeHtml(s.path)}">${escapeHtml(s.title)}</button>
                    <span>${escapeHtml(s.sentence)}</span>
                </li>`
                )
                .join('') +
            '</ul>'
        );
    }

    function renderAskEmpty() {
        const abs = document.getElementById('siteAskAbstractive');
        const ext = document.getElementById('siteAskExtractive');
        const cites = document.getElementById('siteAskCitations');
        if (abs) {
                abs.innerHTML =
                '<p class="site-ask-placeholder">Ask a documentation question. <strong>Hybrid</strong> uses pointer-style copy from evidence; <strong>Abstractive</strong> uses the local LLM; <strong>Extractive</strong> stitches sentences.</p>';
        }
        if (ext) ext.innerHTML = '';
        if (cites) cites.innerHTML = '';
    }

    function renderAskResult({
        question,
        sentences,
        abstractive,
        absStatus,
        hits,
        layout,
        answerKind,
    }) {
        const abs = document.getElementById('siteAskAbstractive');
        const ext = document.getElementById('siteAskExtractive');
        const cites = document.getElementById('siteAskCitations');
        const mode = layout || askAnswerMode;
        const pill =
            answerKind ||
            (mode === 'mixed' ? 'hybrid' : mode === 'extractive' ? 'extractive' : 'abstractive');

        if (abs) {
            if (abstractive) {
                abs.innerHTML = `<div class="site-ask-section-label">Answer <span class="site-ask-pill">${escapeHtml(pill)}</span></div>
                    <p class="site-ask-answer">${escapeHtml(abstractive)}</p>`;
            } else if (absStatus) {
                abs.innerHTML = `<p class="site-ask-status">${escapeHtml(absStatus)}</p>`;
            } else if (sentences.length) {
                abs.innerHTML =
                    '<p class="site-ask-status">Composing answer…</p>';
            } else {
                abs.innerHTML =
                    '<p class="site-ask-placeholder">Not enough grounded context to answer. Try Search mode or rephrase.</p>';
            }
        }

        if (ext) {
            ext.innerHTML = sentences.length ? evidenceListHtml(sentences, 'Evidence') : '';
        }

        if (cites) {
            const seen = new Set();
            const links = [];
            (sentences || []).forEach((s) => {
                if (seen.has(s.path)) return;
                seen.add(s.path);
                links.push(s);
            });
            (hits || []).slice(0, 4).forEach((h) => {
                if (seen.has(h.path)) return;
                seen.add(h.path);
                links.push({ path: h.path, title: h.title });
            });
            cites.innerHTML =
                '<div class="site-ask-section-label">Sources</div><div class="site-ask-sources">' +
                links
                    .map(
                        (s) =>
                            `<button type="button" class="site-ask-source" data-path="${escapeHtml(s.path)}">${escapeHtml(s.title)}</button>`
                    )
                    .join('') +
                '</div>';
        }

        lastAskTokens = { question, sentences, hits };
        // Allow keyboard nav over sources via lastHits
        lastHits = (hits || []).slice(0, MAX_RESULTS);
        lastRelated = [];
        selectedIdx = 0;
        focusZone = 'primary';
    }

    async function runAsk(q) {
        const status = document.getElementById('siteSearchStatus');
        const question = (q || '').trim();
        if (!question) {
            if (status) status.textContent = 'Ask a documentation question';
            renderAskEmpty();
            return;
        }
        try {
            await ensureIndex();
            if (status) status.textContent = 'Retrieving relevant docs…';
            const { hits } = await search(question);
            if (!hits.length) {
                if (status) status.textContent = 'No matching docs';
                renderAskResult({
                    question,
                    sentences: [],
                    abstractive: null,
                    absStatus: 'No matching documentation found.',
                    hits: [],
                });
                return;
            }

            const { sentences, confidence } = await extractiveAnswer(question, hits);
            const weak = !sentences.length || confidence < 0.2;
            const extractiveFallback = stitchExtractiveAnswer(sentences);
            const mode = askAnswerMode;

            if (mode === 'mixed') {
                // Pointer-style hybrid: copy spans + glue only (no LLM — avoids duplicate framing).
                const pointer = composePointerAnswer(question, sentences) || extractiveFallback;
                renderAskResult({
                    question,
                    sentences,
                    abstractive: pointer,
                    answerKind: 'pointer',
                    absStatus: weak ? 'Low confidence — showing best matches only.' : null,
                    hits,
                });
                if (status) {
                    status.textContent = weak
                        ? 'Pointer answer (low confidence)'
                        : 'Answer ready (pointer hybrid)';
                }
                return;
            }

            // Extractive / abstractive modes
            renderAskResult({
                question,
                sentences,
                abstractive: extractiveFallback || null,
                answerKind: mode === 'extractive' ? 'extractive' : 'abstractive',
                absStatus: weak ? 'Low confidence — showing best matches only.' : null,
                hits,
            });

            if (weak || mode === 'extractive') {
                if (status) {
                    status.textContent = weak
                        ? 'Extractive answer (low confidence)'
                        : 'Answer ready (extractive)';
                }
                return;
            }

            if (status) status.textContent = 'Running local abstractive model…';

            const context = formatExtractiveContext(sentences);
            try {
                ensureAskWorker();
                const absText = await generateAbstractive(question, context, mode);
                const input = document.getElementById('siteSearchInput');
                if (input && input.value.trim() !== question) return;

                if (shouldKeepAbstractive(absText)) {
                    renderAskResult({
                        question,
                        sentences,
                        abstractive: absText,
                        answerKind: 'abstractive',
                        absStatus: null,
                        hits,
                    });
                    if (status) status.textContent = 'Answer ready (abstractive)';
                    return;
                }

                renderAskResult({
                    question,
                    sentences,
                    abstractive: extractiveFallback || absText || null,
                    answerKind: 'extractive',
                    absStatus: null,
                    hits,
                });
                if (status) {
                    status.textContent = looksLikeDegenerate(absText)
                        ? 'Abstractive was repetitive — showing extractive'
                        : 'Abstractive empty/refused — showing extractive';
                }
            } catch (err) {
                const input = document.getElementById('siteSearchInput');
                if (input && input.value.trim() !== question) return;
                renderAskResult({
                    question,
                    sentences,
                    abstractive: extractiveFallback || null,
                    answerKind: 'extractive',
                    absStatus: extractiveFallback
                        ? null
                        : 'Abstractive model unavailable — extractive evidence shown. (' +
                          (err.message || 'error') +
                          ')',
                    hits,
                });
                if (status) {
                    status.textContent = extractiveFallback
                        ? 'Answer ready (extractive — model error)'
                        : 'Extractive answer (abstractive unavailable)';
                }
            }
        } catch (err) {
            if (status) status.textContent = err.message || 'Ask failed';
            renderAskResult({
                question,
                sentences: [],
                abstractive: null,
                absStatus: err.message || 'Ask failed',
                hits: [],
            });
        }
    }

    function renderEntryPoints(listEl) {
        const eps = (indexData && indexData.entry_points) || [];
        listEl.innerHTML = eps
            .map(
                (ep, i) => `
            <li class="site-search-item${i === 0 ? ' is-selected' : ''}" data-path="${escapeHtml(ep.path)}" data-zone="primary" data-idx="${i}">
                <div class="site-search-item-main">
                    <span class="site-search-item-title">${escapeHtml(ep.title)}</span>
                    <span class="site-search-item-meta">${escapeHtml(ep.blurb || '')}</span>
                </div>
                <span class="site-search-badge">Start</span>
            </li>`
            )
            .join('');
        lastHits = eps.map((ep) => ({ path: ep.path, title: ep.title }));
        lastRelated = [];
        selectedIdx = 0;
        focusZone = 'primary';
    }

    function renderResults(hits, related) {
        const listEl = document.getElementById('siteSearchResults');
        const relatedEl = document.getElementById('siteSearchRelated');
        const relatedWrap = document.getElementById('siteSearchRelatedWrap');
        if (!listEl) return;

        lastHits = hits;
        lastRelated = related || [];
        selectedIdx = 0;
        focusZone = 'primary';

        if (!hits.length) {
            listEl.innerHTML = `<li class="site-search-empty">No matches. Try another phrase or browse entry points.</li>`;
            if (relatedWrap) relatedWrap.hidden = true;
            return;
        }

        listEl.innerHTML = hits
            .map((h, i) => {
                const meta = [h.domain, h.breadcrumb || h.category].filter(Boolean).join(' · ');
                const snip = h.heading && h.heading !== h.title ? `${h.heading} — ${h.snippet}` : h.snippet;
                return `
            <li class="site-search-item${i === 0 ? ' is-selected' : ''}" data-path="${escapeHtml(h.path)}" data-zone="primary" data-idx="${i}">
                <div class="site-search-item-main">
                    <span class="site-search-item-title">${escapeHtml(h.title)}</span>
                    <span class="site-search-item-meta">${escapeHtml(meta)}</span>
                    <span class="site-search-item-snip">${escapeHtml(snip)}</span>
                </div>
                <span class="site-search-badge site-search-badge-${escapeHtml(h.reason)}">${reasonLabel(h.reason)}</span>
            </li>`;
            })
            .join('');

        if (relatedWrap && relatedEl) {
            if (related.length) {
                relatedWrap.hidden = false;
                relatedEl.innerHTML = related
                    .map(
                        (r, i) => `
                    <li class="site-search-item" data-path="${escapeHtml(r.path)}" data-zone="related" data-idx="${i}">
                        <div class="site-search-item-main">
                            <span class="site-search-item-title">${escapeHtml(r.title)}</span>
                            <span class="site-search-item-meta">${escapeHtml(r.domain || 'Related')}</span>
                        </div>
                        <span class="site-search-badge">Related</span>
                    </li>`
                    )
                    .join('');
            } else {
                relatedWrap.hidden = true;
                relatedEl.innerHTML = '';
            }
        }
    }

    function currentList() {
        return focusZone === 'related' ? lastRelated : lastHits;
    }

    function updateSelection() {
        document.querySelectorAll('.site-search-item.is-selected').forEach((el) => {
            el.classList.remove('is-selected');
        });
        const sel = document.querySelector(
            `.site-search-item[data-zone="${focusZone}"][data-idx="${selectedIdx}"]`
        );
        if (sel) {
            sel.classList.add('is-selected');
            sel.scrollIntoView({ block: 'nearest' });
        }
    }

    function navigateTo(path) {
        if (!path) return;
        window.location.href = relUrl(path);
    }

    function activateSelected() {
        const list = currentList();
        const item = list[selectedIdx];
        if (item) navigateTo(item.path);
    }

    function ensureModal() {
        if (document.getElementById('siteSearchModal')) return;

        const overlay = document.createElement('div');
        overlay.id = 'siteSearchOverlay';
        overlay.className = 'site-search-overlay';
        overlay.hidden = true;

        const modal = document.createElement('div');
        modal.id = 'siteSearchModal';
        modal.className = 'site-search-modal';
        modal.hidden = true;
        modal.setAttribute('role', 'dialog');
        modal.setAttribute('aria-modal', 'true');
        modal.setAttribute('aria-label', 'Site search and ask');
        modal.dataset.mode = 'search';
        modal.innerHTML = `
            <div class="site-search-tabs" role="tablist" aria-label="Search mode">
                <button type="button" class="site-search-tab is-active" role="tab" data-mode="search" aria-selected="true">Search</button>
                <button type="button" class="site-search-tab" role="tab" data-mode="ask" aria-selected="false">Ask</button>
            </div>
            <div class="site-search-header">
                <input type="search" id="siteSearchInput" class="site-search-input"
                    placeholder="Search documentation…" autocomplete="off" spellcheck="false" />
                <kbd class="site-search-kbd">Esc</kbd>
            </div>
            <div id="siteSearchStatus" class="site-search-status" aria-live="polite"></div>
            <div id="siteSearchPane" class="site-search-pane">
                <ul id="siteSearchResults" class="site-search-list"></ul>
                <div id="siteSearchRelatedWrap" class="site-search-related-wrap" hidden>
                    <div class="site-search-related-label">Related docs</div>
                    <ul id="siteSearchRelated" class="site-search-list site-search-related-list"></ul>
                </div>
            </div>
            <div id="siteAskPane" class="site-ask-pane" hidden>
                <div class="site-ask-mode-bar" role="group" aria-label="Answer style">
                    <span class="site-ask-mode-label">Answer</span>
                    <button type="button" class="site-ask-mode-btn" data-ask-mode="mixed" aria-pressed="false">Hybrid</button>
                    <button type="button" class="site-ask-mode-btn" data-ask-mode="extractive" aria-pressed="false">Extractive</button>
                    <button type="button" class="site-ask-mode-btn" data-ask-mode="abstractive" aria-pressed="false">Abstractive</button>
                </div>
                <p id="siteAskModeHint" class="site-ask-mode-hint"></p>
                <div id="siteAskAbstractive" class="site-ask-abstractive"></div>
                <div id="siteAskExtractive" class="site-ask-extractive"></div>
                <div id="siteAskCitations" class="site-ask-citations"></div>
            </div>
            <div class="site-search-footer">
                <span id="siteSearchFooterSearch">
                    <span><kbd>↑</kbd><kbd>↓</kbd> navigate</span>
                    <span><kbd>Enter</kbd> open</span>
                    <span><kbd>Tab</kbd> related</span>
                </span>
                <span id="siteSearchFooterAsk" hidden>
                    <span><kbd>Enter</kbd> ask</span>
                    <span data-ask-footer-mode>Auto: abstractive → extractive fallback</span>
                </span>
                <span id="siteSearchBuiltAt" class="site-search-built"></span>
            </div>
        `;

        document.body.appendChild(overlay);
        document.body.appendChild(modal);

        overlay.addEventListener('click', closeSearch);
        modal.addEventListener('click', (e) => {
            const modeBtn = e.target.closest('.site-ask-mode-btn[data-ask-mode]');
            if (modeBtn) {
                saveAskAnswerMode(modeBtn.getAttribute('data-ask-mode'));
                const inputEl = document.getElementById('siteSearchInput');
                if (uiMode === 'ask' && inputEl && inputEl.value.trim()) {
                    runAsk(inputEl.value);
                }
                return;
            }
            const tab = e.target.closest('.site-search-tab[data-mode]');
            if (tab) {
                setMode(tab.getAttribute('data-mode'));
                return;
            }
            const cite = e.target.closest('[data-path]');
            if (cite && (cite.classList.contains('site-ask-source') || cite.classList.contains('site-ask-cite-link') || cite.classList.contains('site-search-item'))) {
                navigateTo(cite.getAttribute('data-path'));
            }
        });

        const input = document.getElementById('siteSearchInput');
        let debounceTimer = null;
        input.addEventListener('input', () => {
            clearTimeout(debounceTimer);
            debounceTimer = setTimeout(() => {
                if (uiMode === 'ask') runAsk(input.value);
                else runQuery(input.value);
            }, uiMode === 'ask' ? 280 : 120);
        });
        input.addEventListener('keydown', onInputKeydown);
        askAnswerMode = loadAskAnswerMode();
        syncAskAnswerModeUI();
        renderAskEmpty();
    }

    function onInputKeydown(e) {
        if (e.key === 'Escape') {
            e.preventDefault();
            closeSearch();
            return;
        }

        if (uiMode === 'ask') {
            if (e.key === 'Enter') {
                e.preventDefault();
                runAsk(document.getElementById('siteSearchInput').value);
            }
            return;
        }

        const list = currentList();
        if (e.key === 'ArrowDown') {
            e.preventDefault();
            if (!list.length) return;
            selectedIdx = Math.min(list.length - 1, selectedIdx + 1);
            updateSelection();
        } else if (e.key === 'ArrowUp') {
            e.preventDefault();
            if (!list.length) return;
            selectedIdx = Math.max(0, selectedIdx - 1);
            updateSelection();
        } else if (e.key === 'Enter') {
            e.preventDefault();
            activateSelected();
        } else if (e.key === 'Tab') {
            if (lastRelated.length) {
                e.preventDefault();
                if (focusZone === 'primary') {
                    focusZone = 'related';
                    selectedIdx = 0;
                } else {
                    focusZone = 'primary';
                    selectedIdx = 0;
                }
                updateSelection();
            }
        }
    }

    async function runQuery(q) {
        if (uiMode === 'ask') {
            return runAsk(q);
        }
        const status = document.getElementById('siteSearchStatus');
        try {
            await ensureIndex();
            if (!(q || '').trim()) {
                if (status) status.textContent = 'Suggested entry points';
                renderEntryPoints(document.getElementById('siteSearchResults'));
                const relatedWrap = document.getElementById('siteSearchRelatedWrap');
                if (relatedWrap) relatedWrap.hidden = true;
                return;
            }
            const { hits, related } = await search(q);
            if (status) {
                status.textContent = hits.length
                    ? `${hits.length} result${hits.length === 1 ? '' : 's'}`
                    : 'No results';
            }
            renderResults(hits, related);
        } catch (err) {
            if (status) {
                status.textContent = err.message || 'Search index unavailable';
            }
            const listEl = document.getElementById('siteSearchResults');
            if (listEl) {
                listEl.innerHTML = `<li class="site-search-empty">${escapeHtml(err.message || String(err))}</li>`;
            }
        }
    }

    async function openSearch(initialMode) {
        ensureSearchStylesheet();
        ensureModal();
        const overlay = document.getElementById('siteSearchOverlay');
        const modal = document.getElementById('siteSearchModal');
        const input = document.getElementById('siteSearchInput');
        const built = document.getElementById('siteSearchBuiltAt');
        overlay.hidden = false;
        modal.hidden = false;
        requestAnimationFrame(() => {
            overlay.classList.add('is-open');
            modal.classList.add('is-open');
        });
        input.value = '';
        input.focus();
        const status = document.getElementById('siteSearchStatus');
        if (status) status.textContent = 'Loading index…';
        try {
            await ensureIndex();
            if (built && indexData.built_at) {
                const d = new Date(indexData.built_at);
                built.textContent = `Index ${d.toLocaleString()}`;
            }
            setMode(initialMode === 'ask' ? 'ask' : 'search');
            if (uiMode === 'ask') renderAskEmpty();
            ensureAskWorker();
        } catch (err) {
            if (status) {
                status.textContent = err.message || 'Search index unavailable';
            }
            const listEl = document.getElementById('siteSearchResults');
            if (listEl) {
                listEl.innerHTML = `<li class="site-search-empty">${escapeHtml(err.message || String(err))}</li>`;
            }
        }
    }

    function closeSearch() {
        const overlay = document.getElementById('siteSearchOverlay');
        const modal = document.getElementById('siteSearchModal');
        if (!modal) return;
        overlay.classList.remove('is-open');
        modal.classList.remove('is-open');
        setTimeout(() => {
            overlay.hidden = true;
            modal.hidden = true;
        }, 150);
    }

    function ensureSearchButton() {
        const nav = document.querySelector('nav');
        if (!nav) return;
        let actions = nav.querySelector('.nav-actions');
        if (!actions) {
            actions = document.createElement('div');
            actions.className = 'nav-actions';
            nav.appendChild(actions);
        }
        if (actions.querySelector('.search-icon')) return;

        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'search-icon link-icon';
        btn.title = 'Search (Ctrl/⌘ K)';
        btn.setAttribute('aria-label', 'Open site search');
        btn.innerHTML =
            '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7"></circle><path d="M20 20l-3.5-3.5"></path></svg>';
        const quick = actions.querySelector('.link-icon:not(.search-icon)');
        if (quick) actions.insertBefore(btn, quick);
        else actions.appendChild(btn);
        btn.addEventListener('click', (e) => {
            e.preventDefault();
            openSearch();
        });
    }

    function init() {
        askAnswerMode = loadAskAnswerMode();
        ensureSearchStylesheet();
        ensureSearchButton();
        // Warm-fetch index + embedding model in background
        ensureIndex().catch(() => {});
        ensureQueryEmbedder();

        document.addEventListener('keydown', (e) => {
            const isK = e.key === 'k' || e.key === 'K';
            if (isK && (e.metaKey || e.ctrlKey)) {
                e.preventDefault();
                const modal = document.getElementById('siteSearchModal');
                if (modal && !modal.hidden && modal.classList.contains('is-open')) closeSearch();
                else openSearch();
            }
        });
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }

    window.openSiteSearch = openSearch;
    window.openSiteAsk = function () {
        openSearch('ask');
    };
    window.closeSiteSearch = closeSearch;
})();
