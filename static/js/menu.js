/* Menu button for phones and small tablets.
   Without this script, the menu links are simply always shown. */
(function () {
  "use strict";

  var root = document.documentElement;
  root.classList.add("has-menu-button"); // runs before the page is drawn, so nothing jumps

  document.addEventListener("DOMContentLoaded", function () {
    var button = document.querySelector("[data-menu-button]");
    var menu = document.getElementById("menu");
    if (!button || !menu) {
      root.classList.remove("has-menu-button");
      return;
    }

    function isOpen() {
      return button.getAttribute("aria-expanded") === "true";
    }

    function set(open) {
      button.setAttribute("aria-expanded", String(open));
      menu.classList.toggle("open", open);
    }

    button.addEventListener("click", function () { set(!isOpen()); });
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && isOpen()) {
        set(false);
        button.focus();
      }
    });

    button.hidden = false;
  });
})();
