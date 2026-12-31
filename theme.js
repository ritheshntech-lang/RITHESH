(() => {
  'use strict';

  const key = 'rithesh-portfolio-theme';
  const themes = new Set(['original', 'mocha', 'aubergine', 'neon', 'light', 'system']);
  const root = document.documentElement;

  function apply(value) {
    const theme = themes.has(value) ? value : 'original';
    if (theme === 'original') delete root.dataset.theme;
    else root.dataset.theme = theme;
    return theme;
  }

  try { apply(localStorage.getItem(key)); } catch { apply('original'); }

  document.addEventListener('DOMContentLoaded', () => {
    const picker = document.querySelector('.theme-picker');
    const select = picker?.querySelector('select');
    if (!select) return;
    select.value = root.dataset.theme || 'original';
    picker.hidden = false;
    select.addEventListener('change', () => {
      const theme = apply(select.value);
      try { localStorage.setItem(key, theme); } catch { /* Still works for this page. */ }
    });
    window.addEventListener('storage', (event) => {
      if (event.key === key || event.key === null) select.value = apply(event.newValue);
    });
  });
})();
