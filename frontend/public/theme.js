// Runs before the first paint so the page never flashes the wrong theme. Dark unless the user chose light.
(function () {
  var t = null;
  try { t = localStorage.getItem("ata-theme"); } catch (e) { /* storage blocked */ }
  document.documentElement.dataset.theme = t === "light" ? "light" : "dark";
})();
