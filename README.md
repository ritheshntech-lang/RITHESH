# Rithesh N | Portfolio
A static portfolio for AI automation, backend integrations, and DevSecOps projects. No build step or external form service is required.

## Engineering labs

[Browse the eight project demos](portfolio-builds/), with setup, tests, and verification notes for each.

## Preview locally
Run `python3 -m http.server 8000` from the repository root, then open http://localhost:8000. The résumé opens at `resume.html`; use its **Print / save as PDF** button for a PDF copy.

## Publish and verify
The intended GitHub Pages URL is https://ritheshntech-lang.github.io/RITHESH/. After merging a release, confirm the Pages source in repository settings, then verify the homepage, résumé, portrait, project link, and share preview at the deployed URL. If the site uses a custom domain, update the canonical and social preview URLs together.

## Content maintenance
Only include client material that is cleared for public sharing. Add measured outcomes with a test baseline. Move planned projects into the completed case studies once their code or demo is available.

Run `python3 tests/smoke.py` to check local links, markup structure, and the image budget.

## Theme switcher

The Theme menu is on the portfolio and résumé. A choice stays in the current browser, and the résumé keeps its plain print style. Run `node --test tests/theme.test.cjs` to verify switching and storage behavior.

## Homepage walkthrough

The Webhook Gateway replay is static and uses no API. Its timeline follows the
synthetic SQLite demo in `portfolio-builds/webhook-gateway/demo.py`. The final
counters and all four steps stay visible without JavaScript. Replay highlights
the steps; Reset returns to the static result. Reduced motion skips the timeline.

To refresh the journal pointer, edit the marked **Latest lab** paragraph in
`index.html` and its adjacent verification status. Keep
`#engineering-labs-title` and `#ai-toolkit` stable for existing links.

For optional browser regression coverage, install Playwright and its Chromium
browser in your test environment, serve the site on port 8000, then run
`node tests/browser.cjs`. Set `PORTFOLIO_URL` if testing a different base URL.
Set `SHOT_DIR` to an existing folder to save desktop and mobile images and an
A4 résumé PDF. The static site itself does not require these tools.

## Cinematic Signal Studio (December 2026)

The static portfolio keeps its original layout entry points, all eight local labs,
four original palette choices and the existing replay. The redesigned homepage
adds a portrait hero, scroll-associated timeline, accessible technical panels,
project evidence registry, milestone album, research links, and a contact draft
builder. It has no WebGL, paid service, analytics tracker or model API.

- `data/projects.json`: reviewed public project metadata. The generated additional
  lab cards are bounded by registry comments; `python scripts/render_projects.py`
  updates only those cards. The three featured projects and career workflow's
  **Latest lab** paragraph remain curated separately to preserve existing links.
- `resume.pdf`: downloadable A4 public-facing résumé; regenerate with real public
  URLs in PDF annotations whenever the approved résumé changes. The HTML résumé
  remains printable and theme-aware.
- `python tests/smoke.py`, `python scripts/render_projects.py --check`,
  `node --test tests/theme.test.cjs` and `node --check cinematic.js` check the
  dependency-free source. `python tests/cinematic_browser.py` uses optional
  Python Playwright + Chromium; set `CHROMIUM_BIN`, `SHOT_DIR` and optionally
  `AXE_JS` to a local axe-core build for responsive/interaction/contrast checks.
- Keep original and approved assets; no walking sequence or fake journey photos.
  Screen panels and skill nodes expose accessible readable content at all widths.
  The local contact picker produces a mailto draft only; never sends.

For ongoing verified updates: review public repo README, status, actual tests and
limitations; update existing project cards instead of cloning them, maintain the
journal pointer and rebuild/check only affected sections. Do not expose private
repository/customer material. Review links, screenshot mobile/desktop and check
accessibility each Sunday. Do not redesign daily.

### Unframed hero refinement

The homepage uses two responsive alpha WebP derivatives of the newer
owner-supplied portrait approved on 31 December. Local segmentation and alpha
matting refine the supplied purple-lit silhouette without regenerating the face;
a waist-up crop and CSS-only lower fade integrate the torso into each theme.
The original photograph, room portrait used in the contact section, social image,
résumé, project registry, and all sections after the hero are unchanged.
The image loads at high priority with explicit dimensions and responsive sizes.
The name remains real heading text; the decorative lights and portrait fade
honor system or stored reduced-motion preferences. Retain this unframed
composition when making subsequent content updates.
