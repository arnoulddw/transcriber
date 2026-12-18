const test = require('node:test');
const assert = require('node:assert/strict');

// Browser shims: http.js reads window.csrfToken and the csrf-token meta tag.
const meta = {
    content: 'meta-token',
    getAttribute(name) { return name === 'content' ? this.content : null; },
    setAttribute(name, value) { if (name === 'content') this.content = value; },
};
global.window = {};
global.document = {
    querySelector: selector => (selector === 'meta[name="csrf-token"]' ? meta : null),
};

const { escapeHtml, apiFetch, refreshCsrfToken } = require('../../app/static/js/http.js');

// Replaces global fetch with a recorder that answers every request with `response`.
function fakeFetch(response = { ok: true, status: 200, json: async () => ({}) }) {
    const calls = [];
    global.fetch = async (url, init) => {
        calls.push({ url, init });
        return response;
    };
    return calls;
}

test('escapeHtml escapes the five HTML-special characters', () => {
    assert.equal(
        escapeHtml(`<a href="x">Tom & Jerry's</a>`),
        '&lt;a href=&quot;x&quot;&gt;Tom &amp; Jerry&#39;s&lt;/a&gt;',
    );
    assert.equal(escapeHtml(null), '');
    assert.equal(escapeHtml(undefined), '');
    assert.equal(escapeHtml(0), '0');
});

test('apiFetch sends X-CSRFToken on POST and keeps the caller options', async () => {
    window.csrfToken = 'page-token';
    const calls = fakeFetch();
    const body = JSON.stringify({ a: 1 });

    await apiFetch('/api/thing', {
        method: 'POST',
        headers: { Accept: 'application/json' },
        body,
        keepalive: true,
    });

    assert.equal(calls.length, 1);
    const { url, init } = calls[0];
    assert.equal(url, '/api/thing');
    assert.equal(init.headers.get('X-CSRFToken'), 'page-token');
    assert.equal(init.headers.get('Accept'), 'application/json');
    assert.equal(init.body, body);
    assert.equal(init.keepalive, true);
    assert.equal(init.credentials, 'same-origin');
});

test('apiFetch sends no X-CSRFToken on GET', async () => {
    window.csrfToken = 'page-token';
    const calls = fakeFetch();

    await apiFetch('/api/thing');
    await apiFetch('/api/thing', { method: 'GET', headers: { Accept: 'application/json' } });

    assert.equal(calls.length, 2);
    calls.forEach(({ init }) => assert.equal(init.headers.has('X-CSRFToken'), false));
    assert.equal(calls[1].init.headers.get('Accept'), 'application/json');
});

test('apiFetch reads the csrf-token meta tag until window.csrfToken is set', async () => {
    delete window.csrfToken;
    const calls = fakeFetch();

    await apiFetch('/api/thing', { method: 'DELETE' });

    assert.equal(calls[0].init.headers.get('X-CSRFToken'), 'meta-token');
});

test('refreshCsrfToken stores the fresh token so the retried POST sends it', async () => {
    window.csrfToken = 'expired-token';
    const refreshCalls = fakeFetch({ ok: true, status: 200, json: async () => ({ csrf_token: 'fresh-token' }) });

    assert.equal(await refreshCsrfToken(), 'fresh-token');
    assert.equal(refreshCalls[0].url, '/api/csrf-token');
    assert.equal(refreshCalls[0].init.cache, 'no-store');
    assert.equal(window.csrfToken, 'fresh-token');
    assert.equal(meta.content, 'fresh-token');

    const calls = fakeFetch();
    await apiFetch('/api/transcribe', { method: 'POST' });
    assert.equal(calls[0].init.headers.get('X-CSRFToken'), 'fresh-token');
});
