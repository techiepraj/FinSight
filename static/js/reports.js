(() => {
  const { $, api, money, el, toast } = FS;
  const pct = (v) => (v === null || v === undefined ? "n/a" : v + "%");

  function section(title) {
    const card = el("section", "card");
    card.appendChild(el("h2", "", title));
    return card;
  }
  function table(card, head, rows, right = []) {
    const wrap = el("div", "tw"),
      t = el("table"),
      thead = el("thead"),
      hr = el("tr");
    head.forEach((h, i) =>
      hr.appendChild(el("th", right.includes(i) ? "n" : "", h)),
    );
    thead.appendChild(hr);
    const tb = el("tbody");
    rows.forEach((r) => {
      const tr = el("tr");
      r.forEach((c, i) =>
        tr.appendChild(el("td", right.includes(i) ? "n" : "", String(c))),
      );
      tb.appendChild(tr);
    });
    t.append(thead, tb);
    wrap.appendChild(t);
    card.appendChild(wrap);
  }
  function note(card, text, cls) {
    card.appendChild(el("p", cls || "muted", text));
  }

  function render(d) {
    const root = $("report");
    const out = [];

    const head = section("Summary");
    const s = d.summary;
    table(
      head,
      ["Income", "Expenses", "Savings", "Savings rate", "Transactions"],
      [
        [
          money(s.income),
          money(s.expense),
          money(s.savings),
          pct(s.savings_rate),
          s.count,
        ],
      ],
      [0, 1, 2, 3, 4],
    );
    note(
      head,
      `${d.period_label}${d.range ? ` (${d.range.start} to ${d.range.end})` : ""} · prepared for ${d.user} · ${d.generated}`,
    );
    out.push(head);

    const m = section("Income, expenses and savings by month");
    table(
      m,
      ["Month", "Income", "Expenses", "Savings", "Rate"],
      d.savings.rows.map((r) => [
        r.label + (r.partial ? " (so far)" : ""),
        money(r.income),
        money(r.expense),
        money(r.savings),
        pct(r.rate),
      ]),
      [1, 2, 3, 4],
    );
    d.savings.statements.forEach((t) => note(m, t));
    out.push(m);

    const c = section("Spending by category");
    if (d.categories.length)
      table(
        c,
        ["Category", "Amount", "Share"],
        d.categories.map((x) => [x.category, money(x.amount), x.percent + "%"]),
        [1, 2],
      );
    else note(c, "No expenses in this period.");
    out.push(c);

    if (d.largest.length) {
      const l = section("Largest expenses");
      table(
        l,
        ["Date", "Description", "Category", "Amount"],
        d.largest.map((x) => [x.date, x.title, x.category, money(x.amount)]),
        [3],
      );
      out.push(l);
    }

    const b = section("Budgets this month");
    if (d.budgets.items.length)
      table(
        b,
        ["Category", "Budget", "Spent", "Used"],
        d.budgets.items.map((i) => [
          i.category,
          money(i.amount),
          money(i.spent),
          Math.round(i.percent) + "%",
        ]),
        [1, 2, 3],
      );
    else note(b, "No budgets set for this month.");
    d.budgets.alerts.forEach((a) =>
      note(b, a.message, "alert-line level-" + a.level),
    );
    out.push(b);

    const g = section("Financial goals");
    if (d.goals.length)
      table(
        g,
        ["Goal", "Target", "Saved", "Progress", "Status"],
        d.goals.map((x) => [
          x.name,
          money(x.target),
          money(x.current),
          Math.round(x.percent) + "%",
          x.status,
        ]),
        [1, 2, 3],
      );
    else note(g, "No goals set.");
    out.push(g);

    const sub = section("Subscriptions");
    if (d.subscriptions.items.length) {
      table(
        sub,
        ["Name", "Billing", "Amount", "Per month", "Status"],
        d.subscriptions.items.map((x) => [
          x.name,
          x.billing_cycle,
          money(x.amount),
          money(x.monthly),
          x.status,
        ]),
        [2, 3],
      );
      note(
        sub,
        `Active subscriptions cost about ${money(d.subscriptions.monthly_total)} a month (${money(d.subscriptions.yearly_total)} a year).`,
      );
    } else note(sub, "No subscriptions recorded.");
    out.push(sub);

    const f = section("Expense forecast");
    if (d.forecast.ready) {
      note(
        f,
        `Estimated expenses for ${d.forecast.next_label}: ${money(d.forecast.estimate)} (likely between ${money(d.forecast.low)} and ${money(d.forecast.high)}).`,
        "",
      );
      note(f, d.forecast.explain);
      note(f, d.forecast.disclaimer);
    } else note(f, d.forecast.message);
    out.push(f);

    const u = section("Unusual spending");
    if (d.unusual.length)
      d.unusual.forEach((x) =>
        note(
          u,
          `${x.date}: ${x.title} (${money(x.amount)}) is significantly higher than your typical ${x.category} transactions (about ${money(x.typical)}). This is unusual, not necessarily wrong.`,
          "",
        ),
      );
    else note(u, "Nothing unusual was found in this period.");
    out.push(u);

    if (d.insights.length) {
      const i = section("Insights");
      d.insights.forEach((t) => note(i, "• " + t, ""));
      out.push(i);
    }
    root.replaceChildren(...out);
  }

  async function load() {
    const period = $("period").value;
    $("pdf-link").href =
      "/reports/download.pdf?period=" + encodeURIComponent(period);
    const r = await api("/api/reports?period=" + encodeURIComponent(period));
    if (!r.ok) return toast("Could not build the report.");
    render(r.data);
  }

  $("period").addEventListener("change", load);
  $("print-btn").addEventListener("click", () => window.print());
  load();
})();
