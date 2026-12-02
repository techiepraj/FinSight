(() => {
  const root = document.documentElement;
  const $ = (s) => document.querySelector(s);

  // ---- toast ----
  function toast(message) {
    document.querySelectorAll(".toast").forEach((t) => t.remove());
    const el = document.createElement("div");
    el.className = "toast";
    el.textContent = message;
    document.body.appendChild(el);
    setTimeout(() => el.remove(), 2600);
  }
  window.FS = { toast };

  // ---- theme ----
  function setTheme(theme) {
    root.setAttribute("data-theme", theme);
    try {
      localStorage.setItem("fs-theme", theme);
    } catch (e) {
      /* storage may be blocked */
    }
    document.dispatchEvent(new CustomEvent("fs-theme"));
  }
  function toggleTheme() {
    setTheme(root.getAttribute("data-theme") === "dark" ? "light" : "dark");
  }
  const themeBtn = $("#theme-btn");
  if (themeBtn) themeBtn.addEventListener("click", toggleTheme);

  // ---- command palette (⌘K / Ctrl+K) ----
  const pal = $("#palette");
  if (pal) {
    let cmds = [];
    try {
      cmds = JSON.parse(pal.dataset.cmds);
    } catch (e) {
      /* ignore */
    }
    cmds.push({ name: "Switch theme", kind: "Action", action: "theme" });

    const list = $("#palette-list");
    const input = $("#palette-q");

    function fill(term = "") {
      list.replaceChildren();
      cmds
        .filter((c) => c.name.toLowerCase().includes(term.toLowerCase()))
        .forEach((c) => {
          const li = document.createElement("li");
          const b = document.createElement("button");
          b.type = "button";
          b.append(document.createTextNode(c.name));
          const s = document.createElement("span");
          s.textContent = c.kind;
          b.appendChild(s);
          b.addEventListener("click", () => {
            pal.close();
            if (c.action === "theme") toggleTheme();
            else if (c.url) window.location.href = c.url;
          });
          li.appendChild(b);
          list.appendChild(li);
        });
    }
    function open() {
      fill();
      input.value = "";
      pal.showModal();
      input.focus();
    }

    $("#open-palette").addEventListener("click", open);
    input.addEventListener("input", () => fill(input.value));
    pal.addEventListener("click", (e) => {
      if (e.target === pal) pal.close();
    });
    document.addEventListener("keydown", (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        pal.open ? pal.close() : open();
      }
    });
  }

  // ---- close the account menu when clicking elsewhere ----
  document.addEventListener("click", (e) => {
    const box = $(".userbox");
    if (box && !box.contains(e.target)) box.removeAttribute("open");
  });

  // ---- spotlight effect on cards ----
  document.addEventListener("pointermove", (e) => {
    const card = e.target.closest && e.target.closest(".card");
    if (!card) return;
    const r = card.getBoundingClientRect();
    card.style.setProperty("--mx", e.clientX - r.left + "px");
    card.style.setProperty("--my", e.clientY - r.top + "px");
  });
})();
