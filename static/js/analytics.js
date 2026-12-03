(() => {
  const { $, api, money, el } = FS;
  const css = (n) =>
    getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  let fcChart,
    trChart,
    last,
    by = "day";

  const change = (p) =>
    p === null || p === undefined
      ? "–"
      : `${p > 0 ? "Up" : p < 0 ? "Down" : "Same"} ${Math.abs(Math.round(p))}%`;
  const kv = (k, v) => {
    const row = el("div", "kv");
    row.append(el("span", "muted", k), el("b", "", v));
    return row;
  };

  // ---------- spending trends ----------
  async function trend() {
    const range = $("tr-range").value;
    const p = new URLSearchParams({ range, by });
    if (range === "custom") {
      p.set("from", $("tr-from").value);
      p.set("to", $("tr-to").value);
    }
    const r = await api("/api/analytics/trend?" + p);
    if (!r.ok) {
      $("tr-msg").textContent =
        (r.data && r.data.error) || "Could not load the trend.";
      return;
    }
    const d = r.data;
    $("tr-msg").textContent =
      d.by !== by ? `Grouped by ${d.by} so the chart stays readable.` : "";
    $("tr-sum").textContent =
      `Spent ${money(d.total_expense)} · earned ${money(d.total_income)} · average ${money(d.average_expense)} per ${d.by}`;

    if (trChart) trChart.destroy();
    const mu = css("--muted"),
      ln = css("--line"),
      ink = css("--ink"),
      ice = css("--ice");
    trChart = new Chart($("tr-chart"), {
      data: {
        labels: d.labels,
        datasets: [
          {
            type: "bar",
            label: "Expenses",
            data: d.expense,
            backgroundColor: ice,
            borderRadius: 4,
          },
          {
            type: "line",
            label: "Income",
            data: d.income,
            borderColor: ink,
            backgroundColor: ink,
            borderWidth: 2,
            pointRadius: d.labels.length > 40 ? 0 : 3,
            tension: 0.25,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          x: {
            ticks: { color: mu, maxTicksLimit: 12 },
            grid: { display: false },
            border: { display: false },
          },
          y: {
            ticks: {
              color: mu,
              callback: (v) => "₹" + v.toLocaleString("en-IN"),
            },
            grid: { color: ln },
            border: { display: false },
          },
        },
        plugins: {
          legend: { labels: { color: mu, usePointStyle: true } },
          tooltip: {
            callbacks: {
              label: (c) => `${c.dataset.label}: ${money(c.parsed.y)}`,
            },
          },
        },
      },
    });
  }

  $("tr-range").addEventListener("change", () => {
    const custom = $("tr-range").value === "custom";
    $("tr-custom").hidden = !custom;
    $("tr-custom").style.display = custom ? "flex" : "none";
    if (!custom) trend();
  });
  $("tr-apply").addEventListener("click", trend);
  $("tr-by").addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    by = b.dataset.by;
    document
      .querySelectorAll("#tr-by button")
      .forEach((x) => x.classList.toggle("on", x === b));
    trend();
  });

  // ---------- the rest of the page ----------
  function highlights(o) {
    const items = [];
    if (o.largest_expense)
      items.push([
        "Largest expense",
        `${money(o.largest_expense.amount)} · ${o.largest_expense.title}`,
      ]);
    if (o.highest_category)
      items.push([
        "Highest category this month",
        `${o.highest_category.category} · ${money(o.highest_category.amount)}`,
      ]);
    if (o.lowest_category)
      items.push([
        "Lowest category this month",
        `${o.lowest_category.category} · ${money(o.lowest_category.amount)}`,
      ]);
    items.push(["Transactions recorded", String(o.transactions)]);
    items.push([
      "Year over year",
      o.yoy
        ? `Expenses ${change(o.yoy.expense_change).toLowerCase()}, income ${change(o.yoy.income_change).toLowerCase()}`
        : "Needs data from last year",
    ]);
    $("highlights").replaceChildren(...items.map(([k, v]) => kv(k, v)));
  }

  function categories(o) {
    $("cat-hint").textContent = o.month_label;
    const rows = o.categories.map((c) => {
      const tr = el("tr");
      tr.append(
        el("td", "", c.category),
        el("td", "n", money(c.amount)),
        el("td", "n m", Math.round(c.percent) + "%"),
        el("td", "n m", c.previous ? money(c.previous) : "–"),
        el("td", "n", change(c.change)),
      );
      return tr;
    });
    if (!rows.length) {
      const tr = el("tr"),
        td = el("td", "empty", "No expenses recorded this month yet.");
      td.colSpan = 5;
      tr.appendChild(td);
      rows.push(tr);
    }
    $("cat-rows").replaceChildren(...rows);
  }

  function forecast(fc) {
    $("fc-hint").textContent = "next month: " + fc.next_label;
    $("fc-ready").hidden = !fc.ready;
    $("fc-not").hidden = fc.ready;
    if (!fc.ready) {
      $("fc-not").textContent =
        `${fc.message} You have ${fc.months_available} full month${fc.months_available === 1 ? "" : "s"} of history; at least ${fc.months_needed} are needed.`;
      return;
    }
    $("fc-est").textContent = money(fc.estimate);
    $("fc-range").textContent =
      `Likely between ${money(fc.low)} and ${money(fc.high)} in ${fc.next_label}`;
    $("fc-explain").textContent = fc.explain;
    $("fc-disc").textContent = fc.disclaimer;
    if (fcChart) fcChart.destroy();
    const mu = css("--muted"),
      ln = css("--line"),
      ink = css("--ink"),
      ice = css("--ice");
    fcChart = new Chart($("fc-chart"), {
      type: "bar",
      data: {
        labels: [
          ...fc.history.map((h) => h.label.split(" ")[0]),
          fc.next_label.split(" ")[0] + " (est.)",
        ],
        datasets: [
          {
            label: "Actual",
            data: [...fc.history.map((h) => h.expense), null],
            backgroundColor: ink,
            borderRadius: 5,
            barPercentage: 0.7,
          },
          {
            label: "Estimate",
            data: [...fc.history.map(() => null), fc.estimate],
            backgroundColor: "transparent",
            borderColor: ice,
            borderWidth: 2,
            borderDash: [6, 5],
            borderRadius: 5,
            barPercentage: 0.7,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          x: {
            stacked: true,
            ticks: { color: mu },
            grid: { display: false },
            border: { display: false },
          },
          y: {
            stacked: true,
            ticks: { color: mu, callback: (v) => "₹" + v / 1000 + "k" },
            grid: { color: ln },
            border: { display: false },
          },
        },
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              label: (c) => `${c.dataset.label}: ${money(c.parsed.y)}`,
            },
          },
        },
      },
    });
  }

  function extras(ex) {
    if (!ex.has_data) return;
    const s = ex.savings;
    $("sv-avg").textContent =
      s.avg_savings === null ? "–" : money(s.avg_savings);
    $("sv-list").replaceChildren(
      ...(s.statements.length
        ? s.statements.map((t) => el("p", "muted", t))
        : [el("p", "muted", "Two full months of data are needed to compare.")]),
    );

    $("mt-rows").replaceChildren(
      ...s.rows.map((r) => {
        const tr = el("tr");
        tr.append(
          el("td", "", r.label + (r.partial ? " (so far)" : "")),
          el("td", "n", money(r.income)),
          el("td", "n", money(r.expense)),
          el("td", "n " + (r.savings >= 0 ? "inc" : "neg"), money(r.savings)),
          el("td", "n m", r.rate === null ? "n/a" : r.rate + "%"),
        );
        return tr;
      }),
    );

    $("un-empty").hidden = ex.unusual.length > 0;
    $("un-list").replaceChildren(
      ...ex.unusual.map((u) => {
        const box = el("div", "kvblock");
        box.append(
          el("b", "", `${u.title} · ${money(u.amount)} · ${u.category}`),
          el(
            "p",
            "muted",
            `This amount is significantly higher than your typical ${u.category} transactions (about ${money(u.typical)}). Unusual does not mean something is wrong.`,
          ),
        );
        return box;
      }),
    );

    $("in-empty").hidden = ex.insights.length > 0;
    $("in-list").replaceChildren(...ex.insights.map((t) => el("div", "kv", t)));
  }

  function render(d) {
    const o = d.overview;
    $("no-data").hidden = o.has_data;
    if (!o.has_data) {
      $("page").hidden = true;
      return;
    }
    $("k-avg").textContent =
      o.avg_monthly_expense === null ? "–" : money(o.avg_monthly_expense);
    $("k-avg-s").textContent =
      o.avg_monthly_expense === null
        ? "Needs one full month of data"
        : "over complete months";
    $("k-daily").textContent = money(o.avg_daily_spending);
    $("k-daily-s").textContent = o.month_label + ", so far";
    $("k-inc").textContent = change(o.income_change);
    $("k-exp").textContent = change(o.expense_change);
    highlights(o);
    categories(o);
    forecast(d.forecast);
    extras(d.extras);
    trend();
  }

  document.addEventListener("fs-theme", () => {
    if (last && last.overview.has_data) {
      forecast(last.forecast);
      trend();
    }
  });
  api("/api/analytics").then((r) => {
    if (r.ok) {
      last = r.data;
      render(r.data);
    }
  });
})();
