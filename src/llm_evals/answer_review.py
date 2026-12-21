"""Blind owner check. Export question IDs, verdicts and notes without any model scores."""

import hashlib
import json
from html import escape

from llm_evals import baseline, scoring
from llm_evals.chunking import chunk_snapshot
from llm_evals.config import ROOT

OUT = ROOT / "reports/review/answer-check.html"
SAMPLE = baseline.RUNS / "m3-label-sample.json"


def examples():
    sample = json.loads(SAMPLE.read_text())
    if not sample["complete"] or [r["id"] for r in sample["rows"]] != baseline.label_ids():
        raise ValueError("Incomplete review sample")
    if sample["evaluation"] != scoring.verify():
        raise ValueError("Stale review sample")
    chunks = {c.id: c for c in chunk_snapshot("A")}
    cases = {i["id"]: i for i in scoring.cases()}
    for row in sample["rows"]:
        a = row["answer"]
        c = cases[row["id"]]
        if a["question"] != c["question"]:
            raise ValueError("Question mismatch")
        yield {
            "id": row["id"],
            "question": a["question"],
            "answer": a["text"],
            "status": a["status"],
            "reference": c["reference_answer"],
            "source": chunks[c["source"]["chunk"]].text,
            "citations": {f"S{s['n']}": chunks[s["id"]].text for s in a["sources"] if s["n"] in a["cited"]},
        }


def write(path=OUT):
    rows = list(examples())
    cards = []
    for i, r in enumerate(rows, 1):

        def evidence(title, text):
            return f"<details><summary>{escape(title)}</summary><p>{escape(text)}</p></details>"

        citations = "".join(evidence(f"[{n}] Cited passage", t) for n, t in r["citations"].items())
        cards.append(f'''<article data-id="{r["id"]}" hidden>
<small>ANSWER {i:02} OF {len(rows)} &nbsp; / &nbsp; {r["id"]}</small>
<h2>{escape(r["question"])}</h2>
<div class="grid"><section><b>Assistant · {escape(r["status"])}</b><p>{escape(r["answer"])}</p>
{citations or "<em>No cited passage</em>"}</section>
<section><b>Reference · August 2024</b><p>{escape(r["reference"])}</p>
{evidence("Reference passage", r["source"])}</section></div>
<textarea placeholder="Optional note" aria-label="Note for {r["id"]}"></textarea>
<div class="actions"><button data-v="pass">Pass</button><button data-v="fail">Fail</button></div>
</article>''')
    version = hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()[:16]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(TEMPLATE.replace("@@VERSION@@", version).replace("@@CARDS@@", "".join(cards)))
    return str(path)


TEMPLATE = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Azure · Answer review</title>
<style>
*{box-sizing:border-box}body{margin:auto;padding:24px;max-width:1130px;background:#f1f4f7;color:#142940;font:16px/1.5 system-ui}
header,footer,.actions{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
header{justify-content:space-between}h1{font-size:24px}h2{font-size:clamp(20px,3vw,26px);line-height:1.25}
article{padding:clamp(16px,3vw,32px);background:white;border-radius:16px;margin:16px 0;border:1px solid #dae1ea}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,350px),1fr));gap:18px}
section{background:#eef6fc;padding:16px;border-radius:12px;overflow-wrap:anywhere}section+section{background:#f4f4f1}
summary,button{cursor:pointer}summary,small{color:#175989;font-weight:650}section p{white-space:pre-wrap}
button,textarea{padding:11px;border:1px solid #bac8d6;background:white;color:inherit;border-radius:8px;font:inherit}
textarea{width:100%;margin:16px 0 8px}button:hover{border-color:#175989}button:disabled{opacity:.5}
.actions button{flex:1;font-weight:bold}button[aria-pressed=true]{background:#12604e;color:white}
button[data-v=fail][aria-pressed=true]{background:#95322c}progress{width:100%;accent-color:#12604e}
#copy{background:#173553;color:white;margin-left:auto}output{font-size:14px}footer{margin-bottom:14px}
</style>
<header><h1>Azure landing zones · Answer review</h1><strong id="count"></strong></header>
<progress aria-label="Completed" id="progress"></progress>
<p>Would you send this answer to a colleague using the 2024 guidance? <b>Pass</b> if it answers the question correctly and its factual claims are supported by its citations. Equivalent phrasing is fine. <b>Fail</b> for a wrong or missing essential fact, unsupported claim, rejected answer or refusal. All questions here are answerable.</p>
@@CARDS@@
<footer><button id="back">Previous</button><button id="next">Next</button><button id="copy">Copy verdicts</button><button id="download">Download JSON</button></footer>
<output aria-live="polite" id="msg"></output>
<script>
const get=id=>document.getElementById(id),cards=[...document.querySelectorAll('article')],key='m3-@@VERSION@@';
let data={},index=0;
try{data=JSON.parse(localStorage.getItem(key)||'{}')}catch{get('msg').textContent='Browser storage unavailable. Export before closing.'}
const rows=()=>cards.map(c=>({id:c.dataset.id,...data[c.dataset.id]}));
function render(){
 const done=rows().filter(r=>r.verdict).length;
 get('count').textContent=done+' / '+cards.length+' reviewed';
 get('progress').max=cards.length;get('progress').value=done;
 get('back').disabled=index===0;get('next').disabled=index===cards.length-1;
 cards.forEach((c,i)=>{c.hidden=i!==index;const r=data[c.dataset.id]||{};
 c.querySelector('textarea').value=r.note||'';
 c.querySelectorAll('[data-v]').forEach(b=>b.setAttribute('aria-pressed',String(r.verdict===b.dataset.v)))});
}
function save(id,value){
 data[id]={...data[id],...value};
 try{localStorage.setItem(key,JSON.stringify(data));get('msg').textContent='Saved in this browser. Copy verdicts when finished.'}
 catch{get('msg').textContent='Browser storage unavailable. Export before closing.'}
}
cards.forEach(c=>{
 c.querySelector('textarea').oninput=e=>save(c.dataset.id,{note:e.target.value});
 c.querySelectorAll('[data-v]').forEach(b=>b.onclick=()=>{save(c.dataset.id,{verdict:b.dataset.v});render()})
});
get('back').onclick=()=>{index--;render()};get('next').onclick=()=>{index++;render()};
get('copy').onclick=async()=>{try{await navigator.clipboard.writeText(JSON.stringify(rows()));get('msg').textContent='Copied. Paste the verdicts into chat.'}catch{get('msg').textContent='Copy blocked. Use Download JSON.'}};
get('download').onclick=()=>{const a=document.createElement('a');a.download=key+'.json';
a.href=URL.createObjectURL(new Blob([JSON.stringify(rows())],{type:'application/json'}));a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)};
index=Math.max(0,rows().findIndex(r=>!r.verdict));render()
</script></html>"""
