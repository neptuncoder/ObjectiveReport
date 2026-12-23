/* Dark mode switch.
   Without a choice, the site follows the device setting. A choice is stored
   only in the reader's own browser and is never sent anywhere. */
(function () {
  "use strict";

  var KEY = "objective-report-theme";
  var root = document.documentElement;
  var device = window.matchMedia("(prefers-color-scheme: dark)");

  function readChoice() {
    try {
      var value = localStorage.getItem(KEY);
      return value === "dark" || value === "light" ? value : null;
    } catch (error) {
      return null; // storage is turned off in this browser
    }
  }

  function saveChoice(value) {
    try {
      if (value) localStorage.setItem(KEY, value);
      else localStorage.removeItem(KEY);
    } catch (error) { /* the choice simply lasts for this page only */ }
  }

  function deviceTheme() {
    return device.matches ? "dark" : "light";
  }

  function apply(choice) {
    if (choice) root.dataset.theme = choice;
    else delete root.dataset.theme;
  }

  // This part runs before the page is drawn, so nothing flashes or jumps.
  root.classList.add("js"); // the style sheet keeps room for controls that appear a moment later
  apply(readChoice());

  document.addEventListener("DOMContentLoaded", function () {
    var button = document.querySelector("[data-theme-switch]");
    if (!button) return;

    function show() {
      var theme = root.dataset.theme || deviceTheme();
      button.setAttribute("aria-checked", String(theme === "dark"));
    }

    button.addEventListener("click", function () {
      var current = root.dataset.theme || deviceTheme();
      var next = current === "dark" ? "light" : "dark";
      // Choosing what the device already uses means "follow the device" again.
      var choice = next === deviceTheme() ? null : next;
      saveChoice(choice);
      apply(choice);
      show();
    });

    // The choice may change in another tab, or on a page that the reader leaves with the Back button.
    function refresh() {
      apply(readChoice());
      show();
    }

    window.addEventListener("storage", refresh);
    window.addEventListener("pageshow", refresh);
    device.addEventListener("change", show);
    button.hidden = false;
    show();
  });
})();
