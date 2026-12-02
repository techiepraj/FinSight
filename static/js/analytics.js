(() => {
  const { $, api, money, el } = FS;
  const css = (n) =>
    getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  let chart, last;

  const change = (p) =>
    p === null || p === undefined
      ? "–"
      : `${p > 0 ? "Up" : p < 0 ? "Down" : "Same"} ${Math.abs(Math.round(p))}%`;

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
    const box = $("highlights");
    box.replaceChildren(
      ...items.map(([k, v]) => {
        const row = el("div", "kv");
        row.append(el("span", "muted", k), el("b", "", v));
        return row;
      }),
    );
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
    const ready = fc.ready;
    $("fc-ready").hidden = !ready;
    $("fc-not").hidden = ready;
    if (!ready) {
      $("fc-not").textContent =
        `${fc.message} You have ${fc.months_available} full month${fc.months_available === 1 ? "" : "s"} of history; at least ${fc.months_needed} are needed.`;
      return;
    }
    $("fc-est").textContent = money(fc.estimate);
    $("fc-range").textContent =
      `Likely between ${money(fc.low)} and ${money(fc.high)} in ${fc.next_label}`;
    $("fc-explain").textContent = fc.explain;
    $("fc-disc").textContent = fc.disclaimer;

    if (chart) chart.destroy();
    const mu = css("--muted"),
      ln = css("--line"),
      ink = css("--ink"),
      ice = css("--ice");
    const labels = [
      ...fc.history.map((h) => h.label.split(" ")[0]),
      fc.next_label.split(" ")[0] + " (est.)",
    ];
    chart = new Chart($("fc-chart"), {
      type: "bar",
      data: {
        labels,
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
  }

  document.addEventListener("fs-theme", () => {
    if (last && last.forecast.ready) forecast(last.forecast);
  });
  api("/api/analytics").then((r) => {
    if (r.ok) {
      last = r.data;
      render(r.data);
    }
  });
})();
