(() => {
  'use strict';
  const root = document.documentElement;
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)');
  const motionToggle = document.querySelector('#motion-toggle');
  let explicit = false;
  try { explicit = localStorage.getItem('rithesh-reduced-motion') === 'true'; } catch {}
  const reduced = () => explicit || reduce.matches;
  function syncMotion() {
    root.dataset.reducedMotion = String(reduced());
    if (motionToggle) {
      motionToggle.setAttribute('aria-pressed', String(reduced()));
      motionToggle.textContent = reduced() ? 'Motion reduced' : 'Reduce motion';
      motionToggle.title = reduce.matches ? 'Your system preference requests reduced motion.' : 'Toggle reduced motion for this website';
      motionToggle.hidden = false;
    }
    update();
  }
  motionToggle?.addEventListener('click', () => {
    explicit = !explicit;
    try { localStorage.setItem('rithesh-reduced-motion', String(explicit)); } catch {}
    syncMotion();
  });
  reduce.addEventListener?.('change', syncMotion);
  const hero = document.querySelector('.hero-stage');
  const exp = document.querySelector('#experience');
  const portal = document.querySelector('.project-portal');
  const nav = Array.from(document.querySelectorAll('.topbar nav a[href^="#"]'));
  const sections = nav.map(a => document.getElementById(a.hash.slice(1))).filter(Boolean);
  const clamp = (x,min,max) => Math.min(max,Math.max(min,x));
  let pending = false;
  function update() {
    pending = false;
    const enabled = !reduced() && window.innerWidth > 896;
    if (hero) {
      const rect = hero.getBoundingClientRect();
      const progress = enabled && rect.bottom > 0 ? clamp(-rect.top,0,rect.height) : 0;
      hero.style.setProperty('--hero-offset', -progress * .14 + 'px');
      hero.style.setProperty('--portrait-offset', progress * .045 + 'px');
    }
    if (exp) {
      const rect = exp.getBoundingClientRect();
      const progress = enabled ? clamp((innerHeight*.72-rect.top)/(rect.height+innerHeight*.25),0,1) : 0;
      exp.style.setProperty('--clock-angle', String(-65 + progress * 130) + 'deg');
      const cards=Array.from(exp.querySelectorAll('.experience-timeline article'));
      const activeCard=progress>=.5?0:cards.length-1;
      cards.forEach((card,i)=>card.classList.toggle('is-active', enabled&&i===activeCard));
    }
    if (portal) {
      const rect = portal.getBoundingClientRect();
      const progress = enabled ? 1 + clamp((innerHeight-rect.top)/(innerHeight+rect.height),0,1)*.13 : 1;
      portal.style.setProperty('--portal-scale',String(progress));
    }
    let active = null;
    for (const section of sections) if (section.getBoundingClientRect().top <= innerHeight*.31) active = section.id;
    for (const a of nav) {
      if (a.hash === '#' + active) a.setAttribute('aria-current','location');
      else a.removeAttribute('aria-current');
    }
  }
  function queue() { if (!pending) { pending = true; requestAnimationFrame(update); } }
  window.addEventListener('scroll',queue,{passive:true});
  window.addEventListener('resize',queue,{passive:true});
  syncMotion();

  for (const album of document.querySelectorAll('[data-album]')) {
    const pages=Array.from(album.querySelectorAll('[data-page]'));
    const controls=album.querySelector('.album-controls');
    const prev=album.querySelector('[data-prev]'), next=album.querySelector('[data-next]'), status=album.querySelector('[data-page-status]');
    if (!pages.length || !controls || !prev || !next || !status) continue;
    let index=0;
    function show() {
      pages.forEach((page,i)=>{page.hidden=i!==index;});
      prev.disabled=index===0; next.disabled=index===pages.length-1;
      status.textContent=String(index+1)+' / '+pages.length;
    }
    prev.addEventListener('click',()=>{index=Math.max(0,index-1);show();});
    next.addEventListener('click',()=>{index=Math.min(pages.length-1,index+1);show();});
    controls.hidden=false;show();
  }
  const topics=document.querySelector('[data-topics]');
  const email=document.querySelector('#email-draft');
  if (topics && email) {
    function draft(){
      const values=Array.from(topics.querySelectorAll('input[type="checkbox"]:checked')).map(i=>i.value);
      const subject=values.length?'Engineering enquiry: '+values.join(', '):'Engineering enquiry';
      const body='Hi Rithesh,\n\nI would like to discuss '+(values.length?values.join(', '):'an opportunity')+'.\n\nHere is some context:\n\n';
      email.href='mailto:ritheshn.tech@gmail.com?subject='+encodeURIComponent(subject)+'&body='+encodeURIComponent(body);
    }
    topics.addEventListener('change',draft);draft();
  }
})();
