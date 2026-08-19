(function () {
  const nav = document.querySelector(".platform-nav");
  const toggle = document.querySelector(".nav-toggle");
  if (nav && toggle) {
    toggle.addEventListener("click", function () {
      const open = nav.classList.toggle("is-open");
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
    });
  }

  // Highlight current nav link
  const path = (location.pathname || "").replace(/\\/g, "/");
  document.querySelectorAll(".nav-links a[href]").forEach(function (a) {
    const href = a.getAttribute("href") || "";
    if (!href || href.startsWith("#")) return;
    const normalized = href.replace(/^\.\.\//g, "").replace(/^\.\//, "");
    if (path.endsWith(normalized) || path.endsWith("/" + normalized.split("/").pop())) {
      a.classList.add("is-active");
    }
  });

  if (window.mermaid) {
    window.mermaid.initialize({
      startOnLoad: true,
      theme: "neutral",
      flowchart: { useMaxWidth: true, htmlLabels: true, curve: "basis" },
      sequence: { useMaxWidth: true },
    });
  }

  // Dynamic last-updated in footers
  document.querySelectorAll("p.last-updated").forEach(function (el) {
    if (el.textContent && el.textContent.trim()) return;
    try {
      el.textContent =
        "Last Updated: " +
        new Date().toLocaleDateString(undefined, {
          year: "numeric",
          month: "short",
          day: "numeric",
        });
    } catch (_) {
      /* ignore */
    }
  });

  function ensurePrintPageTitle() {
    if (document.querySelector(".print-page-title")) return;
    const header = document.querySelector(".container > header, body > header");
    const h1 = header ? header.querySelector("h1") : null;
    const subtitleEl = header ? header.querySelector("p") : null;
    const titleText = (h1 && h1.textContent.trim()) || document.title || "";
    if (!titleText) return;

    const title = document.createElement("div");
    title.className = "print-page-title";
    title.setAttribute("aria-hidden", "true");
    title.appendChild(document.createTextNode(titleText));

    const subtitleText = subtitleEl ? subtitleEl.textContent.trim() : "";
    if (subtitleText) {
      const sub = document.createElement("span");
      sub.className = "print-page-subtitle";
      sub.textContent = subtitleText;
      title.appendChild(sub);
    }

    const content = document.querySelector(".container > .content, .content, main, .container");
    if (content) {
      content.insertAdjacentElement("afterbegin", title);
    } else {
      document.body.insertAdjacentElement("afterbegin", title);
    }
  }

  function prepareDocumentForPrint() {
    ensurePrintPageTitle();
    document.querySelectorAll("details").forEach(function (el) {
      if (!el.open) {
        el.dataset.printWasClosed = "1";
        el.open = true;
      }
    });
  }

  function restoreDocumentAfterPrint() {
    document.querySelectorAll('details[data-print-was-closed="1"]').forEach(function (el) {
      el.open = false;
      delete el.dataset.printWasClosed;
    });
  }

  // Labeled Save as PDF control (styles live in print.css — do not force a circle)
  if (!document.querySelector(".print-fab")) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "print-fab no-print";
    btn.title = "Save this page as PDF (Print → Save as PDF)";
    btn.setAttribute("aria-label", "Save this page as PDF");
    btn.innerHTML =
      '<svg class="print-fab-icon" viewBox="0 0 24 24" aria-hidden="true" focusable="false">' +
      '<path fill="currentColor" d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8l-6-6zm1 7V3.5L18.5 9H15zM8 13h8v2H8v-2zm0 4h8v2H8v-2z"/>' +
      "</svg><span>Save as PDF</span>";
    btn.addEventListener("click", function () {
      window.print();
    });
    document.body.appendChild(btn);
  }

  window.addEventListener("beforeprint", prepareDocumentForPrint);
  window.addEventListener("afterprint", restoreDocumentAfterPrint);

  // Back to top (circle) — sits above the Save as PDF pill
  if (!document.querySelector(".back-to-top-fab") && !document.querySelector(".scroll-to-top")) {
    const top = document.createElement("button");
    top.type = "button";
    top.className = "back-to-top-fab scroll-to-top no-print";
    top.title = "Back to top";
    top.setAttribute("aria-label", "Back to top");
    top.textContent = "↑";
    top.hidden = true;
    top.addEventListener("click", function () {
      window.scrollTo({ top: 0, behavior: "smooth" });
    });
    document.body.appendChild(top);
    window.addEventListener("scroll", function () {
      top.hidden = window.scrollY < 400;
    });
  }

  // Compat: data-open-search buttons → full search modal
  document.addEventListener("click", function (e) {
    const t = e.target.closest("[data-open-search]");
    if (t && typeof window.openSiteSearch === "function") {
      e.preventDefault();
      window.openSiteSearch();
    }
  });
})();
