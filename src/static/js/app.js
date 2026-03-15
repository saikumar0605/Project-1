/**
 * Document Processor — Main Alpine.js Application
 * Plain script (no ES modules). Loaded before Alpine CDN.
 * Depends on: utils.js (window.fmt) and api.js (window.api) already loaded.
 */

document.addEventListener("alpine:init", () => {

    Alpine.data("app", () => ({
        // ── Navigation ─────────────────────────────────────────────────────
        view: "upload",

        // ── Global state ───────────────────────────────────────────────────
        schemas: [],
        backendStatus: null,
        toast: null,

        // ── Upload view ─────────────────────────────────────────────────────
        selectedFile: null,
        selectedSchemaId: "",
        isDragging: false,
        uploadState: "idle",
        uploadedDoc: null,
        uploadError: "",

        // ── Documents view ──────────────────────────────────────────────────
        documents: [],
        docsTotal: 0,
        docsPage: 1,
        docsLoading: false,

        // ── Extract view ────────────────────────────────────────────────────
        extractDocId: "",
        extractResult: null,
        extractError: "",

        // ── Settings view ────────────────────────────────────────────────────
        settingsData: null,
        settingsGroqKey: "",
        settingsSaving: false,
        settingsKeyVisible: false,
        settingsKeyError: "",

        // ── Init (called automatically by Alpine) ────────────────────────────
        async init() {
            await this.loadSchemas();
            await this.loadSettings();
            await this.checkBackend();

            // Groq key missing → always lock to Settings regardless of URL hash
            if (this.settingsData?.backend === "groq" && !this.settingsData?.groq_key_set) {
                this._setHash("settings");
                this.view = "settings";
                return;
            }

            // Restore from URL hash (e.g. user refreshed on #documents)
            const hashView = window.location.hash.replace(/^#/, "");
            const validViews = ["upload", "documents", "extract", "settings"];
            if (hashView && validViews.includes(hashView)) {
                await this.navigate(hashView);
            } else {
                this._setHash("upload");
            }

            // Handle auth errors — redirect to Settings for API key entry
            window.addEventListener("auth-error", () => {
                this.navigate("settings");
                this.showToast("API key required — enter it in Settings", "error");
            });

            // Keep URL in sync when user navigates with browser back/forward
            window.addEventListener("hashchange", async () => {
                const v = window.location.hash.replace(/^#/, "");
                if (v && v !== this.view) await this.navigate(v);
            });
        },

        // ── Navigation ───────────────────────────────────────────────────────
        async navigate(view) {
            // Enforce Settings first if Groq key is not set
            if (view !== "settings" &&
                this.settingsData?.backend === "groq" &&
                !this.settingsData?.groq_key_set) {
                this._setHash("settings");
                this.view = "settings";
                this.showToast("Enter your Groq API key first", "info");
                return;
            }

            this._setHash(view);
            this.view = view;
            if (view === "documents") await this.loadDocuments();
            if (view === "settings")  await this.loadSettings();
        },

        // Update URL hash without triggering a hashchange event loop
        _setHash(view) {
            history.replaceState(null, "", "#" + view);
        },

        // ── Backend health ───────────────────────────────────────────────────
        async checkBackend() {
            try {
                this.backendStatus = await window.api.health();
            } catch {
                this.backendStatus = { status: "unreachable", llm_healthy: false };
            }
        },

        // ── Schemas ──────────────────────────────────────────────────────────
        async loadSchemas() {
            try {
                this.schemas = await window.api.schemas.list();
            } catch (e) {
                console.warn("Could not load schemas:", e.message);
            }
        },

        // ── Upload ───────────────────────────────────────────────────────────
        onFileDrop(event) {
            this.isDragging = false;
            const file = event.dataTransfer.files[0];
            if (file) this.selectedFile = file;
        },

        onFileSelect(event) {
            this.selectedFile = event.target.files[0] || null;
        },

        async uploadAndProcess() {
            if (!this.selectedFile) return;

            this.uploadState = "uploading";
            this.uploadError = "";

            try {
                // 1. Upload
                const doc = await window.api.documents.upload(
                    this.selectedFile,
                    this.selectedSchemaId || null
                );
                this.uploadedDoc = doc;

                // If duplicate was already fully processed, skip straight to results
                const doneStates = ["extracted", "auto_approved", "needs_review"];
                if (doneStates.includes(doc.status)) {
                    this.uploadState = "done";
                    try {
                        this.extractResult = await window.api.extraction.results(doc.id);
                        this.extractDocId = doc.id;
                    } catch { /* results may not be ready yet */ }
                    return;
                }

                this.uploadState = "parsing";

                // 2. Poll until parsed (every 500ms, up to 2 min)
                const parsed = await window.fmt.poll(
                    () => window.api.documents.get(doc.id),
                    (d) => ["parsed", "failed", ...doneStates].includes(d.status),
                    500, 240
                );

                if (parsed.status === "failed") {
                    this.uploadError = parsed.error_message || "Parsing failed";
                    this.uploadState = "error";
                    return;
                }

                // Already extracted (e.g. race condition or fast pipeline)
                if (doneStates.includes(parsed.status)) {
                    this.uploadedDoc = parsed;
                    this.uploadState = "done";
                    try {
                        this.extractResult = await window.api.extraction.results(doc.id);
                        this.extractDocId = doc.id;
                    } catch { /* results may not be ready yet */ }
                    return;
                }

                this.uploadedDoc = parsed;
                this.uploadState = "extracting";

                // 3. Trigger extraction
                await window.api.extraction.trigger(doc.id);

                // 4. Poll until done (every 1s, up to 4 min)
                const extracted = await window.fmt.poll(
                    () => window.api.documents.get(doc.id),
                    (d) => [...doneStates, "failed"].includes(d.status),
                    1000, 240
                );

                this.uploadedDoc = extracted;

                if (extracted.status === "failed") {
                    this.uploadError = extracted.error_message || "Extraction failed. Check the document type and try again.";
                    this.uploadState = "error";
                    return;
                }

                this.uploadState = "done";

                // Pre-load results for immediate display
                try {
                    this.extractResult = await window.api.extraction.results(doc.id);
                    this.extractDocId = doc.id;
                } catch { /* results may not be ready yet */ }

            } catch (e) {
                this.uploadError = e.message;
                this.uploadState = "error";
            }
        },

        resetUpload() {
            this.selectedFile     = null;
            this.selectedSchemaId = "";
            this.uploadState      = "idle";
            this.uploadedDoc      = null;
            this.uploadError      = "";
            this.extractResult    = null;
        },

        // ── Documents ─────────────────────────────────────────────────────────
        async loadDocuments() {
            this.docsLoading = true;
            try {
                const res = await window.api.documents.list(this.docsPage, 20);
                this.documents = res.documents;
                this.docsTotal = res.total;
            } catch (e) {
                this.showToast("Failed to load documents: " + e.message, "error");
            } finally {
                this.docsLoading = false;
            }
        },

        async deleteDocument(id) {
            if (!confirm("Delete this document and all its extractions?")) return;
            try {
                await window.api.documents.delete(id);
                await this.loadDocuments();
                this.showToast("Document deleted", "success");
            } catch (e) {
                this.showToast("Delete failed: " + e.message, "error");
            }
        },

        async viewResults(docId) {
            this.extractDocId  = docId;
            this.extractResult = null;
            this.extractError  = "";
            this.view          = "extract";
            try {
                this.extractResult = await window.api.extraction.results(docId);
            } catch (e) {
                this.extractError = e.message;
            }
        },

        // ── Extract / Results ────────────────────────────────────────────────
        async loadResults() {
            if (!this.extractDocId.trim()) return;
            this.extractResult = null;
            this.extractError  = "";
            try {
                this.extractResult = await window.api.extraction.results(this.extractDocId.trim());
            } catch (e) {
                this.extractError = e.message;
            }
        },

        extractedEntries() {
            if (!this.extractResult?.fields) return [];
            return Object.entries(this.extractResult.fields).map(([key, field]) => {
                let val = field.value;
                if (val == null || val === "N/A" || val === "null") val = "—";
                else if (Array.isArray(val)) val = val.join(", ");
                else if (typeof val === "object") val = JSON.stringify(val);
                return { key, value: val, confidence: field.confidence ?? null };
            });
        },

        // ── Settings ──────────────────────────────────────────────────────────
        async loadSettings() {
            try {
                this.settingsData = await window.api.settings.get();
                this.settingsGroqKey = "";  // Never pre-fill the key field
            } catch (e) {
                this.showToast("Could not load settings: " + e.message, "error");
            }
        },

        async saveGroqKey() {
            if (!this.settingsGroqKey.trim()) return;
            this.settingsSaving = true;
            this.settingsKeyError = "";
            try {
                await window.api.settings.setGroqKey(this.settingsGroqKey.trim());
                this.settingsGroqKey = "";
                await this.loadSettings();
                await this.checkBackend();
                this.showToast("Groq API key validated — ready to go!", "success");
                // Key is valid — navigate to Upload (also updates URL hash)
                this._setHash("upload");
                this.view = "upload";
            } catch (e) {
                this.settingsKeyError = e.message;
            } finally {
                this.settingsSaving = false;
            }
        },

        // ── Toast ─────────────────────────────────────────────────────────────
        showToast(message, type = "info") {
            this.toast = { message, type };
            setTimeout(() => { this.toast = null; }, 4000);
        },

        // ── Computed helpers ─────────────────────────────────────────────────
        get uploadProgress() {
            return { idle: 0, uploading: 25, parsing: 50, extracting: 75, done: 100, error: 0 }[this.uploadState] ?? 0;
        },

        get uploadStatusText() {
            return {
                idle:       "Ready to upload",
                uploading:  "Uploading file…",
                parsing:    "Parsing document…",
                extracting: "Running LLM extraction…",
                done:       "Complete!",
                error:      "Error occurred",
            }[this.uploadState] ?? "";
        },
    }));
});
