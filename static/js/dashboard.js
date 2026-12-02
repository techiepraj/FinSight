(() => {
  const $ = (s) => document.querySelector(s);
  const f = (n) => "₹" + Math.abs(Math.round(n)).toLocaleString("en-IN");
  const esc = (s) =>
    String(s).replace(
      /[&<>"']/g,
      (c) =>
        ({
          "&": "&amp;",
          "<": "&lt;",
          ">": "&gt;",
          '"': "&quot;",
          "'": "&#39;",
        })[c],
    );
  const css = (n) =>
    getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;

  const user = $("main.content").dataset.user;
  const KEY = "fs-dismissed-" + user;
  const TONES = [
    "#7f8fff",
    "#6aa9ff",
    "#8ed0ff",
    "#a8b4d4",
    "#cdd5ea",
    "#9aa6c9",
    "#b7c3e6",
  ];
  const IN_PHRASE = {
    this_month: "this month",
    last_month: "last month",
    last_30: "in the last 30 days",
    last_6_months: "in the last 6 months",
    this_year: "this year",
    all: "overall",
  };

  const S = {
    period: "this_month",
    data: null,
    cat: null,
    type: "",
    page: 1,
    pages: 1,
  };
  let dismissed = new Set();
  try {
    dismissed = new Set(JSON.parse(localStorage.getItem(KEY) || "[]"));
  } catch (e) {
    /* ignore */
  }
  let chart, searchTimer;

  // ---- count-up animation ----
  function tween(el, to) {
    const from = Number(el.dataset.v) || 0;
    el.dataset.v = to;
    if (reduced) {
      el.textContent = f(to);
      return;
    }
    const t0 = performance.now();
    (function step(t) {
      const k = Math.min((t - t0) / 900, 1),
        e = 1 - Math.pow(1 - k, 4);
      el.textContent = f(from + (to - from) * e);
      if (k < 1) requestAnimationFrame(step);
    })(t0);
  }

  const visibleAttention = () =>
    S.data.attention.filter((a) => !dismissed.has(a.key));

  // ---- headline ----
  function renderHead() {
    const d = S.data,
      v = d.verdict,
      h = $("#h1");
    if (v.amount === null) {
      h.textContent = v.before + " " + v.after;
    } else {
      h.innerHTML = `${esc(v.before)} <b class="mono" id="hv">${f(v.amount)}</b>${v.after.startsWith(".") ? "" : " "}${esc(v.after)}`;
      tween($("#hv"), v.amount);
    }
    let sub = "";
    if (d.rate === null) {
      sub = d.summary.count ? "No income was recorded in this period." : "";
    } else {
      sub = `<b>${d.rate}%</b> of your income was kept`;
      if (d.prev_rate !== null) {
        const diff = Math.round(d.rate - d.prev_rate);
        sub +=
          diff === 0
            ? `, the same as ${esc(d.prev_label)}`
            : `, ${Math.abs(diff)} point${Math.abs(diff) === 1 ? "" : "s"} ${diff > 0 ? "more" : "less"} than ${esc(d.prev_label)}`;
      }
      sub += ".";
    }
    if (d.has_data) {
      const n = visibleAttention().length;
      sub += n
        ? ` <b>${n} thing${n > 1 ? "s" : ""}</b> need${n > 1 ? "" : "s"} a look.`
        : " Nothing needs your attention.";
    }
    $("#hsub").innerHTML = sub;
    $("#empty-banner").hidden = d.has_data;
  }

  // ---- money flow diagram ----
  function renderFlow() {
    const fl = S.data.flow,
      svg = $("#flow");
    if (!fl.items.length && !(f1.saved > 0)) {
      svg.hidden = true;
      $("#flow-empty").hidden = false;
      return;
    }
    svg.hidden = false;
    $("#flow-empty").hidden = true;

    const H = 260,
      gap = 8,
      sc = H / fl.base,
      x1 = 14,
      x2 = 606,
      xm = (x1 + x2) / 2;
    const segs = fl.items.map((it, i) => ({
      k: it.category,
      id: it.category_id,
      amt: it.amount,
      pct: it.percent,
      col: TONES[i % TONES.length],
    }));
    if (fl.saved > 0)
      segs.push({
        k: "Saved",
        id: null,
        amt: fl.saved,
        pct: fl.saved_percent,
        col: "var(--good)",
        note: "saved",
      });

    let yl = 30,
      yr = 30,
      paths = "",
      nodes = "";
    segs.forEach((s) => {
      const h = Math.max(s.amt * sc, 2);
      paths += `<path class="rb" tabindex="0" role="button" aria-label="${esc(s.k)} ${f(s.amt)}" data-id="${s.id ?? ""}" data-k="${esc(s.k)}" data-note="${s.note || ""}" fill="${s.col}" d="M${x1} ${yl}C${xm} ${yl},${xm} ${yr},${x2} ${yr}L${x2} ${yr + h}C${xm} ${yr + h},${xm} ${yl + h},${x1} ${yl + h}Z"/>`;
      nodes +=
        `<rect x="606" y="${yr}" width="10" height="${h}" rx="3" fill="${s.col}"/>` +
        `<text x="628" y="${yr + h / 2 + 4}">${esc(s.k)}<tspan fill="var(--muted)"> ${Math.round(s.pct)}%</tspan></text>` +
        `<text class="nv" x="796" y="${yr + h / 2 + 4}">${f(s.amt)}</text>`;
      yl += h;
      yr += h + gap;
    });

    const over = fl.overspent > 0;
    const left =
      `<text class="t" x="0" y="16">${over ? "Spent" : "Income"}</text>` +
      `<text class="nv" x="190" y="16" style="text-anchor:start">${f(over ? fl.expense : fl.income)}</text>` +
      `<rect x="0" y="30" width="14" height="${H}" rx="3" fill="${over ? "var(--bad)" : "var(--ink)"}"/>` +
      (over
        ? `<text x="0" y="${H + 52}" style="fill:var(--bad)">Spending is ${f(fl.overspent)} above income</text>`
        : "");
    svg.innerHTML = left + paths + nodes;
  }

  // ---- needs attention ----
  function renderQueue() {
    const items = visibleAttention();
    $("#queue").innerHTML = items
      .map(
        (a) =>
          `<li data-key="${esc(a.key)}"><span class="dot ${esc(a.kind)}"></span><div><b>${esc(a.title)}</b><small>${esc(a.text)}</small><button class="btn" type="button">${esc(a.action)}</button></div></li>`,
      )
      .join("");
    $("#qn").textContent = items.length;
    $("#clear").hidden = items.length > 0;
  }

  // ---- budgets and goal (filled in by the next phase; friendly empty states until then) ----
  function renderBudgetsGoal() {
    const d = S.data,
      buds = d.budgets && d.budgets.items ? d.budgets.items.slice(0, 4) : [];
    $("#buds").innerHTML = buds.length
      ? buds
          .map((b) => {
            const c = b.percent >= 90 ? "x" : b.percent >= 70 ? "w" : "";
            return `<div class="bud"><div>${esc(b.category)}<span class="mono">${Math.round(b.percent)}%</span></div><div class="track"><i class="${c}" style="width:${Math.min(b.percent, 100)}%"></i></div>${b.message ? `<em class="${c}">${esc(b.message)}</em>` : ""}</div>`;
          })
          .join("")
      : `<div class="empty">Budgets you set will show their progress here.</div>`;

    const g = d.goals && d.goals[0];
    $("#goal").innerHTML = g
      ? `<div class="big mono">${f(g.current)}</div><small>${esc(g.name)} · of ${f(g.target)} · ${Math.round(g.percent)}%</small><div class="progress" style="margin-top:14px"><i class="bar level-ok" style="width:${Math.min(g.percent, 100)}%"></i></div><small>${esc(g.status)}</small>`
      : `<div class="empty">Financial goals you create will show their progress here.</div>`;
  }

  // ---- cash flow chart ----
  function renderChart() {
    if (chart) chart.destroy();
    const m = S.data.monthly,
      hi = S.data.highlight;
    const mu = css("--muted"),
      ln = css("--line"),
      ice = css("--ice"),
      ink = css("--ink");
    const col = (strong, soft) =>
      m.labels.map((_, i) =>
        hi === null || hi === undefined || i === hi ? strong : soft,
      );
    chart = new Chart($("#bars"), {
      type: "bar",
      data: {
        labels: m.labels.map((l) => l.split(" ")[0]),
        datasets: [
          {
            label: "Income",
            data: m.income,
            backgroundColor: col(ink, "#8b93a755"),
            borderRadius: 5,
            barPercentage: 0.8,
          },
          {
            label: "Expenses",
            data: m.expense,
            backgroundColor: col(ice, "#8b93a722"),
            borderRadius: 5,
            barPercentage: 0.8,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          x: {
            ticks: { color: mu },
            grid: { display: false },
            border: { display: false },
          },
          y: {
            ticks: { color: mu, callback: (v) => "₹" + v / 1000 + "k" },
            grid: { color: ln },
            border: { display: false },
          },
        },
        plugins: {
          legend: { display: false },
          tooltip: {
            backgroundColor: css("--pop"),
            titleColor: ink,
            bodyColor: ink,
            borderColor: ln,
            borderWidth: 1,
            padding: 11,
            callbacks: { label: (c) => c.dataset.label + " " + f(c.parsed.y) },
          },
        },
      },
    });
  }

  // ---- transactions list (uses the Phase 4 API) ----
  async function loadTx() {
    const d = S.data,
      p = new URLSearchParams();
    if (d.range) {
      p.set("date_from", d.range.start);
      p.set("date_to", d.range.end);
    }
    if (S.type) p.set("type", S.type);
    if (S.cat) p.set("category_id", S.cat.id);
    const q = $("#q").value.trim();
    if (q) p.set("search", q);
    p.set("page", S.page);

    const res = await fetch("/api/transactions?" + p, {
      credentials: "same-origin",
    });
    if (res.status === 401) {
      window.location.href = "/login";
      return;
    }
    if (!res.ok) {
      $("#tb").innerHTML =
        `<tr><td colspan="4" class="empty">Could not load transactions.</td></tr>`;
      return;
    }
    const j = await res.json();
    S.pages = j.pages;
    S.page = j.page;

    $("#tb").innerHTML = j.items.length
      ? j.items
          .map((x) => {
            const date = new Date(x.date + "T00:00:00").toLocaleDateString(
              "en-IN",
              { day: "numeric", month: "short" },
            );
            const inc = x.type === "income";
            return `<tr><td class="m mono">${date}</td><td>${esc(x.title)}<span class="cat">${esc(x.category)}</span></td><td class="m">${esc(x.payment_method)}</td><td class="n ${inc ? "inc" : ""}">${inc ? "+" : "−"}${f(Number(x.amount))}</td></tr>`;
          })
          .join("")
      : `<tr><td colspan="4" class="empty">No transactions match these filters.</td></tr>`;

    $("#fc").textContent =
      `${j.total} shown · in ${f(Number(j.income_total))} · out ${f(Number(j.expense_total))}`;
    $("#pg").textContent = `Page ${j.page} of ${j.pages}`;
    $("#prev").disabled = j.page <= 1;
    $("#next").disabled = j.page >= j.pages;
    $("#catchip").innerHTML = S.cat
      ? `<span class="chip">${esc(S.cat.name)}<button type="button" id="cx" aria-label="Clear category filter">✕</button></span>`
      : "";
  }
  function renderUpcoming() {
    const u = S.data.upcoming || [];
    $("#uptot").textContent = u.length
      ? f(u.reduce((a, x) => a + x.amount, 0))
      : "";
    $("#up-empty").hidden = u.length > 0;
    $("#up").innerHTML = u
      .map((x) => {
        const when =
          x.days_until < 0
            ? "overdue"
            : x.days_until === 0
              ? "today"
              : `in ${x.days_until} day${x.days_until > 1 ? "s" : ""}`;
        return `<li><div>${esc(x.name)}<small>${when} · ${esc(x.billing_cycle)}</small></div><b class="mono">${f(x.amount)}</b></li>`;
      })
      .join("");
  }

  function renderAll() {
    renderHead();
    renderFlow();
    renderQueue();
    renderBudgetsGoal();
    renderChart();
    renderUpcoming();
  }

  async function load() {
    const res = await fetch(
      "/api/dashboard?period=" + encodeURIComponent(S.period),
      { credentials: "same-origin" },
    );
    if (res.status === 401) {
      window.location.href = "/login";
      return;
    }
    if (!res.ok) {
      $("#page-error").textContent =
        "Could not load the dashboard. Please refresh the page.";
      $("#page-error").hidden = false;
      return;
    }
    $("#page-error").hidden = true;
    S.data = await res.json();
    S.cat = null;
    S.page = 1;
    renderAll();
    loadTx();
  }

  // ---- events ----
  $("#per").addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    S.period = b.dataset.p;
    document
      .querySelectorAll("#per button")
      .forEach((x) => x.classList.toggle("on", x === b));
    load();
  });
  $("#ty").addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    S.type = b.dataset.t;
    S.page = 1;
    document
      .querySelectorAll("#ty button")
      .forEach((x) => x.classList.toggle("on", x === b));
    loadTx();
  });
  $("#q").addEventListener("input", () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      S.page = 1;
      loadTx();
    }, 300);
  });
  $("#prev").addEventListener("click", () => {
    S.page -= 1;
    loadTx();
  });
  $("#next").addEventListener("click", () => {
    S.page += 1;
    loadTx();
  });
  $("#catchip").addEventListener("click", (e) => {
    if (e.target.closest("#cx")) {
      S.cat = null;
      S.page = 1;
      loadTx();
    }
  });

  const flow = $("#flow");
  flow.addEventListener("mouseover", (e) => {
    const r = e.target.closest(".rb");
    flow.querySelectorAll(".hot").forEach((x) => x.classList.remove("hot"));
    if (r) {
      r.classList.add("hot");
      flow.classList.add("dim");
    } else flow.classList.remove("dim");
  });
  flow.addEventListener("mouseleave", () => {
    flow.classList.remove("dim");
    flow.querySelectorAll(".hot").forEach((x) => x.classList.remove("hot"));
  });
  function pick(r) {
    if (r.dataset.note === "saved") {
      FS.toast("Saved money has no transactions. It is what remains.");
      return;
    }
    if (!r.dataset.id) {
      FS.toast("This groups several small categories.");
      return;
    }
    const id = Number(r.dataset.id);
    S.cat = S.cat && S.cat.id === id ? null : { id, name: r.dataset.k };
    S.page = 1;
    loadTx().then(() => {
      if (S.cat)
        $("#tb")
          .closest(".card")
          .scrollIntoView({
            behavior: reduced ? "auto" : "smooth",
            block: "center",
          });
    });
  }
  flow.addEventListener("click", (e) => {
    const r = e.target.closest(".rb");
    if (r) pick(r);
  });
  flow.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && e.target.classList.contains("rb")) pick(e.target);
  });

  $("#queue").addEventListener("click", (e) => {
    const b = e.target.closest(".btn");
    if (!b) return;
    const li = b.closest("li");
    dismissed.add(li.dataset.key);
    try {
      localStorage.setItem(KEY, JSON.stringify([...dismissed]));
    } catch (err) {
      /* ignore */
    }
    li.classList.add("gone");
    setTimeout(
      () => {
        renderQueue();
        renderHead();
      },
      reduced ? 0 : 350,
    );
  });

  document.addEventListener("fs-theme", () => {
    if (S.data) renderChart();
  });

  // ---- Ask FinSight: answers come only from the numbers already on this page ----
  const SUGGEST = [
    "How much did I spend?",
    "How much did I save?",
    "Which category costs me most?",
  ];
  $("#sug").innerHTML = SUGGEST.map(
    (s) => `<button type="button">${esc(s)}</button>`,
  ).join("");

  function answer(q) {
    q = q.toLowerCase();
    const d = S.data;
    if (!d || !d.has_data)
      return "Add a few transactions first, then I can answer questions about them.";
    const when = IN_PHRASE[d.period] || "in this period",
      s = d.summary;
    if (/categor|costs?|most|biggest|largest/.test(q)) {
      const c = d.categories[0];
      return c
        ? `${c.category} is your largest expense ${when}: ${f(c.amount)}, which is ${Math.round(c.percent)}% of your spending.`
        : `You have no expenses ${when}.`;
    }
    if (/spen|spent|expens/.test(q)) {
      const c = d.categories[0];
      return (
        `You spent ${f(s.expense)} ${when}.` +
        (c ? ` ${c.category} was the largest part at ${f(c.amount)}.` : "")
      );
    }
    if (/sav|kept|left|ahead/.test(q)) {
      return s.savings_rate === null
        ? `You have recorded no income ${when}, so I cannot work out a savings rate. Your spending was ${f(s.expense)}.`
        : `You ${s.savings >= 0 ? "saved" : "overspent by"} ${f(s.savings)} ${when}, which is ${s.savings_rate}% of your income.`;
    }
    return "I can answer questions about your spending, savings and biggest categories. Try one of the suggestions.";
  }
  function ask(q) {
    if (!q.trim()) return;
    $("#reply").innerHTML =
      `<div class="reply"><span id="rt"></span><small>Based only on your own data. Descriptive, not financial advice.</small></div>`;
    const text = answer(q),
      el = $("#rt");
    if (reduced) {
      el.textContent = text;
      return;
    }
    let i = 0;
    const timer = setInterval(() => {
      el.textContent = text.slice(0, ++i);
      if (i >= text.length) clearInterval(timer);
    }, 14);
  }
  $("#sug").addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (b) ask(b.textContent);
  });
  $("#askf").addEventListener("submit", (e) => {
    e.preventDefault();
    ask($("#askq").value);
    $("#askq").value = "";
  });

  load();
})();
