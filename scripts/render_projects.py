"""Regenerate the additional public lab cards from reviewed registry entries.
No GitHub tokens, network calls, private repo crawling or automatic publishing.
Run after verified content changes: python scripts/render_projects.py; use --check in CI.
The three featured cases and latest journal pointer are curated in index.html.
"""
import argparse
import html
import json
from pathlib import Path
from urllib.parse import quote
ROOT=Path(__file__).resolve().parents[1]
START="<!-- registry: additional public projects begin -->"
END="<!-- registry: additional public projects end -->"
FIELDS=["id","name","path","area","status","problem","architecture","tools","security","result","limit"]
STATUSES={"Verified local lab","Verified local rehearsal","Research experiment","Working prototype","In development","Planned"}
e=html.escape

def render():
    entries=json.loads((ROOT/"data/projects.json").read_text())["projects"]
    assert len({p["id"] for p in entries})==len(entries),"Duplicate project ID"
    assert len({p["path"] for p in entries})==len(entries),"Duplicate project path"
    lines=[]
    for p in entries:
        assert all(isinstance(p.get(k),str) and p[k].strip() for k in FIELDS)
        assert p["id"].replace("-","").isalnum() and p["path"].replace("-","").isalnum()
        assert p["status"] in STATUSES
        assert (ROOT/"portfolio-builds"/p["path"]/"README.md").is_file()
        if p["id"] in {"webhook-gateway","support-copilot","secure-release"}: continue
        specs=(("Problem","problem"),("Architecture","architecture"),("Stack","tools"),("Security & trade-offs","security"),("Observed evidence","result"),("Limits","limit"))
        detail='<details class="engineer-details"><summary>Engineering case study</summary><dl>'+''.join('<div><dt>'+e(k)+'</dt><dd>'+e(p[v])+'</dd></div>' for k,v in specs)+'</dl></details>'
        lines.append(f'<article class="lab-card" id="{e(p["id"])}"><span class="tag">{e(p["status"])}</span><p class="folio-label">{e(p["area"])}</p><h4>{e(p["name"])}</h4><p>{e(p["problem"])}</p><p class="flow">{e(p["architecture"])}</p><p class="evidence"><strong>Evidence:</strong> {e(p["result"])}</p>{detail}<a class="text-link" href="https://github.com/ritheshntech-lang/RITHESH/tree/main/portfolio-builds/{quote(p["path"])}">Source &amp; reproducibility ↗</a></article>')
    path=ROOT/"index.html"
    markup=path.read_text()
    before,body=markup.split(START,1); _,after=body.split(END,1)
    expected=before+START+"\n"+"\n".join(lines)+"\n"+END+after
    return path, markup, expected
if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("--check",action="store_true")
    args=parser.parse_args();path,old,new=render()
    if args.check:
        assert old==new,"Registry and rendered cards differ"
        print("PASS: reviewed project registry matches rendered cards")
    else:
        path.write_text(new)
        print("Rendered reviewed project cards")
