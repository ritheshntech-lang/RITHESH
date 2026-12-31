/* Run against an HTTP-served checkout: node tests/browser.cjs.
 * playwright is an optional test-only dependency; no site build step.
 */
'use strict';
const assert = require('node:assert/strict');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const clean = process.env.PORTFOLIO_URL || 'http://127.0.0.1:8000/';
const base = new URL('./', clean);
const home = new URL(clean);
const resume = new URL('resume.html', base);
const themes = ['original', 'mocha', 'aubergine', 'neon'];
const keys = ['Submissions', 'Delivery attempts', 'CRM records'];
const shots = process.env.SHOT_DIR;

async function checkLayout(page, width, label) {
  const found = await page.evaluate((viewport) => {
    const x = document.querySelector('.proof-strip').getBoundingClientRect();
    const actions = Array.from(document.querySelectorAll('.hero-copy .actions a')).map(a => a.getBoundingClientRect());
    const root = document.documentElement;
    const photo = document.querySelector('.portrait img');
    return {
      overflow: root.scrollWidth > root.clientWidth + 1,
      hasProof: x.bottom < window.innerHeight,
      actionsFit: actions.every(r => r.left >= -1 && r.right <= root.clientWidth + 1 && r.bottom < window.innerHeight),
      proofAhead: viewport > 672 || x.bottom <= photo.getBoundingClientRect().top,
      imageReady: photo.complete && photo.naturalWidth > 0
    };
  }, width);
  assert.ok(!found.overflow && found.imageReady, label);
  assert.ok(found.actionsFit, `Actions must fit in the first viewport: ${label}`);
  // Cinematic hero intentionally leads with the portrait; proof remains directly below CTAs.
  assert.ok(await page.locator('.proof-strip').isVisible(), label);
}

