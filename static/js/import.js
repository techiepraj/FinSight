(() => {
  const $ = (id) => document.getElementById(id);
  const csrf = document.querySelector('meta[name="csrf-token"]').content;
  const dialog = $("import-dialog"),
    form = $("import-form");
  let file = null;

  async function send(confirm) {
    const fd = new FormData();
    fd.append("file", file);
    if (confirm) fd.append("confirm", "1");
    const res = await fetch("/api/transactions/import", {
      method: "POST",
      body: fd,
      credentials: "same-origin",
      headers: { "X-CSRFToken": csrf },
    });
    let data = {};
    try {
      data = await res.json();
    } catch (e) {
      /* ignore */
    }
    return { ok: res.ok, data };
  }

  function show(r) {
    const box = $("import-result");
    box.hidden = false;
    box.replaceChildren();
    const d = r.data;
    const line = document.createElement("p");
    $("import-go").hidden = true;

    if (d.error) {
      line.textContent = d.error;
      box.appendChild(line);
      return;
    }
    if (d.error_count > 0) {
      line.textContent = `${d.error_count} problem${d.error_count === 1 ? "" : "s"} found. Nothing was imported. Fix the file and check it again.`;
      line.className = "off-text";
    } else if (d.imported) {
      line.textContent = `Imported ${d.imported} transactions.`;
      line.className = "on-text";
    } else {
      line.textContent = d.valid
        ? `${d.valid} transactions are ready to import.`
        : "No transactions found in the file.";
      $("import-go").hidden = !d.valid;
    }
    box.appendChild(line);
    if (d.errors && d.errors.length) {
      const ul = document.createElement("ul");
      d.errors.forEach((e) => {
        const li = document.createElement("li");
        li.textContent = (e.row ? `Row ${e.row}: ` : "") + e.message;
        ul.appendChild(li);
      });
      box.appendChild(ul);
    }
  }

  $("import-btn").addEventListener("click", () => {
    form.reset();
    $("import-result").hidden = true;
    $("import-go").hidden = true;
    dialog.showModal();
  });
  $("import-cancel").addEventListener("click", () => dialog.close());
  $("import-file").addEventListener("change", () => {
    $("import-go").hidden = true;
    $("import-result").hidden = true;
  });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    file = $("import-file").files[0];
    if (!file) {
      show({ data: { error: "Choose a CSV file first." } });
      return;
    }
    show(await send(false));
  });

  $("import-go").addEventListener("click", async () => {
    const r = await send(true);
    show(r);
    if (r.data.imported) setTimeout(() => window.location.reload(), 900);
  });
})();
