(() => {
  const { $, api, clearFieldErrors, showErrors, toast } = FS;

  $("profile-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    clearFieldErrors($("profile-form"));
    const r = await api("/api/settings/profile", {
      method: "POST",
      body: JSON.stringify({ name: $("p-name").value }),
    });
    if (r.ok) {
      toast("Profile saved.");
      document
        .querySelectorAll(".menu strong")
        .forEach((n) => (n.textContent = r.data.name));
    } else showErrors($("profile-form"), r);
  });

  $("password-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const form = $("password-form");
    clearFieldErrors(form);
    const r = await api("/api/settings/password", {
      method: "POST",
      body: JSON.stringify({
        current_password: $("pw-current").value,
        new_password: $("pw-new").value,
        confirm_password: $("pw-confirm").value,
      }),
    });
    if (r.ok) {
      form.reset();
      toast("Password changed.");
    } else showErrors(form, r);
  });

  const dialog = $("delete-dialog");
  const btn = $("delete-btn");
  if (btn) {
    btn.addEventListener("click", () => {
      $("delete-form").reset();
      clearFieldErrors($("delete-form"));
      dialog.showModal();
    });
    $("del-cancel").addEventListener("click", () => dialog.close());
    $("delete-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      clearFieldErrors($("delete-form"));
      const r = await api("/api/settings/delete", {
        method: "POST",
        body: JSON.stringify({ password: $("del-pw").value }),
      });
      if (r.ok) window.location.href = "/login";
      else showErrors($("delete-form"), r);
    });
  }
})();
