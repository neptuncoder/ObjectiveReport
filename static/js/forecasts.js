/* Status filter on the forecast record.
   Every forecast is already on the page, so this works without any server.
   Without this script, the numbers are plain text and every forecast is shown. */
(function () {
  "use strict";

  // The model pages link to "How we count", which is closed at first. Some browsers do not open it.
  var linked = location.hash.length > 1 && document.getElementById(location.hash.slice(1));
  var closed = linked && linked.closest("details:not([open])");
  if (closed) {
    closed.open = true;
    linked.scrollIntoView();
  }

  var filter = document.querySelector("[data-status-filter]");
  if (!filter) return;

  var count = document.querySelector("[data-count]");
  var nothing = document.querySelector("[data-nothing]");
  var rows = Array.from(document.querySelectorAll("[data-forecast]"));

  // Turn each number into a button with the same words.
  var buttons = Array.from(filter.querySelectorAll("[data-status]")).map(function (item) {
    var old = item.firstElementChild;
    var button = document.createElement("button");
    button.type = "button";
    button.className = old.className;
    button.value = item.dataset.status;
    while (old.firstChild) button.appendChild(old.firstChild);
    item.replaceChild(button, old);
    return button;
  });

  function show(status) {
    var shown = 0;
    rows.forEach(function (row) {
      var match = !status || row.dataset.forecast === status;
      row.hidden = !match;
      if (match) shown += 1;
    });
    buttons.forEach(function (button) {
      button.setAttribute("aria-pressed", String(button.value === status));
    });
    count.textContent = "Showing " + shown + " of " + rows.length + (rows.length === 1 ? " forecast" : " forecasts");
    nothing.hidden = shown !== 0;
  }

  buttons.forEach(function (button) {
    button.addEventListener("click", function () {
      show(button.value);
      history.replaceState(null, "", location.pathname + (button.value ? "?status=" + button.value : ""));
    });
  });

  filter.setAttribute("role", "group");
  filter.setAttribute("aria-label", "Filter by result");

  // Open a shared address such as ?status=incorrect with that filter already set.
  var start = new URLSearchParams(location.search).get("status") || "";
  show(buttons.some(function (button) { return button.value === start; }) ? start : "");
})();
