/**
 * Web Worker: local abstractive rewrite via Transformers.js (no API).
 * Message in:  { id, type: 'generate'|'warmup', question, context, mode? }
 * Message out: { id, ok, text?, error?, status? }
 */
import { pipeline, env } from 'https://cdn.jsdelivr.net/npm/@xenova/transformers@2.17.2';

env.allowLocalModels = false;
env.useBrowserCache = true;

const MODEL_ID = 'Xenova/LaMini-Flan-T5-248M';
let generator = null;
let loading = null;

async function ensureGenerator() {
    if (generator) return generator;
    if (loading) return loading;
    loading = (async () => {
        self.postMessage({ type: 'status', status: 'loading-model' });
        generator = await pipeline('text2text-generation', MODEL_ID);
        self.postMessage({ type: 'status', status: 'model-ready' });
        return generator;
    })().catch((err) => {
        loading = null;
        throw err;
    });
    return loading;
}

function buildPrompt(question, context, mode) {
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

function cleanGeneratedAnswer(text) {
    let t = String(text || '').trim();
    if (!t) return '';
    const answerMarker = t.match(/\bAnswer:\s*/i);
    if (answerMarker && answerMarker.index != null) {
        const after = t.slice(answerMarker.index + answerMarker[0].length).trim();
        if (after.length > 20) t = after;
    }
    return t.replace(/^(sure[,.]?\s+|here(?:'s| is)\s+)/i, '').trim();
}

self.onmessage = async (ev) => {
    const msg = ev.data || {};
    const id = msg.id;
    try {
        if (msg.type === 'warmup') {
            await ensureGenerator();
            self.postMessage({ id, ok: true, type: 'warmup' });
            return;
        }
        if (msg.type !== 'generate') {
            self.postMessage({ id, ok: false, error: 'Unknown message type' });
            return;
        }
        const gen = await ensureGenerator();
        const mode = msg.mode || 'abstractive';
        const prompt = buildPrompt(msg.question || '', msg.context || '', mode);
        const out = await gen(prompt, {
            max_new_tokens: mode === 'mixed' ? 64 : 96,
            do_sample: false,
            repetition_penalty: 1.35,
            no_repeat_ngram_size: 3,
        });
        const raw = Array.isArray(out) ? out[0]?.generated_text || '' : String(out || '');
        self.postMessage({ id, ok: true, text: cleanGeneratedAnswer(raw) });
    } catch (err) {
        self.postMessage({
            id,
            ok: false,
            error: (err && err.message) || String(err),
        });
    }
};
