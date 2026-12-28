/* booking.js -- client-side validation and price preview only.
 * The server (Flask) always re-validates and recalculates the
 * price; this file exists purely for a responsive user experience.
 */
document.addEventListener("DOMContentLoaded", () => {
  const form = document.getElementById("bookingForm");
  if (!form) return;

  const ticketSelect = document.getElementById("ticket_id");
  const quantityInput = document.getElementById("quantity");
  const totalDisplay = document.getElementById("totalDisplay");

  // Preview only -- the server always reloads the real price from the
  // database and recalculates the total (spec 3.3 / 6.5).
  function updateTotal() {
    const selected = ticketSelect.options[ticketSelect.selectedIndex];
    const price = selected ? parseFloat(selected.dataset.unitPrice) || 0 : 0;
    const qty = parseInt(quantityInput.value, 10) || 0;
    const total = price * qty;
    totalDisplay.textContent = total.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }

  ticketSelect.addEventListener("change", updateTotal);
  quantityInput.addEventListener("input", updateTotal);
  updateTotal();

  function showError(id, message) {
    const el = document.getElementById(id);
    if (el) el.textContent = message;
  }

  function clearErrors() {
    document.querySelectorAll(".field-error").forEach((el) => (el.textContent = ""));
    document.querySelectorAll(".input-error").forEach((el) => el.classList.remove("input-error"));
  }

  // Centered notification shown whenever the form has missing/invalid
  // fields, so the message is visible no matter how far the user has
  // scrolled (e.g. right next to the "Confirm Booking" button).
  const formToastOverlay = document.getElementById("formToastOverlay");
  const formToastClose = document.getElementById("formToastClose");

  function showFormToast() {
    if (!formToastOverlay) return;
    formToastOverlay.classList.add("show");
  }
  function hideFormToast() {
    if (!formToastOverlay) return;
    formToastOverlay.classList.remove("show");
  }
  if (formToastClose) formToastClose.addEventListener("click", hideFormToast);
  if (formToastOverlay) {
    formToastOverlay.addEventListener("click", (e) => {
      if (e.target === formToastOverlay) hideFormToast();
    });
  }
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") hideFormToast();
  });

  form.addEventListener("submit", (e) => {
    clearErrors();
    let valid = true;
    let firstInvalidField = null;
    const lang = document.getElementById("html-root").getAttribute("lang");
    const t = TRANSLATIONS[lang] || TRANSLATIONS.ar;

    const fullNameField = document.getElementById("full_name");
    const phoneField = document.getElementById("phone");
    const emailField = document.getElementById("email");
    const dateField = document.getElementById("visit_date");
    const quantityField = quantityInput;

    const fullName = fullNameField.value.trim();
    const phone = phoneField.value.trim();
    const email = emailField.value.trim();
    const date = dateField.value;
    const ticket = ticketSelect.value;
    const quantity = parseInt(quantityField.value, 10);

    function markInvalid(field, errorId, message) {
      showError(errorId, message);
      field.classList.add("input-error");
      valid = false;
      if (!firstInvalidField) firstInvalidField = field;
    }

    if (!fullName) markInvalid(fullNameField, "err_full_name", t.err_name);
    if (!phone) markInvalid(phoneField, "err_phone", t.err_phone);
    if (!email.includes("@") || !email.includes(".")) markInvalid(emailField, "err_email", t.err_email);
    if (!date) markInvalid(dateField, "err_visit_date", t.err_date);
    else {
      const todayStr = new Date().toISOString().slice(0, 10);
      if (date < todayStr) markInvalid(dateField, "err_visit_date", t.err_date);
    }
    if (!ticket) markInvalid(ticketSelect, "err_ticket_type", t.err_ticket);
    if (!quantity || quantity <= 0) markInvalid(quantityField, "err_quantity", t.err_quantity);

    if (!valid) {
      e.preventDefault();
      showFormToast();
      if (firstInvalidField) {
        firstInvalidField.scrollIntoView({ behavior: "smooth", block: "center" });
        setTimeout(() => firstInvalidField.focus(), 350);
      }
      return;
    }

    // P0.8: prevent double submission -- disable the button and switch
    // its label to a translated "processing" state right before the
    // browser's normal POST navigation. Server-side behavior is
    // unaffected; this is purely a responsive-UX safeguard.
    const submitBtn = document.getElementById("bookingSubmitBtn");
    if (submitBtn && !submitBtn.disabled) {
      submitBtn.dataset.originalText = submitBtn.textContent;
      submitBtn.textContent = t.btn_processing;
      submitBtn.disabled = true;
      submitBtn.setAttribute("aria-busy", "true");
    }
  });
});
