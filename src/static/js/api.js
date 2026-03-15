/**
 * API client — thin fetch wrappers for each backend endpoint.
 * Loaded as a plain script, exposes everything via window.api
 * Base URL is relative so it works on any host/port.
 */

const BASE = "/api/v1";

// API key stored in localStorage for persistence across sessions
let _apiKey = localStorage.getItem("docproc_api_key") || "";

async function _request(method, path, body) {
    const opts = {
        method,
        headers: body instanceof FormData ? {} : { "Content-Type": "application/json" },
    };

    // Attach API key header if configured
    if (_apiKey) {
        if (!opts.headers) opts.headers = {};
        opts.headers["X-API-Key"] = _apiKey;
    }

    if (body) opts.body = body instanceof FormData ? body : JSON.stringify(body);

    const res = await fetch(`${BASE}${path}`, opts);
    if (res.status === 401) {
        window.dispatchEvent(new CustomEvent("auth-error"));
        throw new Error("Authentication required. Please enter your API key in Settings.");
    }
    if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: res.statusText }));
        throw new Error(err.detail || `HTTP ${res.status}`);
    }
    if (res.status === 204) return null;
    return res.json();
}

window.api = {
    schemas: {
        list: () => _request("GET", "/schemas"),
        get: (id) => _request("GET", `/schemas/${id}`),
        create: (data) => _request("POST", "/schemas", data),
        delete: (id) => _request("DELETE", `/schemas/${id}`),
    },

    documents: {
        upload: (file, schemaId) => {
            const form = new FormData();
            form.append("file", file);
            if (schemaId) form.append("schema_id", schemaId);
            return _request("POST", "/documents/upload", form);
        },
        list: (page = 1, perPage = 20, status = null) => {
            const params = new URLSearchParams({ page, per_page: perPage });
            if (status) params.set("status", status);
            return _request("GET", `/documents?${params}`);
        },
        get: (id) => _request("GET", `/documents/${id}`),
        delete: (id) => _request("DELETE", `/documents/${id}`),
    },

    extraction: {
        trigger: (docId) => _request("POST", `/extract/${docId}`),
        results: (docId) => _request("GET", `/extract/${docId}/results`),
    },

    settings: {
        get: () => _request("GET", "/settings"),
        setGroqKey: (apiKey) => _request("POST", "/settings/groq-key", { api_key: apiKey }),
    },

    health: () => fetch("/health").then((r) => r.json()),
};
