/**
 * Utility helpers — formatting, status badges, polling.
 * Loaded as a plain script, exposes everything via window.fmt
 */

function formatBytes(bytes) {
    if (!bytes) return "0 B";
    const units = ["B", "KB", "MB", "GB"];
    const i = Math.floor(Math.log(bytes) / Math.log(1024));
    return `${(bytes / 1024 ** i).toFixed(1)} ${units[i]}`;
}

function formatMs(ms) {
    if (!ms) return "—";
    if (ms < 1000) return `${ms}ms`;
    return `${(ms / 1000).toFixed(1)}s`;
}

function formatConfidence(score) {
    if (score == null) return "—";
    return `${Math.round(score * 100)}%`;
}

function formatDate(iso) {
    if (!iso) return "—";
    return new Date(iso).toLocaleString();
}

function statusBadge(status) {
    const map = {
        uploaded:      { bg: "bg-gray-100",   text: "text-gray-700",   label: "Uploaded" },
        parsing:       { bg: "bg-blue-100",    text: "text-blue-700",   label: "Parsing…" },
        parsed:        { bg: "bg-cyan-100",    text: "text-cyan-700",   label: "Parsed" },
        extracting:    { bg: "bg-yellow-100",  text: "text-yellow-700", label: "Extracting…" },
        extracted:     { bg: "bg-green-100",   text: "text-green-700",  label: "Extracted" },
        needs_review:  { bg: "bg-orange-100",  text: "text-orange-700", label: "Needs Review" },
        auto_approved: { bg: "bg-emerald-100", text: "text-emerald-700",label: "Auto-approved" },
        failed:        { bg: "bg-red-100",     text: "text-red-700",    label: "Failed" },
    };
    return map[status?.toLowerCase()] ?? { bg: "bg-gray-100", text: "text-gray-600", label: status ?? "Unknown" };
}

async function poll(fn, isDone, intervalMs = 2000, maxAttempts = 60) {
    for (let i = 0; i < maxAttempts; i++) {
        const result = await fn();
        if (isDone(result)) return result;
        await new Promise((r) => setTimeout(r, intervalMs));
    }
    throw new Error("Polling timed out");
}

function truncate(str, maxLen = 80) {
    if (!str) return "";
    return str.length > maxLen ? str.slice(0, maxLen) + "…" : str;
}

// Expose on window so Alpine templates and app.js can use them
window.fmt = { formatBytes, formatMs, formatConfidence, formatDate, statusBadge, truncate, poll };
