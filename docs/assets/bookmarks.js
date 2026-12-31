/** Keep saved links working when a guide moves to its own page. */
function followBookmark() {
  const page = location.pathname.split("/").filter(Boolean).pop();
  const id = location.hash.slice(1);
  if (!id || document.getElementById(id)) return;
  const guides = {
    forms: ["service-forms", "redirects-and-field-feedback"],
    layouts: ["issue-tracker", "layouts-and-navigation", "reactive-layouts"],
    pages: ["page-paths-and-links"],
    events: ["stage-an-event-handler", "share-browser-state-across-handlers"],
    reactive: ["reactive-dom-bindings", "keyed-rows", "handlers-and-cleanup"],
    components: ["reusable-client-components", "component-lifetimes-and-error-boundaries",
                 "passing-server-values-to-the-browser", "preserving-state-in-lists"],
    hydration: ["server-rendering-and-hydration", "diagnosing-hydration"],
    resources: ["reactive-service-calls", "reactive-mutations", "task-board"],
  };
  let target;
  if (page === "rpc") target = Object.keys(guides).find(key => guides[key].includes(id));
  if (page === "static-sites" && id === "markdown-and-posts") target = "content";
  if (page === "deployment" && ["development", "state-preserving-reload"].includes(id)) target = "dev";
  if (page === "api-reference" && id.startsWith("library-")) target = "libraries";
  if (target) location.replace("../" + target + "/" + location.hash);
}
followBookmark();
