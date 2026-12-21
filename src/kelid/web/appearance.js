// Dark-only theme baseline. Applied before first paint, including on help pages.
(() => {
  const root = document.documentElement;
  root.dataset.theme = 'dark';
  root.style.colorScheme = 'dark';
})();
