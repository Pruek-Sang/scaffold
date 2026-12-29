/**
 * Holds an answer in this browser tab, then lets it fail. For checking that a late
 * answer of one revision never shows on another.
 *
 * In Chrome: open the documents page, paste this whole file in the DevTools console,
 * then for example:
 *   lateAnswers.arm("zip")        hold the next ZIP request
 *   ...press the button, open the other revision without reloading...
 *   lateAnswers.release()         let it fail now
 *   lateAnswers.log()             what happened, with times
 *
 * What it can hold:
 *   zip, lapin, boq, excel        The request never leaves the browser. It fails.
 *   json                          The chosen file. { ok: true } reads it, late.
 *
 * Options: { after: ms } releases by itself. { status: 409, code: "..." } sets the
 * failure, { offline: true } loses the connection instead. The page cancels a ZIP or
 * Lapin request when the revision changes, as it does on the real site. Then there is
 * no late failure to receive. { deaf: true } ignores that cancel, so the failure does
 * arrive and the page must refuse it.
 *
 * Nothing is saved. Reloading the tab removes it.
 */
(() => {
  if (window.lateAnswers) return;
  const kinds = {
    zip: (url) => /\/packages\/\w+\.zip$/.test(url.pathname),
    lapin: (url) => url.pathname.endsWith("/bim/lapin-package.zip"),
    boq: (url, method) =>
      method === "POST" && url.pathname.endsWith("/boq/optional") && !url.search,
    excel: (url, method) =>
      method === "POST" &&
      url.pathname.endsWith("/boq/optional") &&
      url.searchParams.get("workbook") === "true",
  };
  const armed = new Map();
  const held = [];
  const events = [];
  const note = (kind, event, detail = "") => {
    events.push({ at: new Date().toISOString(), kind, event, detail });
    console.info(`[lateAnswers] ${kind} ${event} ${detail}`);
  };

  /** Resolves on release, and rejects if the page cancels first. */
  function hold(kind, options, detail, signal) {
    note(kind, "held", detail);
    return new Promise((resolve, reject) => {
      const entry = {
        kind,
        open: () => {
          const at = held.indexOf(entry);
          if (at < 0) return;
          held.splice(at, 1);
          clearTimeout(timer);
          note(kind, "released", detail);
          resolve();
        },
      };
      held.push(entry);
      const timer = options.after ? setTimeout(entry.open, options.after) : 0;
      const cancel = () => {
        const at = held.indexOf(entry);
        if (at < 0) return;
        note(kind, options.deaf ? "cancel ignored" : "cancelled by page", detail);
        if (options.deaf) return;
        held.splice(at, 1);
        clearTimeout(timer);
        reject(new DOMException("The user aborted a request.", "AbortError"));
      };
      if (signal?.aborted) cancel();
      else signal?.addEventListener("abort", cancel, { once: true });
    });
  }

  function take(kind) {
    const options = armed.get(kind);
    armed.delete(kind);
    return options;
  }

  const realFetch = window.fetch;
  window.fetch = async function (input, init) {
    const request = input instanceof Request ? input : null;
    const url = new URL(request ? request.url : String(input), location.href);
    const method = (init?.method ?? request?.method ?? "GET").toUpperCase();
    const kind = Object.keys(kinds).find(
      (name) => armed.has(name) && kinds[name](url, method),
    );
    if (!kind) return realFetch.call(this, input, init);
    const options = take(kind);
    const signal = init?.signal ?? request?.signal;
    await hold(kind, options, `${method} ${url.pathname}`, signal);
    if (options.offline) throw new TypeError("Failed to fetch");
    return new Response(
      JSON.stringify({
        detail: { code: options.code ?? "late_test", message: "late test" },
      }),
      {
        status: options.status ?? 500,
        headers: { "Content-Type": "application/json" },
      },
    );
  };

  const realText = Blob.prototype.text;
  File.prototype.text = async function () {
    const options = take("json");
    if (!options) return realText.call(this);
    await hold("json", options, this.name);
    if (options.ok) return realText.call(this);
    throw new DOMException("The file could not be read.", "NotReadableError");
  };

  window.lateAnswers = {
    arm(kind, options = {}) {
      if (kind !== "json" && !kinds[kind]) throw new Error(`Unknown: ${kind}`);
      if (options.ok && kind !== "json")
        throw new Error("Only json can succeed. Requests never reach the server.");
      armed.set(kind, options);
      note(kind, "armed", JSON.stringify(options));
    },
    release() {
      const count = held.length;
      for (const entry of [...held]) entry.open();
      return count;
    },
    waiting: () => held.map((entry) => entry.kind),
    log: () => {
      console.table(events);
      return events;
    },
  };
  console.info("[lateAnswers] ready");
})();
