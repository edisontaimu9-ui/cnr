// Runs before the first paint, so the page never flashes in the other theme.
(function () {
  var theme;
  try { theme = localStorage.getItem("chakudya:theme"); } catch (_) { /* storage is off */ }
  if (theme !== "light" && theme !== "dark") {
    theme = matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
  }
  document.documentElement.dataset.theme = theme;
})();
