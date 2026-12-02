(() => {
  const {
    $,
    api,
    money,
    clearFieldErrors,
    showErrors,
    progressBar,
    el,
    toast,
  } = FS;
  const MONTH_NAMES = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
  ];
  const state = { categories: [], items: [], editingId: null };

  $("month").value = new Date().toLocaleDateString("en-CA").slice(0, 7); // YYYY-MM

  function period() {
    const [year, month] = $("month").value.split("-").map(Number);
    return { month, year };
  }
  const periodLabel = () => {
    const p = period();
    return `${MONTH_NAMES[p.month - 1]} ${p.year}`;
  };

  async function loadCategories() {
    const r = await api("/api/categories");
    if (r.ok)
      state.categories = r.data.categories.filter((c) => c.type === "expense");
  }

  async function load() {
    const { month, year } = period();
    if (!month) return;
    const r = await api(`/api/budgets?month=${month}&year=${year}`);
    if (!r.ok) return toast("Could not load budgets.");
    state.items = r.data.items;
    render(r.data);
  }

  function tile(b) {
    const card = el("div", "tile");
    const head = el("div", "tile-head");
    head.append(
      el("strong", "", b.category),
      el("span", "pct level-text-" + b.level, `${Math.round(b.percent)}%`),
    );
    card.appendChild(head);

    card.appendChild(
      el("div", "tile-sub", `${money(b.spent)} of ${money(b.amount)}`),
    );
    card.appendChild(progressBar(b.percent, b.level));

    const left =
      b.remaining >= 0
        ? `${money(b.remaining)} left`
        : `${money(-b.remaining)} over budget`;
    card.appendChild(el("div", "tile-sub", left));
    if (b.message)
      card.appendChild(el("div", "tile-msg level-text-" + b.level, b.message));

    const actions = el("div", "tile-actions");
    const edit = el("button", "link-btn", "Edit");
    edit.type = "button";
    edit.addEventListener("click", () => openEdit(b));
    const del = el("button", "link-btn danger", "Delete");
    del.type = "button";
    del.addEventListener("click", () => remove(b));
    actions.append(edit, del);
    card.appendChild(actions);
    return card;
  }

  function render(d) {
    $("tiles").replaceChildren(...d.items.map(tile));
    $("empty").hidden = d.items.length > 0;

    $("summary-line").textContent = d.items.length
      ? `${periodLabel()}: ${money(d.total_spent)} spent of ${money(d.total_budget)} budgeted (${Math.round(d.total_percent)}%).`
      : `${periodLabel()}: no budgets yet.`;

    const strip = $("alerts");
    strip.replaceChildren(
      ...d.alerts.map((a) =>
        el("div", "alert-line level-" + a.level, a.message),
      ),
    );
    strip.hidden = d.alerts.length === 0;
  }

  // ---- add / edit ----
  const dialog = $("dialog");
  const form = $("form");

  function openAdd() {
    const used = new Set(state.items.map((i) => i.category_id));
    const free = state.categories.filter((c) => !used.has(c.id));
    if (free.length === 0)
      return toast("Every expense category already has a budget this month.");

    state.editingId = null;
    form.reset();
    clearFieldErrors(form);
    $("m-category").replaceChildren(
      ...free.map((c) => new Option(c.name, c.id)),
    );
    $("m-category").disabled = false;
    $("dlg-title").textContent = "Add budget";
    $("dlg-period").textContent = `For ${periodLabel()}`;
    dialog.showModal();
  }

  function openEdit(b) {
    state.editingId = b.id;
    form.reset();
    clearFieldErrors(form);
    $("m-category").replaceChildren(new Option(b.category, b.category_id));
    $("m-category").disabled = true;
    $("m-amount").value = b.amount;
    $("dlg-title").textContent = "Edit budget";
    $("dlg-period").textContent = `For ${periodLabel()}`;
    dialog.showModal();
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearFieldErrors(form);
    const { month, year } = period();
    const amount = $("m-amount").value;

    const r = state.editingId
      ? await api(`/api/budgets/${state.editingId}`, {
          method: "PUT",
          body: JSON.stringify({ amount }),
        })
      : await api("/api/budgets", {
          method: "POST",
          body: JSON.stringify({
            category_id: $("m-category").value,
            amount,
            month,
            year,
          }),
        });

    if (r.ok) {
      dialog.close();
      await load();
      return;
    }
    showErrors(form, r);
  });

  async function remove(b) {
    if (
      !confirm(
        `Delete the ${b.category} budget? Your transactions are not affected.`,
      )
    )
      return;
    const r = await api(`/api/budgets/${b.id}`, { method: "DELETE" });
    if (r.ok) load();
    else toast("Could not delete the budget.");
  }

  async function copyPrevious() {
    const r = await api("/api/budgets/copy-previous", {
      method: "POST",
      body: JSON.stringify(period()),
    });
    if (!r.ok) return toast("Could not copy budgets.");
    toast(
      r.data.created
        ? `Copied ${r.data.created} budget(s) from last month.`
        : "Nothing to copy: last month has no new budgets for this month.",
    );
    load();
  }

  $("add-btn").addEventListener("click", openAdd);
  $("copy-btn").addEventListener("click", copyPrevious);
  $("cancel-btn").addEventListener("click", () => dialog.close());
  $("month").addEventListener("change", load);

  loadCategories().then(load);
})();
