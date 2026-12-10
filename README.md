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
