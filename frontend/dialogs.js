/* Styled accessible confirmation and input dialogs replacing browser confirm() and prompt(). */
(() => {
  let active = null;

  function closeDialog(resolve, value) {
    if (!active) return;
    const { overlay, prevFocus, onKey } = active;
    document.removeEventListener("keydown", onKey);
    overlay.remove();
    active = null;
    if (prevFocus && typeof prevFocus.focus === "function") prevFocus.focus();
    resolve(value);
  }

  function createModal({ title, message, confirmLabel, cancelLabel, danger, input }) {
    return new Promise((resolve) => {
      if (active) active.overlay.remove();
      const prevFocus = document.activeElement;
      const overlay = document.createElement("div");
      overlay.className = "imp-dialog-backdrop";
      overlay.setAttribute("role", "dialog");
      overlay.setAttribute("aria-modal", "true");
      overlay.setAttribute("aria-labelledby", "impDialogTitle");

      const box = document.createElement("div");
      box.className = "imp-dialog";
      box.innerHTML = `
        <h3 id="impDialogTitle" class="imp-dialog-title"></h3>
        <p class="imp-dialog-body"></p>
        ${input ? `<input class="imp-dialog-input" type="${input.type || "text"}" />` : ""}
        <div class="imp-dialog-actions">
          <button type="button" class="btn ghost small imp-dialog-cancel"></button>
          <button type="button" class="btn small imp-dialog-confirm${danger ? " imp-danger" : ""}"></button>
        </div>
      `;
      box.querySelector(".imp-dialog-title").textContent = title || "Confirm action";
      box.querySelector(".imp-dialog-body").textContent = message || "";
      const cancelBtn = box.querySelector(".imp-dialog-cancel");
      const confirmBtn = box.querySelector(".imp-dialog-confirm");
      cancelBtn.textContent = cancelLabel || "Cancel";
      confirmBtn.textContent = confirmLabel || "Confirm";

      const field = box.querySelector(".imp-dialog-input");
      if (field) {
        field.value = input.defaultValue || "";
        field.placeholder = input.placeholder || "";
      }

      overlay.appendChild(box);
      document.body.appendChild(overlay);

      const finish = (ok) => {
        if (input) closeDialog(resolve, ok ? field.value : null);
        else closeDialog(resolve, Boolean(ok));
      };

      const onKey = (e) => {
        if (e.key === "Escape") {
          e.preventDefault();
          finish(false);
        } else if (e.key === "Enter" && (!input || e.target === field)) {
          e.preventDefault();
          finish(true);
        }
      };

      cancelBtn.addEventListener("click", () => finish(false));
      confirmBtn.addEventListener("click", () => finish(true));
      overlay.addEventListener("click", (e) => {
        if (e.target === overlay) finish(false);
      });
      document.addEventListener("keydown", onKey);

      active = { overlay, prevFocus, onKey };
      (field || confirmBtn).focus();
    });
  }

  window.impulsoConfirm = (message, opts = {}) =>
    createModal({
      title: opts.title || "Confirm action",
      message,
      confirmLabel: opts.confirmLabel || "Confirm",
      cancelLabel: opts.cancelLabel || "Cancel",
      danger: Boolean(opts.danger),
    });

  window.impulsoPrompt = (message, defaultValue = "", opts = {}) =>
    createModal({
      title: opts.title || "Enter details",
      message,
      confirmLabel: opts.confirmLabel || "Continue",
      cancelLabel: opts.cancelLabel || "Cancel",
      input: {
        type: opts.type || "text",
        defaultValue,
        placeholder: opts.placeholder || "",
      },
    });
})();
