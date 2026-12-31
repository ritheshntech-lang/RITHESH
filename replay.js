(() => {
  'use strict';

  const panel = document.querySelector('[data-replay]');
  if (!panel) return;
  const steps = [...panel.querySelectorAll('.trace-steps li')];
  const controls = panel.querySelector('.replay-controls');
  const status = panel.querySelector('[data-status]');
  const play = panel.querySelector('[data-play]');
  const reset = panel.querySelector('[data-reset]');
  const motion = window.matchMedia('(prefers-reduced-motion: reduce)');
  const labels = [
    'Repeat received. Two submissions, one stored event.',
    'CRM unavailable. Delivery attempt one failed.',
    'Worker reopened the database. The early poll waits for the retry.',
    'Recovered. Delivery attempt two succeeded. One CRM record.'
  ];
  let timer;
  let running = false;

  function finish(message) {
    window.clearTimeout(timer);
    running = false;
    panel.removeAttribute('data-current');
    steps.forEach(step => step.removeAttribute('aria-current'));
    status.textContent = message;
  }

  function show(index) {
    steps.forEach((step, i) => {
      if (i === index) step.setAttribute('aria-current', 'step');
      else step.removeAttribute('aria-current');
    });
    panel.dataset.current = String(index + 1);
    status.textContent = labels[index];
    if (index < labels.length - 1) timer = window.setTimeout(() => show(index + 1), 750);
    else running = false;
  }

  controls.hidden = false;
  play.addEventListener('click', () => {
    window.clearTimeout(timer);
    if (motion.matches || document.documentElement.dataset.reducedMotion === "true") return finish('Final result: two submissions, two delivery attempts, one CRM record.');
    running = true;
    show(0);
  });
  reset.addEventListener('click', () => finish('Replay reset. Final result shown.'));
  new MutationObserver(() => {
    if (document.documentElement.dataset.reducedMotion === 'true' && running) finish('Final result: two submissions, two delivery attempts, one CRM record.');
  }).observe(document.documentElement,{attributes:true,attributeFilter:['data-reduced-motion']});
  motion.addEventListener('change', ({ matches }) => {
    if (matches && running) finish('Final result: two submissions, two delivery attempts, one CRM record.');
  });
})();
