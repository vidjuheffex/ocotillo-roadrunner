
/** Enhance each service form independently, leaving native validation in place. */
function enhanceForm(form) {
    const feedback = form.querySelector("[data-rr-feedback]");
    let revision = 0;
    let pending = false;

    /** Publish a state for CSS and a plain-text announcement for assistive technology. */
    function show(state, message, field) {
        form.setAttribute("data-rr-state", state);
        const slot = field && [...form.querySelectorAll("[data-rr-field]")]
            .find(el => el.getAttribute("data-rr-field") === field);
        feedback.textContent = slot ? "" : message;
        if (slot) slot.textContent = message;
    }

    /** Clear stale server feedback as soon as the submitted values change. */
    function clear() {
        for (const slot of form.querySelectorAll("[data-rr-field]")) slot.textContent = "";
        for (const input of form.querySelectorAll("[data-rr-invalid]")) {
            input.removeAttribute("aria-invalid");
            input.removeAttribute("data-rr-invalid");
        }
        show(pending ? "pending" : "idle", pending ? "Submitting…" : "");
    }

    form.addEventListener("input", () => {
        revision++;
        clear();
    });
    form.addEventListener("submit", async event => {
        if (event.defaultPrevented) return;
        event.preventDefault();
        if (pending) return;
        const body = new URLSearchParams(new FormData(form, event.submitter));
        const buttons = [...form.querySelectorAll("button:enabled,input:enabled")]
            .filter(button => button.type === "submit");
        const submitted = revision;
        pending = true;
        clear();
        form.setAttribute("aria-busy", "true");
        for (const button of buttons) button.disabled = true;
        try {
            const response = await fetch(location.href, {
                method: "POST", body, headers: {Accept: "application/json"},
                mode: "same-origin", redirect: "error"
            });
            const result = await response.json();
            if (revision !== submitted || !form.isConnected) return;
            if (result.redirect) {
                await navigate(new URL(result.redirect, location.origin));
                return;
            }
            const state = response.ok ? "success" : response.status === 422 ? "invalid" : "error";
            show(state, result.message, result.field);
            if (response.status === 422) {
                const input = [...form.querySelectorAll("[name]")].find(el => el.name === result.field);
                if (input) {
                    input.setAttribute("aria-invalid", "true");
                    input.setAttribute("data-rr-invalid", "");
                    input.focus();
                }
            }
        } catch {
            // A lost response may follow a successful write. Never replay it.
            if (revision === submitted) show("error", "Could not confirm submission.");
        } finally {
            pending = false;
            if (revision !== submitted) show("idle", "");
            form.removeAttribute("aria-busy");
            for (const button of buttons) button.disabled = false;
        }
    });
}

/** Use the page's exported Scheme procedure on each visit, including cached imports. */
function mount(root, page) {
    if (typeof page?.default === "function") page.default(root === document);
    for (const form of root.querySelectorAll("form[data-rr-form]")) enhanceForm(form);
}

/** Stop only the outgoing page. The shared layout keeps its original runtime. */
function dispose(main) {
    for (const marker of main.querySelectorAll("template[data-rr-component]")) {
        marker.rrDispose();
        marker.dispatchEvent(new Event("rr:disposed"));
    }
}

const moduleURL = new URL(import.meta.url);
const visiting = moduleURL.searchParams.has("rr-view");
const initialShell = visiting ? null : shell(document);
const lifetime = new AbortController();
let navigation;
let currentPage = location.pathname + location.search;

/** Compare everything that would survive a main replacement, including styles. */
function shell(doc) {
    if (doc.querySelectorAll("main").length !== 1 ||
        !doc.querySelector("script[data-rr-navigation]") ||
        doc.querySelector("base, script:not([data-rr-navigation]):not([src^='/_rr/dev.js?'])")) {
        return null;
    }
    const copy = doc.documentElement.cloneNode(true);
    copy.querySelector("main").replaceWith(doc.createComment("main"));
    copy.querySelector("title")?.remove();
    copy.querySelector("script[data-rr-navigation]").remove();
    return copy;
}

/** Follow a page link or successful form redirect without replaying a POST. */
async function navigate(url, traversal = false) {
    if (url.origin !== location.origin) return;
    navigation?.abort();
    const controller = navigation = new AbortController();
    const fallback = () => traversal ? location.reload() : location.assign(url.href);
    if (!document.querySelector("script[data-rr-navigation]")) return fallback();
    try {
        const response = await fetch(url, {
            signal: controller.signal, mode: "same-origin", redirect: "error",
            headers: {Accept: "text/html"}
        });
        if (!response.ok || !response.headers.get("content-type")?.startsWith("text/html")) {
            return fallback();
        }
        const doc = new DOMParser().parseFromString(await response.text(), "text/html");
        if (controller.signal.aborted) return;
        if (!initialShell?.isEqualNode(shell(doc))) return fallback();
        const script = doc.querySelector("script[data-rr-navigation]");
        const urlForPage = new URL(script.getAttribute("src"), url);
        if (urlForPage.origin !== location.origin || !urlForPage.pathname.startsWith("/_rr/")) {
            return fallback();
        }
        // Fetch and compile before removing the current, still usable page.
        urlForPage.searchParams.set("rr-view", "");
        const dev = doc.querySelector('script[src^="/_rr/dev.js?"]');
        if (dev) urlForPage.searchParams.set("v", new URL(dev.src).searchParams.get("v"));
        const page = await import(urlForPage.href);
        if (controller.signal.aborted) return;
        const previous = document.querySelector("main");
        dispose(previous);
        if (!traversal && url.href !== location.href) history.pushState(null, "", url);
        currentPage = location.pathname + location.search;
        const main = doc.querySelector("main");
        previous.replaceWith(main);
        document.querySelector("script[data-rr-navigation]").replaceWith(script);
        document.title = doc.title;
        mount(main, page);
        if (!main.hasAttribute("tabindex")) main.tabIndex = -1;
        main.focus({preventScroll: true});
        window.scrollTo(0, 0);
    } catch {
        if (!controller.signal.aborted) fallback();
    }
}

// A navigation import only supplies the mount function. The initial module
// owns history listeners and snapshots the shell before hydration mutates it.
export const ready = visiting ? undefined : document.querySelector("script[data-rr-navigation]")
    ? import(import.meta.url).then(page => mount(document, page))
    : mount(document, undefined);

if (initialShell) {
    const signal = lifetime.signal;
    document.documentElement.addEventListener("rr:replace", () => {
        navigation?.abort();
        lifetime.abort();
    }, {once: true});
    document.addEventListener("click", event => {
        const link = event.target.closest("a[href]");
        if (!link || event.defaultPrevented || event.button !== 0 || event.metaKey ||
            event.ctrlKey || event.shiftKey || event.altKey || link.target ||
            link.hasAttribute("download") || link.relList.contains("external")) return;
        const url = new URL(link.href);
        if (url.origin !== location.origin || url.hash || url.href === location.href) return;
        event.preventDefault();
        navigate(url);
    }, {signal});
    window.addEventListener("popstate", () => {
        navigation?.abort();
        if (currentPage !== location.pathname + location.search) {
            navigate(new URL(location.href), true);
        }
    }, {signal});
}
