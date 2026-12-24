/* "Copy link" button on article pages. */
(function () {
  "use strict";

  var button = document.querySelector("[data-copy-link]");
  var status = document.querySelector("[data-copy-status]");
  if (!button || !status) return;

  function copyWithSelection(text) {
    // For browsers that do not offer the modern clipboard.
    var field = document.createElement("textarea");
    field.value = text;
    field.setAttribute("readonly", "");
    field.className = "visually-hidden";
    document.body.appendChild(field);
    field.select();
    var worked = false;
    try { worked = document.execCommand("copy"); } catch (error) { worked = false; }
    field.remove();
    button.focus();
    return worked ? Promise.resolve() : Promise.reject(new Error("copy failed"));
  }

  function copy(text) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(text).catch(function () { return copyWithSelection(text); });
    }
    return copyWithSelection(text);
  }

  button.addEventListener("click", function () {
    var address = location.href.split("#")[0];
    status.textContent = "";
    copy(address).then(
      function () { status.textContent = status.dataset.done; },
      function () { status.textContent = status.dataset.failed.replace("[address]", function () { return address; }); }
    );
  });

  button.hidden = false;
})();
