/* Search and filters on the archive page.
   Every issue is already on the page, so this works without any server. */
(function () {
  "use strict";

  var form = document.querySelector("[data-filters]");
  if (!form) return;

  var count = document.querySelector("[data-count]");
  var nothing = document.querySelector("[data-nothing]");
  var months = Array.from(document.querySelectorAll("[data-month-group]"));
  var fields = ["q", "topic", "model", "month"];

  // Compare without capitals, accents, or curly quotation marks,
  // so that "erdogan" also finds "Erdo\u011fan".
  function simplify(text) {
    return text.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase()
      .replace(/\u0131/g, "i").replace(/[\u2018\u2019]/g, "'").replace(/[\u201c\u201d]/g, '"')
      .replace(/\s+/g, " ").trim();
  }

  var entries = Array.from(document.querySelectorAll("[data-entry]")).map(function (element) {
    return {
      element: element,
      text: simplify(element.textContent),
      topics: element.dataset.topics.split(" "),
      model: element.dataset.model,
      month: element.dataset.month
    };
  });

  function value(name) { return form.elements[name].value; }

  function update() {
    var words = simplify(value("q")).split(" ").filter(Boolean);
    var shown = 0;

    entries.forEach(function (entry) {
      var match =
        words.every(function (word) { return entry.text.includes(word); }) &&
        (!value("topic") || entry.topics.includes(value("topic"))) &&
        (!value("model") || entry.model === value("model")) &&
        (!value("month") || entry.month === value("month"));
      entry.element.hidden = !match;
      if (match) shown += 1;
    });

    months.forEach(function (group) {
      group.hidden = !group.querySelector("[data-entry]:not([hidden])");
    });

    count.textContent = "Showing " + shown + " of " + entries.length + (entries.length === 1 ? " issue" : " issues");
    nothing.hidden = shown !== 0;
  }

  function saveToAddress() {
    var search = new URLSearchParams();
    fields.forEach(function (name) { if (value(name).trim()) search.set(name, value(name).trim()); });
    var query = search.toString();
    history.replaceState(null, "", location.pathname + (query ? "?" + query : ""));
  }

  // Open a shared address such as ?topic=nato with that filter already set.
  var start = new URLSearchParams(location.search);
  fields.forEach(function (name) {
    if (start.has(name)) form.elements[name].value = start.get(name);
    if (form.elements[name].selectedIndex === -1) form.elements[name].value = "";
  });

  form.addEventListener("input", function () { update(); saveToAddress(); });
  form.addEventListener("submit", function (event) { event.preventDefault(); });
  form.addEventListener("reset", function () {
    setTimeout(function () { update(); saveToAddress(); form.elements.q.focus(); }, 0);
  });

  form.hidden = false;
  update();
})();
