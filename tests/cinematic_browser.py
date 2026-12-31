"""Local Chromium responsive/interactive regression; no external calls or live effects.
Run: CHROMIUM_BIN=/path/to/chromium SHOT_DIR=/path/to/screens python tests/cinematic_browser.py
Requires pytest-free Python Playwright and Chromium; AXE_JS optionally points to axe.min.js.
"""
from pathlib import Path
from threading import Thread
from functools import partial
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from playwright.sync_api import sync_playwright
import os, json, time

ROOT=Path(__file__).resolve().parents[1]
SHOTS=Path(os.environ.get("SHOT_DIR","/tmp/rithesh-portfolio-shots"))
SHOTS.mkdir(exist_ok=True,parents=True)
class Quiet(SimpleHTTPRequestHandler):
    def log_message(self,*args): pass
server=ThreadingHTTPServer(("127.0.0.1",0),partial(Quiet,directory=ROOT))
Thread(target=server.serve_forever,daemon=True).start()
BASE=f"http://127.0.0.1:{server.server_port}/"
widths=[320,390,768,1024,1366,1536,1920,2560]
themes=["original","light","system","mocha","aubergine","neon"]
report={"viewports":[],"themes":[],"accessibility":[],"localTiming":[],"interactionChecks":[]}
with sync_playwright() as pw:
    options={"args":["--no-sandbox","--disable-gpu","--disable-dev-shm-usage"]}
    if os.environ.get("CHROMIUM_BIN"): options["executable_path"]=os.environ["CHROMIUM_BIN"]
    browser=pw.chromium.launch(**options)
    page=browser.new_page(viewport={"width":1366,"height":900},device_scale_factor=1)
    errors=[]
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.on("response",lambda r:errors.append(f"HTTP {r.status}: {r.url}") if r.url.startswith(BASE) and r.status>=400 else None)
    page.route("**/*",lambda route: route.continue_() if route.request.url.startswith(BASE) or route.request.url.startswith("data:") else route.abort())
    page.add_init_script("""window.__timing={lcp:0,cls:0};try {new PerformanceObserver(l=>{for(const e of l.getEntries())window.__timing.lcp=e.startTime}).observe({type:'largest-contentful-paint', buffered:true});new PerformanceObserver(l=>{for(const e of l.getEntries())if(!e.hadRecentInput)window.__timing.cls+=e.value}).observe({type:'layout-shift',buffered:true})}catch{}""")
    page.goto(BASE,wait_until="load")
    assert page.locator("h1").text_content()=="Rithesh N"
    page.keyboard.press("Tab"); assert page.evaluate("document.activeElement.textContent")=="Skip to content"
    page.keyboard.press("Enter");assert page.evaluate("document.activeElement.id")=="main"
    page.evaluate("document.activeElement.blur()")
    picker=page.get_by_role("combobox",name="Color theme")
    def layout(w,h,theme):
        page.set_viewport_size({"width":w,"height":h})
        page.evaluate("window.scrollTo(0,0)")
        page.wait_for_timeout(90)
        metrics=page.evaluate("""() => ({overflow:document.documentElement.scrollWidth>innerWidth+1, img:document.querySelector('.portrait img').complete&&document.querySelector('.portrait img').naturalWidth>0, title:document.querySelector('h1').getBoundingClientRect().width, titleFits:(()=>{let r=document.querySelector('h1').getBoundingClientRect();return r.left>=0&&r.right<=innerWidth+1})(), unframed:getComputedStyle(document.querySelector('.portrait')).borderRadius==='0px'&&getComputedStyle(document.querySelector('.portrait img')).borderRadius==='0px', CTA: [...document.querySelectorAll('.hero-copy .button')].every(a=>{let r=a.getBoundingClientRect();return r.width>0&&r.left>=0&&r.right<=innerWidth+1}), broken:[...document.querySelectorAll('img')].filter(i=>i.complete&&!i.naturalWidth).length})""")
        assert not metrics["overflow"],(w,h,theme,metrics)
        assert metrics["img"] and metrics["CTA"] and metrics["titleFits"] and metrics["unframed"] and not metrics["broken"],(w,h,theme,metrics)
        return metrics
    for w in widths:
        h=844 if w<600 else 900
        metrics=layout(w,h,"original"); report["viewports"].append({"width":w,"height":h,**metrics})
        page.screenshot(path=str(SHOTS/f"after-{w}.png"),animations="disabled")
        page.screenshot(path=str(SHOTS/f"after-full-{w}.png"),animations="disabled",full_page=True)
    for w,h in [(844,390),(1024,768)]:
        report["viewports"].append({"width":w,"height":h,**layout(w,h,"original")})
        page.screenshot(path=str(SHOTS/f"landscape-{w}x{h}.png"),animations="disabled")
    for theme in themes:
        picker.select_option(theme)
        for w,h in [(390,844),(1366,900)]:layout(w,h,theme)
        page.screenshot(path=str(SHOTS/f"theme-{theme}.png"),animations="disabled")
        if os.environ.get("AXE_JS"):
            page.add_script_tag(path=os.environ["AXE_JS"])
            a=page.evaluate("""async () => {const r=await axe.run({runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}});return r.violations.map(v=>({id:v.id,impact:v.impact,description:v.description,targets:v.nodes.map(n=>n.target)}))}""")
            report["accessibility"].append({"theme":theme,"violations":a})
        report["themes"].append(theme)
        (SHOTS/"accessibility-interim.json").write_text(json.dumps(report["accessibility"],indent=2))
    picker.select_option("mocha");page.reload(wait_until="load");assert picker.input_value()=="mocha"
    page.get_by_role("link",name="View résumé",exact=False).first.click();assert page.get_by_role("combobox",name="Color theme").input_value()=="mocha"
    page.emulate_media(media="print");assert not page.locator(".resume-nav").is_visible()
    page.pdf(path=str(SHOTS/"Resume print.pdf"),prefer_css_page_size=True,print_background=False)
    page.emulate_media(media="screen");page.get_by_role("link",name="AI toolkit").click();assert page.locator("#ai-toolkit").is_visible()
    page.goto(BASE);picker.select_option("original")
    for s in ["about","experience","skills","projects","journey","education-training","research","contact"]:
        page.locator(f'.topbar nav a[href="#{s}"]').click();assert page.url.endswith('#'+s)
        assert page.locator('#'+s).is_visible()
        page.wait_for_timeout(300)
    report["interactionChecks"].append("8 navigation anchors")
    for control in page.locator(".role-screen summary, .tech-node summary, .engineer-details summary").all():
        control.focus();control.press("Enter");assert control.evaluate("e=>e.parentElement.open"),control.inner_text()
        control.press("Enter");assert not control.evaluate("e=>e.parentElement.open"),control.inner_text()
    report["interactionChecks"].append("all 12 role, six technology, eight case-study details open and close")
    page.locator("#ai-toolkit summary").click();assert page.locator("#applied-ai-title").is_visible()
    page.locator(".more-work summary").click();assert page.locator(".secondary-work").first.is_visible()
    page.get_by_role("button",name="Replay outage").click();page.wait_for_timeout(4300)
    assert len(page.locator(".trace-steps li").all())==4
    assert "One CRM record" in page.locator("[data-status]").inner_text()
    page.get_by_role("button",name="Reset replay").click()
    assert "Final result" in page.locator("[data-status]").inner_text()
    report["interactionChecks"].append("existing outage replay and reset")
    assert page.locator("[data-page-status]").inner_text()=="1 / 4"
    for i in range(2,5):
        page.locator("[data-next]").click();assert page.locator("[data-page-status]").inner_text()==f"{i} / 4"
    assert page.locator("[data-next]").is_disabled()
    for i in range(3,0,-1):
        page.locator("[data-prev]").click();assert page.locator("[data-page-status]").inner_text()==f"{i} / 4"
    report["interactionChecks"].append("album previous/next, boundary buttons")
    page.get_by_label("AI automation",exact=True).check()
    page.get_by_label("Backend engineering",exact=True).check()
    from urllib.parse import unquote
    href=unquote(page.locator("#email-draft").get_attribute("href"))
    assert "AI automation, Backend engineering" in href and href.startswith("mailto:")
    report["interactionChecks"].append("contact topic mailto preview; no send")
    page.locator("#motion-toggle").click();assert page.locator("html").get_attribute("data-reduced-motion")=="true"
    page.get_by_role("button",name="Replay outage").click();assert page.locator("[aria-current=step]").count()==0
    page.reload();assert page.locator("html").get_attribute("data-reduced-motion")=="true"
    page.locator("#motion-toggle").click();page.emulate_media(reduced_motion="reduce");page.wait_for_function("document.documentElement.dataset.reducedMotion==='true'")
    report["interactionChecks"].append("stored reduced motion and system preference")
    page.emulate_media(reduced_motion="no-preference");page.goto(BASE)
    for section in ["experience","roles","skills","projects","journey","research","contact"]:
        page.locator('#'+section).screenshot(path=str(SHOTS/f"section-{section}.png"),animations="disabled")
    for w,h in [(1366,900),(390,844)]:
        page.set_viewport_size({"width":w,"height":h});page.goto(BASE,wait_until="load");page.wait_for_timeout(650)
        metrics=page.evaluate("""() => ({...window.__timing,domContentLoaded:performance.getEntriesByType('navigation')[0].domContentLoadedEventEnd,load:performance.getEntriesByType('navigation')[0].loadEventEnd})""");report["localTiming"].append({"width":w,**metrics});assert metrics["cls"] < .1,(w,metrics)
    nojs=browser.new_context(java_script_enabled=False,viewport={"width":390,"height":844})
    fallback=nojs.new_page();fallback.goto(BASE);assert fallback.locator("#projects").is_visible() and fallback.locator("[data-page]").count()==4 and fallback.locator("[data-page]:visible").count()==4
    report["interactionChecks"].append("no-JavaScript content and journey fallback")
    nojs.close();browser.close()
    assert not errors,errors
    report["browserErrors"]=errors
server.shutdown()
(SHOTS/"browser-report.json").write_text(json.dumps(report,indent=2))
print(json.dumps({"viewports":len(report["viewports"]),"themes":report["themes"],"interactionChecks":report["interactionChecks"],"timing":report["localTiming"],"axe":report["accessibility"]},indent=2))
