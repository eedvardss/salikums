// Small comforts; the form also works without them.
const form = document.querySelector("form");
const field = form.elements.password;
const reveal = form.querySelector("[data-reveal]");
const submit = form.querySelector("[type=submit]");

reveal.hidden = false;
reveal.addEventListener("click", () => {
  const shown = field.type === "password";
  field.type = shown ? "text" : "password";
  reveal.setAttribute("aria-pressed", String(shown));
  field.focus();
});

// The part of an address after "#" never reaches the server, so add it here.
if (location.hash && !form.elements.next.value.includes("#"))
  form.elements.next.value += location.hash;

function setBusy(busy) {
  submit.disabled = busy;
  submit.textContent = busy ? "Pārbauda…" : "Ieiet";
}
form.addEventListener("submit", () => {
  // Password managers look for a password field, not for shown text.
  field.type = "password";
  reveal.setAttribute("aria-pressed", "false");
  setBusy(true);
});
// Back from the next page: the browser may show this one as it was left.
addEventListener("pageshow", () => setBusy(false));

// On a phone the keyboard would cover the page before it has been seen.
const failed = field.getAttribute("aria-invalid") === "true";
if (failed || matchMedia("(pointer: fine)").matches)
  field.focus({ preventScroll: !failed });