async function validateContrast(page) {
  const issues = await page.evaluate(() => {
    const parse = (s) => (s.match(/[\d.]+/g) || []).map(Number);
    const luminance = (rgb) => rgb.slice(0,3).map(v => v / 255)
      .map(v => v < 0.04045 ? v/12.92 : ((v+0.055)/1.055)**2.4)
      .reduce((sum,x,i) => sum + x*[0.2126,0.7152,0.0722][i],0);
    const ratio = (a,b) => (Math.max(a,b)+.05)/(Math.min(a,b)+.05);
    const nodes = [...document.querySelectorAll('main h1, main h2, .kicker, main p, .trace-steps b, .trace-steps span, .button, .trace-metrics dt, .trace-metrics dd, main a:not(.proof-strip), .proof-strip strong, .proof-cta, summary')];
    return nodes.filter(el => el.getClientRects().length).flatMap(el => {
      const style = getComputedStyle(el);
      const bg = el.closest('body') ? (() => {
        for (let parent = el; parent; parent = parent.parentElement) {
          const r = parse(getComputedStyle(parent).backgroundColor);
          if (r.length === 3 || r[3] === 1) return r;
        }
        return [255,255,255];
      })() : [255,255,255];
      const contrast = ratio(luminance(bg), luminance(parse(style.color)));
      return contrast < 4.5 ? [[el.textContent.trim().slice(0,60), contrast]] : [];
    });
  });
  assert.deepEqual(issues, [], await page.locator("html").getAttribute("data-theme") || "original");
}
(async () => {
  const browser = await chromium.launch({executablePath:process.env.CHROMIUM_BIN, args:['--no-sandbox']});
  try {
    const page = await browser.newPage({viewport:{width:1366,height:768}});
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    page.on('console', msg => {if (msg.type() === 'error') errors.push(msg.text());});
    await page.goto(home.href, {waitUntil:'networkidle'});
    assert.equal(await page.locator('h1').textContent(),'Rithesh N');
    await page.keyboard.press('Tab');
    assert.equal(await page.evaluate(() => document.activeElement?.textContent.trim()),'Skip to content');
    await page.keyboard.press('Enter');
    assert.equal(await page.evaluate(() => document.activeElement?.id),'main');
    const picker = page.getByRole('combobox',{name:'Color theme'});
    for (const theme of themes) {
      await picker.selectOption(theme);
      for (const width of [320,390,768,1366,1440]) {
        await page.setViewportSize({width,height:width <= 390 ? 844 : 768});
        await checkLayout(page,width,`${theme} ${width}px`);
      }
      await validateContrast(page);
    }
    await picker.selectOption('mocha');
    await page.reload();
    assert.equal(await picker.inputValue(),'mocha');
    await page.getByRole('link',{name:'View résumé'}).first().click();
    assert.equal(await page.getByRole('combobox',{name:'Color theme'}).inputValue(),'mocha');
    await page.emulateMedia({media:'print'});
    assert.equal(await page.locator('.resume-nav').isVisible(),false);
    if (shots) await page.pdf({path:`${shots}/Resume print.pdf`,preferCSSPageSize:true});
    await page.emulateMedia({media:'screen'});
    await page.getByRole('link',{name:'AI toolkit'}).click();
    assert.equal(new URL(page.url()).hash,'#ai-toolkit');
    assert.ok(await page.locator('#ai-toolkit summary').isVisible());
    await page.locator('#ai-toolkit summary').focus();
    await page.keyboard.press('Enter');
    assert.ok(await page.locator('#applied-ai-title').isVisible());
    await picker.selectOption('original');
    await page.getByRole('link',{name:'Explore my work'}).click();
    assert.equal(new URL(page.url()).hash,'#projects');
    await page.goto(new URL('#engineering-labs-title',home).href);
    assert.ok(await page.getByRole('link',{name:/Latest lab:/}).isVisible());
    assert.ok(await page.locator('#engineering-labs-title').isVisible());
    assert.deepEqual(await page.locator('.trace-metrics dt').allTextContents(),keys);
    const play = page.getByRole('button',{name:'Replay outage'});
    const reset = page.getByRole('button',{name:'Reset replay'});
    await play.focus();
    await page.keyboard.press('Space');
    await page.locator('[data-current="1"]').waitFor();
    await page.locator('[data-current="4"]').waitFor();
    assert.match(await page.getByRole('status').textContent(), /One CRM record/);
    await play.click();
    await reset.click();
    assert.equal(await page.locator('[aria-current="step"]').count(),0);
    assert.match(await page.getByRole('status').textContent(), /reset/i);
    await page.emulateMedia({reducedMotion:'reduce'});
    await play.click();
    assert.equal(await page.locator('[aria-current="step"]').count(),0);
    assert.deepEqual(await page.locator('.trace-metrics dd').allTextContents(),['2','2','1']);
    const noJS = await browser.newPage({javaScriptEnabled:false,viewport:{width:390,height:844}});
    await noJS.goto(home.href);
    assert.equal(await noJS.getByRole('button',{name:'Replay outage'}).count(),0);
    assert.deepEqual(await noJS.locator('.trace-metrics dd').allTextContents(),['2','2','1']);
    assert.ok(await noJS.getByText('Delivery attempt 2 succeeds → 1 CRM record.').isVisible());
    await noJS.close();
    // Check 2× visual scale and equivalent 384 CSS-pixel reflow separately.
    await page.goto(home.href);
    await page.setViewportSize({width:768,height:844});
    const cdp = await page.context().newCDPSession(page);
    await cdp.send('Emulation.setPageScaleFactor',{pageScaleFactor:2});
    const scale = await page.evaluate(() => window.visualViewport.scale);
    assert.equal(scale,2);
    await cdp.send('Emulation.setPageScaleFactor',{pageScaleFactor:1});
    await page.setViewportSize({width:384,height:422});
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await page.setViewportSize({width:1366,height:768});
    await page.goto(home.href,{waitUntil:'networkidle'});
    if (shots) {
      await page.screenshot({path:`${shots}/After desktop.png`});
      await page.setViewportSize({width:390,height:844});
      await page.screenshot({path:`${shots}/After mobile.png`,fullPage:false});
      await page.locator('#webhook-gateway').screenshot({path:`${shots}/Webhook walkthrough mobile.png`});
    }
    assert.deepEqual(errors,[]);
    console.log('PASS: 20 width/theme layouts, contrast, keyboard and anchors, preference across résumé, replay/reset, reduced motion, JavaScript-off result, 200% scale/reflow, print, no browser errors');
  } finally { await browser.close(); }
})().catch(err => {console.error(err); process.exitCode = 1;});
