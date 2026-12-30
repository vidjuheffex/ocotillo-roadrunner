/** Development-only error display and generation polling for Roadrunner. */
(() => {
    let generation = new URL(document.currentScript.src).searchParams.get("v");
    let panel;
    let mapped = false;
    let lastStartupError = "";

    const roots = new Map();
    const getters = new Map();
    const stops = new Map();
    const saved = new Map();
    let restored = 0;

    /** Repeated top-level mounts are positional within their component name. */
    window.__rrRoot = (end, name) => {
        if (end.hasAttribute("data-rr-component")) {
            // Count only live siblings in the same lifetime, not past visits.
            const local = !!end.closest("main");
            const peers = [...document.querySelectorAll("template[data-rr-component]")]
                .filter(node => !!node.closest("main") === local &&
                    node.dataset.rrComponent === end.dataset.rrComponent);
            return JSON.stringify([end.dataset.rrComponent, local, peers.indexOf(end)]);
        }
        const index = roots.get(name) || 0;
        roots.set(name, index + 1);
        return JSON.stringify([name, index]);
    };

    /** Ambiguous slots are safer to reset than to share between instances. */
    window.__rrRegister = (key, read) => {
        if (!getters.has(key)) getters.set(key, new Set());
        const group = getters.get(key);
        group.add(read);
        return () => {
            group.delete(read);
            if (!group.size && getters.get(key) === group) getters.delete(key);
        };
    };

    /** Consume each snapshot once, even if a keyed child is remounted later. */
    window.__rrRestore = key => {
        if (!saved.has(key)) return false;
        restored++;
        const value = saved.get(key);
        saved.delete(key);
        return value;
    };

    /** Only replace pages whose script lifecycle Roadrunner owns. */
    function pageModule(doc) {
        const scripts = [...doc.scripts].filter(s => !s.matches('script[src^="/_rr/dev.js?"]'));
        if (scripts.length === 1 && scripts[0].matches('script[type="module"][src^="/_rr/"][src$=".mjs"]')) {
            return scripts[0];
        }
    }

    let pending;
    /** Start the swap only once the replacement module has loaded and parsed. */
    window.__rrBegin = version => {
        if (!pending) return;
        if (pending.version !== version) throw new Error("Development server restarted again");
        pending.finish = replacePage(pending.doc);
        generation = version;
    };

    /** Snapshot the last edits and return a callback for after hydration. */
    function replacePage(doc) {
        const position = [scrollX, scrollY];
        const field = document.activeElement;
        const selection = field && typeof field.selectionStart === "number"
            ? [field.selectionStart, field.selectionEnd] : null;
        const index = [...document.querySelectorAll("input,textarea")].indexOf(field);
        for (const [key, group] of getters) {
            if (group.size !== 1) continue;
            try {
                const value = group.values().next().value();
                if (typeof value === "string") saved.set(key, value);
            } catch {
                // A failed read only resets that binding.
            }
        }
        document.documentElement.dispatchEvent(new Event("rr:replace"));
        for (const stop of stops.values()) stop();
        stops.clear();
        getters.clear();
        roots.clear();
        panel = null;
        mapped = false;
        // Scripts parsed by DOMParser are inert. Start the new module once.
        document.documentElement.replaceWith(document.adoptNode(doc.documentElement));
        return () => {
            const target = field.id ? document.getElementById(field.id)
                : document.querySelectorAll("input,textarea")[index];
            if (target && target.type === field.type && index >= 0) {
                target.focus({preventScroll: true});
                if (selection && target.setSelectionRange) target.setSelectionRange(...selection);
            }
            scrollTo(...position);
        };
    }

    /** Mount a newly compiled module in this tab with fresh server markup. */
    async function refresh(version) {
        if (!stops.size || !pageModule(document)) return location.reload();
        const response = await fetch(location.href, {cache: "no-store"});
        if (!response.ok || response.redirected) return location.reload();
        const doc = new DOMParser().parseFromString(await response.text(), "text/html");
        const module = pageModule(doc);
        if (!module) return location.reload();
        const script = doc.querySelector('script[src^="/_rr/dev.js?"]');
        if (!script || new URL(script.src).searchParams.get("v") !== version) return;
        const url = new URL(module.getAttribute("src"), location.href);
        url.searchParams.set("v", version);
        pending = {version, doc};
        try {
            const page = await import(url.href);
            await page.ready;
            if (!pending.finish) return location.reload();
            pending.finish();
        } catch (error) {
            report("Development reload", error);
        } finally {
            pending = null;
            saved.clear();
        }
    }

    /** Display diagnostics as text, including untrusted exception messages. */
    function report(location, message) {
        if (!panel) {
            panel = document.createElement("aside");
            panel.id = "rr-dev-error";
            panel.setAttribute("role", "alert");
            panel.style.cssText = "position:fixed;inset:1rem auto auto 50%;transform:translateX(-50%);z-index:2147483647;width:min(46rem,90vw);max-height:80vh;overflow:auto;box-sizing:border-box;background:#231e27;color:#fff;border-top:4px solid #ff8477;padding:1.25rem;box-shadow:0 8px 32px #0005;font:16px system-ui";
            const close = document.createElement("button");
            close.textContent = "Dismiss";
            close.style.float = "right";
            close.onclick = () => { panel.remove(); panel = null; mapped = false; };
            const detail = document.createElement("pre");
            detail.style.cssText = "white-space:pre-wrap;overflow-wrap:anywhere;font:14px/1.5 monospace";
            panel.append(close, "Roadrunner · development", detail);
            (document.body || document.documentElement).append(panel);
        }
        panel.lastChild.textContent = location + "\n\n" + String(message);
    }

    /** Compare visible markup without relying on DOM text-node boundaries.
     * @param {Node} start Temporary range delimiter.
     * @param {Node} end The view's template.
     * @returns {string[]} Normalized tags, attributes and text.
     */
    function describe(start, end) {
        const parts = [];
        let text = "";
        function flush() {
            if (text) parts.push(JSON.stringify(text));
            text = "";
        }
        function visit(node) {
            if (node.nodeType === Node.TEXT_NODE) text += node.data;
            if (node.nodeType !== Node.ELEMENT_NODE) return;
            flush();
            const attrs = Array.from(node.attributes, ({name, value}) =>
                name === "value" ? "" : " " + name + "=" + JSON.stringify(value));
            parts.push("<" + node.localName + attrs.sort().join("") + ">");
            node.childNodes.forEach(visit);
            flush();
            parts.push("</" + node.localName + ">");
        }
        for (let node = start.nextSibling; node && node !== end; node = node.nextSibling) {
            visit(node);
        }
        flush();
        return parts;
    }

    /** Inspect the first client render before queued mount effects run.
     * @param {HTMLTemplateElement} end End of the server-rendered region.
     * @param {string} location Component name and Scheme source location.
     * @param {Function} hydrate Attach the component synchronously.
     */
    window.__rrInspect = (end, location, mount) => {
        const count = restored;
        const hydrate = () => {
            const stop = mount();
            if (typeof stop === "function") {
                stops.set(end, stop);
                end.addEventListener("rr:disposed", () => stops.delete(end), {once: true});
            }
            return stop;
        };
        if (!end.hasAttribute("data-rr-hydrate")) return hydrate();
        let start = end.previousSibling;
        while (start && !(start.nodeType === Node.COMMENT_NODE && start.data === "rr:start")) {
            start = start.previousSibling;
        }
        if (!start) {
            report(location, "Hydration mismatch. Missing rr:start marker.");
            return hydrate();
        }
        const anchor = document.createComment("");
        start.before(anchor);
        try {
            const range = document.createRange();
            range.setStartAfter(start);
            range.setEndBefore(end);
            // Replaying a real edit can legitimately change the initial view.
            for (const field of end.parentNode.querySelectorAll("input,textarea")) {
                const edited = field.type === "checkbox" || field.type === "radio"
                    ? field.checked !== field.defaultChecked
                    : field.value !== field.defaultValue;
                if (edited && range.intersectsNode(field)) return hydrate();
            }
            const before = describe(anchor, end);
            const stop = hydrate();
            if (restored !== count) return stop;
            const after = describe(anchor, end);
            const length = Math.max(before.length, after.length);
            for (let i = 0; i < length; i++) {
                if (before[i] !== after[i]) {
                    if (!mapped) report("Hydration mismatch in " + location,
                        "Server rendered  " + (before[i] ?? "(missing)") +
                        "\nBrowser rendered " + (after[i] ?? "(missing)"));
                    break;
                }
            }
            return stop;
        } finally {
            anchor.remove();
        }
    };

    window.__rrReport = (location, message) => {
        mapped = true;
        report(location, message);
    };
    window.addEventListener("error", event => {
        if (!mapped) report(event.filename + ":" + event.lineno, event.message);
    });
    window.addEventListener("unhandledrejection", event => {
        if (!mapped) report("Browser promise", event.reason);
    });

    /** Keep polling across the brief gap while the supervisor replaces a child. */
    async function check() {
        try {
            const response = await fetch("/_rr/dev.json", {cache: "no-store"});
            const state = await response.json();
            if (state.error) {
                if (state.generation !== lastStartupError) {
                    report("Scheme startup", state.error);
                    lastStartupError = state.generation;
                }
            } else if (state.generation !== generation) {
                await refresh(state.generation);
            }
        } catch {
            // The replacement process has not started listening yet.
        }
        setTimeout(check, 500);
    }
    check();
})();
