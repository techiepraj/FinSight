(() => {
  const { $, api, el, toast } = FS;
  let timer;

  async function loadStats() {
    const r = await api("/api/admin/stats");
    if (!r.ok) return;
    $("s-total").textContent = r.data.total;
    $("s-active").textContent = r.data.active;
    $("s-new").textContent = r.data.new_week;
    $("s-tx").textContent = r.data.transactions;
  }

  // ---- users ----
  function userRow(u) {
    const tr = el("tr");
    tr.append(
      el("td", "", u.name + (u.is_me ? " (you)" : "")),
      el("td", "m", u.email),
      el("td", "", u.role),
      el("td", "m mono", u.joined),
    );
    tr.append(
      el(
        "td",
        u.is_active ? "on-text" : "off-text",
        u.is_active ? "Active" : "Deactivated",
      ),
    );

    const act = el("td");
    if (!u.is_me) {
      const b = el(
        "button",
        u.is_active ? "link-btn danger" : "link-btn",
        u.is_active ? "Deactivate" : "Activate",
      );
      b.type = "button";
      b.addEventListener("click", () => toggle(u));
      act.appendChild(b);
    }
    tr.appendChild(act);
    return tr;
  }

  async function loadUsers() {
    const r = await api(
      "/api/admin/users?search=" + encodeURIComponent($("user-q").value.trim()),
    );
    if (!r.ok) return toast("Could not load users.");
    const rows = r.data.items.map(userRow);
    if (!rows.length) {
      const tr = el("tr"),
        td = el("td", "empty", "No users match your search.");
      td.colSpan = 6;
      tr.appendChild(td);
      rows.push(tr);
    }
    $("users-body").replaceChildren(...rows);
  }

  async function toggle(u) {
    if (
      u.is_active &&
      !confirm(
        `Deactivate ${u.name}? They will be logged out and cannot log in again until you reactivate them.`,
      )
    )
      return;
    const r = await api(`/api/admin/users/${u.id}/status`, {
      method: "POST",
      body: JSON.stringify({ active: !u.is_active }),
    });
    if (!r.ok)
      return toast((r.data && r.data.error) || "Could not change the status.");
    toast(u.is_active ? "Account deactivated." : "Account reactivated.");
    loadUsers();
    loadStats();
  }

  // ---- default categories ----
  function catRow(c) {
    const row = el("div", "crow");
    row.appendChild(el("span", "", c.name));
    const box = el("span");
    const rename = el("button", "link-btn", "Rename");
    rename.type = "button";
    rename.addEventListener("click", async () => {
      const name = prompt("New name for this category:", c.name);
      if (name === null) return;
      const r = await api(`/api/admin/categories/${c.id}`, {
        method: "PUT",
        body: JSON.stringify({ name }),
      });
      if (r.ok) loadCats();
      else toast((r.data && r.data.error) || "Could not rename.");
    });
    const del = el("button", "link-btn danger", "Delete");
    del.type = "button";
    del.disabled = c.in_use;
    del.title = c.in_use ? "In use by existing records" : "";
    del.addEventListener("click", async () => {
      if (!confirm(`Delete the category “${c.name}”?`)) return;
      const r = await api(`/api/admin/categories/${c.id}`, {
        method: "DELETE",
      });
      if (r.ok) loadCats();
      else toast((r.data && r.data.error) || "Could not delete.");
    });
    box.append(rename, del);
    row.appendChild(box);
    return row;
  }

  async function loadCats() {
    const r = await api("/api/admin/categories");
    if (!r.ok) return;
    $("cat-expense").replaceChildren(
      ...r.data.items.filter((c) => c.type === "expense").map(catRow),
    );
    $("cat-income").replaceChildren(
      ...r.data.items.filter((c) => c.type === "income").map(catRow),
    );
  }

  $("cat-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    $("cat-error").textContent = "";
    const r = await api("/api/admin/categories", {
      method: "POST",
      body: JSON.stringify({
        name: $("cat-name").value,
        type: $("cat-type").value,
      }),
    });
    if (r.ok) {
      $("cat-name").value = "";
      loadCats();
    } else
      $("cat-error").textContent =
        (r.data && r.data.error) || "Could not add the category.";
  });

  $("user-q").addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(loadUsers, 300);
  });

  loadStats();
  loadUsers();
  loadCats();
})();
