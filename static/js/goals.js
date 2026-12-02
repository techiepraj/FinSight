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
  const state = { items: [], editingId: null, savingId: null };

  const fmtDate = (iso) =>
    new Date(iso + "T00:00:00").toLocaleDateString("en-IN", {
      day: "numeric",
      month: "short",
      year: "numeric",
    });

  function deadlineText(g) {
    if (!g.deadline) return "No deadline";
    if (g.status === "Achieved") return `Deadline ${fmtDate(g.deadline)}`;
    if (g.days_left < 0)
      return `Overdue by ${-g.days_left} day${g.days_left === -1 ? "" : "s"} (${fmtDate(g.deadline)})`;
    if (g.days_left === 0) return `Due today (${fmtDate(g.deadline)})`;
    return `Due ${fmtDate(g.deadline)} · ${g.days_left} day${g.days_left === 1 ? "" : "s"} left`;
  }

  function tile(g) {
    const level = g.status === "Overdue" ? "exceeded" : "ok";
    const card = el("div", "tile");

    const head = el("div", "tile-head");
    head.append(
      el("strong", "", g.name),
      el(
        "span",
        "badge status-" + g.status.replace(" ", "-").toLowerCase(),
        g.status,
      ),
    );
    card.appendChild(head);

    card.appendChild(
      el(
        "div",
        "tile-sub",
        `${money(g.current)} of ${money(g.target)} · ${Math.round(g.percent)}%`,
      ),
    );
    card.appendChild(progressBar(g.percent, level));
    card.appendChild(
      el(
        "div",
        "tile-sub",
        g.remaining > 0 ? `${money(g.remaining)} remaining` : "Target reached",
      ),
    );
    card.appendChild(el("div", "tile-sub", deadlineText(g)));

    const actions = el("div", "tile-actions");
    const add = el("button", "link-btn", "Add savings");
    add.type = "button";
    add.addEventListener("click", () => openSave(g));
    const edit = el("button", "link-btn", "Edit");
    edit.type = "button";
    edit.addEventListener("click", () => openEdit(g));
    const del = el("button", "link-btn danger", "Delete");
    del.type = "button";
    del.addEventListener("click", () => remove(g));
    actions.append(add, edit, del);
    card.appendChild(actions);
    return card;
  }

  async function load() {
    const r = await api("/api/goals");
    if (!r.ok) return toast("Could not load goals.");
    state.items = r.data.items;
    $("tiles").replaceChildren(...state.items.map(tile));
    $("empty").hidden = state.items.length > 0;
  }

  // ---- add / edit goal ----
  const dialog = $("dialog");
  const form = $("form");

  function openAdd() {
    state.editingId = null;
    form.reset();
    clearFieldErrors(form);
    $("dlg-title").textContent = "Add goal";
    dialog.showModal();
  }

  function openEdit(g) {
    state.editingId = g.id;
    form.reset();
    clearFieldErrors(form);
    $("g-name").value = g.name;
    $("g-target").value = g.target;
    $("g-current").value = g.current;
    $("g-deadline").value = g.deadline || "";
    $("dlg-title").textContent = "Edit goal";
    dialog.showModal();
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearFieldErrors(form);
    const payload = {
      name: $("g-name").value,
      target_amount: $("g-target").value,
      current_amount: $("g-current").value,
      deadline: $("g-deadline").value,
    };
    const r = state.editingId
      ? await api(`/api/goals/${state.editingId}`, {
          method: "PUT",
          body: JSON.stringify(payload),
        })
      : await api("/api/goals", {
          method: "POST",
          body: JSON.stringify(payload),
        });

    if (r.ok) {
      dialog.close();
      await load();
      return;
    }
    showErrors(form, r);
  });

  async function remove(g) {
    if (!confirm(`Delete the goal “${g.name}”?`)) return;
    const r = await api(`/api/goals/${g.id}`, { method: "DELETE" });
    if (r.ok) load();
    else toast("Could not delete the goal.");
  }

  // ---- add savings ----
  const saveDialog = $("save-dialog");
  const saveForm = $("save-form");

  function openSave(g) {
    state.savingId = g.id;
    saveForm.reset();
    clearFieldErrors(saveForm);
    $("save-title").textContent = `Add savings to “${g.name}”`;
    saveDialog.showModal();
  }

  saveForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearFieldErrors(saveForm);
    const r = await api(`/api/goals/${state.savingId}/contribute`, {
      method: "POST",
      body: JSON.stringify({ amount: $("s-amount").value }),
    });
    if (r.ok) {
      saveDialog.close();
      if (r.data.status === "Achieved") toast("Goal achieved. Well done!");
      await load();
      return;
    }
    showErrors(saveForm, r);
  });

  $("add-btn").addEventListener("click", openAdd);
  $("cancel-btn").addEventListener("click", () => dialog.close());
  $("save-cancel").addEventListener("click", () => saveDialog.close());

  load();
})();
