window.FS = Object.assign(
  window.FS || {},
  (() => {
    const csrf = document.querySelector('meta[name="csrf-token"]').content;
    const $ = (id) => document.getElementById(id);
    const inr0 = new Intl.NumberFormat("en-IN", {
      style: "currency",
      currency: "INR",
      maximumFractionDigits: 0,
    });
    const inr2 = new Intl.NumberFormat("en-IN", {
      style: "currency",
      currency: "INR",
    });
    const money = (n) => (Number.isInteger(n) ? inr0 : inr2).format(n);

    async function api(url, options = {}) {
      const res = await fetch(url, {
        credentials: "same-origin",
        ...options,
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrf },
      });
      let data = null;
      try {
        data = await res.json();
      } catch (e) {
        /* no JSON body */
      }
      if (res.status === 401) window.location.href = "/login";
      return { ok: res.ok, status: res.status, data };
    }

    function clearFieldErrors(root = document) {
      root
        .querySelectorAll(".field-error")
        .forEach((el) => (el.textContent = ""));
      root.querySelectorAll(".form-error").forEach((el) => {
        el.hidden = true;
        el.textContent = "";
      });
    }

    // Show {field: message} next to the inputs; other messages go to the box with class form-error
    function showErrors(
      root,
      r,
      fallback = "Something went wrong. Please try again.",
    ) {
      if (r.data && r.data.errors) {
        for (const [field, message] of Object.entries(r.data.errors)) {
          const el = root.querySelector("#err-" + field);
          if (el) el.textContent = message;
        }
        return;
      }
      const box = root.querySelector(".form-error");
      if (box) {
        box.textContent = (r.data && r.data.error) || fallback;
        box.hidden = false;
      }
    }

    function progressBar(percent, level) {
      const wrap = document.createElement("div");
      wrap.className = "progress";
      const bar = document.createElement("i");
      bar.className = "bar level-" + level;
      bar.style.width = Math.min(Math.max(percent, 0), 100) + "%";
      wrap.appendChild(bar);
      return wrap;
    }

    function el(tag, className, text) {
      const node = document.createElement(tag);
      if (className) node.className = className;
      if (text !== undefined) node.textContent = text;
      return node;
    }

    return { $, api, money, clearFieldErrors, showErrors, progressBar, el };
  })(),
);
