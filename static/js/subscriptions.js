(() => {
  const { $, api, money, el, clearFieldErrors, showErrors, toast } = FS;
  const state = { items: [], categories: [], editingId: null };
  const fmt = (iso) =>
    new Date(iso + "T00:00:00").toLocaleDateString("en-IN", {
      day: "numeric",
      month: "short",
      year: "numeric",
    });

  function dueText(s) {
    if (s.status !== "active") return "";
    if (s.days_until < 0)
      return `Overdue by ${-s.days_until} day${s.days_until === -1 ? "" : "s"}`;
    if (s.days_until === 0) return "Due today";
    if (s.days_until <= 7)
      return `In ${s.days_until} day${s.days_until === 1 ? "" : "s"}`;
    return "";
  }

  function row(s) {
    const tr = el("tr");
    const name = el("td", "", s.name);
    if (s.category) name.appendChild(el("span", "cat", s.category));
    tr.appendChild(name);
    tr.appendChild(
      el(
        "td",
        "m",
        s.billing_cycle[0].toUpperCase() + s.billing_cycle.slice(1),
      ),
    );

    const next = el("td", "m mono", fmt(s.next_payment_date));
    const due = dueText(s);
    if (due)
      next.appendChild(
        el("span", s.overdue ? "off-text" : "warn-text", "  " + due),
      );
    tr.appendChild(next);

    tr.append(
      el("td", "n", money(s.amount)),
      el("td", "n m", money(s.monthly)),
    );
    tr.appendChild(
      el(
        "td",
        s.status === "active" ? "on-text" : "m",
        s.status[0].toUpperCase() + s.status.slice(1),
      ),
    );

    const act = el("td");
    const btn = (text, cls, fn) => {
      const b = el("button", cls, text);
      b.type = "button";
      b.addEventListener("click", fn);
      return b;
    };
    if (s.status === "active")
      act.appendChild(btn("Mark paid", "link-btn", () => paid(s)));
    act.append(
      btn("Edit", "link-btn", () => openEdit(s)),
      btn("Delete", "link-btn danger", () => remove(s)),
    );
    tr.appendChild(act);
    return tr;
  }

  async function load() {
    const r = await api("/api/subscriptions");
    if (!r.ok) return toast("Could not load subscriptions.");
    state.items = r.data.items;
    $("t-month").textContent = money(r.data.monthly_total);
    $("t-year").textContent = money(r.data.yearly_total);
    $("t-count").textContent = r.data.active_count;

    const rows = r.data.items.map(row);
    if (!rows.length) {
      const tr = el("tr"),
        td = el(
          "td",
          "empty",
          "No subscriptions yet. Add Netflix, Spotify, your gym… anything that repeats.",
        );
      td.colSpan = 7;
      tr.appendChild(td);
      rows.push(tr);
    }
    $("rows").replaceChildren(...rows);
  }

  async function loadCategories() {
    const r = await api("/api/categories");
    if (!r.ok) return;
    state.categories = r.data.categories.filter((c) => c.type === "expense");
    $("s-cat").replaceChildren(
      new Option("None", ""),
      ...state.categories.map((c) => new Option(c.name, c.id)),
    );
  }

  const dialog = $("dialog"),
    form = $("form");

  function openAdd() {
    state.editingId = null;
    form.reset();
    clearFieldErrors(form);
    $("s-date").value = new Date().toLocaleDateString("en-CA");
    $("dlg-title").textContent = "Add subscription";
    dialog.showModal();
  }

  function openEdit(s) {
    state.editingId = s.id;
    form.reset();
    clearFieldErrors(form);
    $("s-name").value = s.name;
    $("s-amount").value = s.amount;
    $("s-cycle").value = s.billing_cycle;
    $("s-date").value = s.next_payment_date;
    $("s-status").value = s.status;
    $("s-cat").value = s.category_id || "";
    $("s-notes").value = s.notes;
    $("dlg-title").textContent = "Edit subscription";
    dialog.showModal();
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    clearFieldErrors(form);
    const payload = {
      name: $("s-name").value,
      amount: $("s-amount").value,
      billing_cycle: $("s-cycle").value,
      next_payment_date: $("s-date").value,
      status: $("s-status").value,
      category_id: $("s-cat").value,
      notes: $("s-notes").value,
    };
    const r = state.editingId
      ? await api(`/api/subscriptions/${state.editingId}`, {
          method: "PUT",
          body: JSON.stringify(payload),
        })
      : await api("/api/subscriptions", {
          method: "POST",
          body: JSON.stringify(payload),
        });
    if (r.ok) {
      dialog.close();
      load();
      return;
    }
    showErrors(form, r);
  });

  async function paid(s) {
    const r = await api(`/api/subscriptions/${s.id}/paid`, { method: "POST" });
    if (r.ok) {
      toast(`Next ${s.name} payment: ${fmt(r.data.next_payment_date)}`);
      load();
    } else toast((r.data && r.data.error) || "Could not update.");
  }

  async function remove(s) {
    if (!confirm(`Delete “${s.name}”?`)) return;
    const r = await api(`/api/subscriptions/${s.id}`, { method: "DELETE" });
    if (r.ok) load();
    else toast("Could not delete.");
  }

  $("add-btn").addEventListener("click", openAdd);
  $("cancel-btn").addEventListener("click", () => dialog.close());
  loadCategories().then(load);
})();
