// app/static/js/http.js
/* Shared HTTP helpers, loaded before every other app script: HTML escaping,
   the CSRF token, and a fetch wrapper that sends it on state-changing requests. */

/**
 * Simple HTML escaping.
 * @param {string} str The string to escape.
 * @returns {string} Escaped string.
 */
function escapeHtml(str) {
    if (str === null || str === undefined) return '';
    return String(str)
         .replace(/&/g, "&amp;")
         .replace(/</g, "&lt;")
         .replace(/>/g, "&gt;")
         .replace(/"/g, "&quot;")
         .replace(/'/g, "&#39;");
}

/**
 * The current CSRF token: window.csrfToken (set from the csrf-token meta tag on
 * DOMContentLoaded, updated by refreshCsrfToken), else the meta tag itself.
 * @returns {string}
 */
function getCsrfToken() {
    if (window.csrfToken) return window.csrfToken;
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute('content') : '';
}

/**
 * fetch() for the app's own API: same-origin credentials, plus the X-CSRFToken
 * header on every non-GET request. Returns fetch's promise untouched; callers
 * keep their own response handling.
 * @param {string} url
 * @param {RequestInit} [options]
 * @returns {Promise<Response>}
 */
function apiFetch(url, options = {}) {
    const headers = new Headers(options.headers);
    if ((options.method || 'GET').toUpperCase() !== 'GET') {
        headers.set('X-CSRFToken', getCsrfToken());
    }
    return fetch(url, { credentials: 'same-origin', ...options, headers });
}

/**
 * Fetches a fresh CSRF token (long-lived pages outlive theirs) and stores it in
 * window.csrfToken and the csrf-token meta tag.
 * @returns {Promise<string>} The new token.
 */
async function refreshCsrfToken() {
    const response = await apiFetch('/api/csrf-token', {
        method: 'GET',
        cache: 'no-store',
        headers: { 'Accept': 'application/json' }
    });

    if (response.status === 401) {
        throw new Error('Authentication required (401)');
    }
    if (!response.ok) {
        throw new Error(`Unable to refresh session security token (${response.status})`, {
            cause: { code: 'CSRF_REFRESH_FAILED' }
        });
    }

    const data = await response.json();
    if (!data.csrf_token) {
        throw new Error('Unable to refresh session security token', {
            cause: { code: 'CSRF_REFRESH_FAILED' }
        });
    }

    window.csrfToken = data.csrf_token;
    const csrfMeta = document.querySelector('meta[name="csrf-token"]');
    if (csrfMeta) {
        csrfMeta.setAttribute('content', data.csrf_token);
    }
    return data.csrf_token;
}

window.escapeHtml = escapeHtml;
window.getCsrfToken = getCsrfToken;
window.apiFetch = apiFetch;
window.refreshCsrfToken = refreshCsrfToken;

// Node test hook (same pattern as main_utils.js).
if (typeof module !== 'undefined' && module.exports) {
    module.exports = { escapeHtml, getCsrfToken, apiFetch, refreshCsrfToken };
}
