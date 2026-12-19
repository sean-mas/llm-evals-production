"""Build a standalone review page with versioned browser storage and JSON export."""

import hashlib
import json

from llm_evals import golden
from llm_evals.chunking import chunk_snapshot
from llm_evals.config import ROOT

OUT = ROOT / "reports" / "review" / "golden-check.html"


def sample_items(slices: tuple[str, ...] = ("normal", "changed", "out_of_scope")) -> list[dict]:
    cand = golden.load_candidates()
    texts = {c.id: c.text for snap in ("A", "B") for c in chunk_snapshot(snap)}
    by_id = {i["id"]: i for i in cand["items"]}
    rows = []
    for qid in cand["human_check_ids"]:
        item = dict(by_id[qid])
        if item["slice"] not in slices:
            continue
        if "source" in item:
            item["source_text"] = texts.get(item["source"]["chunk"], "")
        if "source_b" in item:
            item["source_b_text"] = texts.get(item["source_b"]["chunk"], "")
        rows.append(item)
    return rows


def write(slices: tuple[str, ...] = ("normal", "changed", "out_of_scope")) -> str:
    rows = sample_items(slices)
    data = json.dumps(rows, ensure_ascii=False).replace("<", "\\u003c")
    page = TEMPLATE.replace("__DATA__", data).replace("__N__", str(len(rows)))
    page = page.replace("__VERSION__", hashlib.sha256(data.encode()).hexdigest()[:16])
    out = OUT.with_name("changed-check.html") if slices == ("changed",) else OUT
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page)
    return str(out)


TEMPLATE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Golden set check</title>
<meta name="claude:search" content="A review page for checking test questions drafted for an Azure landing zone docs assistant. Each card shows a question, its reference answer and key facts beside the docs passage it came from, with buttons to mark it correct, needing a fix, or rejected. Like a QA checklist or annotation tool.">
<style>
:root{color-scheme:light dark;--bg:light-dark(#e7e4df,#171513);--panel:light-dark(#fff,#221f1c);--ink:light-dark(#111,#eee9e2);--mute:light-dark(#5c5650,#a59d93);--line:light-dark(#cfc9c1,#3a3530);--brick:#c8371e;--ok:light-dark(#1f6f43,#5cc08a);--fix:light-dark(#8a5a00,#e0a53a)}
:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 "Schibsted Grotesk",system-ui,sans-serif;overflow-x:clip}
header{background:var(--ink);color:var(--bg);padding:28px 16px 22px}
header div,main{max-width:1240px;margin:0 auto}
h1{font-size:clamp(30px,5vw,46px);line-height:1.05;margin:0 0 10px;font-weight:700}
header p{margin:0;max-width:70ch;color:color-mix(in srgb,var(--bg) 80%,transparent)}
.bar{position:sticky;top:0;z-index:2;background:var(--bg);border-bottom:1px solid var(--line);padding:10px 16px}
.bar div{max-width:1240px;margin:0 auto;display:flex;gap:16px;align-items:center;flex-wrap:wrap}
.track{flex:1 1 200px;height:10px;background:var(--line);border-radius:5px;overflow:hidden}
.fill{height:100%;background:var(--brick);width:0}
#count{font-weight:700}#save{color:var(--mute);font-size:14px}
main{padding:20px 16px 60px;display:grid;gap:18px}
article{background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:18px;display:grid;gap:12px}
article.done{border-color:var(--mute)}
.meta{display:flex;gap:10px;flex-wrap:wrap;font-size:14px;color:var(--mute)}
.tag{font-weight:600;color:var(--brick)}
h2{font-size:21px;line-height:1.25;margin:0}
.cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr));gap:14px}
h3{font-size:14px;margin:0 0 4px;color:var(--mute);font-weight:600}
.facts{display:flex;gap:6px;flex-wrap:wrap;margin:0;padding:0;list-style:none}
.facts li{border:1px solid var(--line);border-radius:4px;padding:1px 8px;font-size:14px}
.passage{max-height:240px;overflow:auto;white-space:pre-wrap;font-size:14px;line-height:1.5;border-left:3px solid var(--line);padding:4px 10px;margin:0}
.passage mark{background:color-mix(in srgb,var(--brick) 25%,transparent);color:inherit}
.verdict{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.verdict button{min-height:44px;padding:0 16px;border:1px solid var(--line);background:var(--bg);color:var(--ink);border-radius:6px;font:inherit;font-weight:600;cursor:pointer}
.verdict button:focus-visible,textarea:focus-visible{outline:3px solid var(--brick);outline-offset:2px}
.verdict button[aria-pressed=true][data-v=correct]{background:var(--ok);color:#fff;border-color:var(--ok)}
.verdict button[aria-pressed=true][data-v=fix]{background:var(--fix);color:#fff;border-color:var(--fix)}
.verdict button[aria-pressed=true][data-v=reject]{background:var(--brick);color:#fff;border-color:var(--brick)}
textarea{width:100%;min-height:44px;font:16px/1.4 inherit;padding:8px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--ink)}
.how{max-width:1240px;margin:0 auto;padding:0 16px;font-size:15px}
.how ul{margin:6px 0 0;padding-left:20px}
#offline{display:none;background:var(--brick);color:#fff;padding:8px 16px}
footer{max-width:1240px;margin:0 auto;padding:0 16px 40px;display:flex;gap:10px;align-items:center;flex-wrap:wrap}
footer button{min-height:44px;padding:0 16px;border-radius:6px;border:1px solid var(--line);background:var(--panel);color:var(--ink);font:inherit;cursor:pointer}
</style></head><body>
<header><div>
<h1>Check __N__ drafted test questions</h1>
<p>Check whether each answer follows from its passage. For a change, would an engineer actually do something different? Flag wording changes, unsupported claims and repeated questions. A missing detail alone does not prove a feature was removed.</p>
</div></header>
<div id="offline">Local saving is unavailable. Download your verdicts before closing.</div>
<div class="bar"><div><span id="count">0 of __N__ checked</span><div class="track"><div class="fill" id="fill"></div></div><span id="save"></span></div></div>
<section class="how"><p><b>For each card, ask:</b></p><ul>
<li><b>Normal:</b> would a real engineer ask this? Does the passage fully answer it? Are the reference answer and key facts right, and enough?</li>
<li><b>Changed:</b> is the old answer really different from the new one, and is each right for its version?</li>
<li><b>Out of scope:</b> should the assistant really refuse this, or do the docs actually cover it?</li>
</ul><p><b>Needs a fix</b> = good question, small error (say what in the note). <b>Reject</b> = drop it.</p></section>
<main id="list"></main>
<footer><button type="button" id="download">Download verdicts</button><button id="copy" type="button">Copy my verdicts</button><span id="copied"></span></footer>
<script>
{
const items=__DATA__;
const N=items.length, state={};
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const label={normal:"Normal",changed:"Changed between 2024 and 2026",out_of_scope:"Out of scope: must refuse"};
const mark=(text,facts)=>{let t=esc(text);for(const f of facts||[])for(const alt of String(f).split("|")){const a=esc(alt.trim());if(a.length>2)t=t.split(a).join("<mark>"+a+"</mark>")}return t};
const facts=f=>`<ul class="facts">${(f||[]).map(x=>`<li>${esc(x)}</li>`).join("")}</ul>`;
const body=i=>i.slice==="normal"?`<div class="cols"><div><h3>Reference answer</h3><p style="margin:0">${esc(i.reference_answer)}</p><h3 style="margin-top:10px">Key facts a correct answer must contain</h3>${facts(i.key_facts)}</div><div><h3>Source: ${esc(i.source.title)} › ${esc(i.source.section)}</h3><p class="passage">${mark(i.source_text,i.key_facts)}</p></div></div>`
 :i.slice==="changed"?`<div class="cols"><div><h3>Answer in the 2024 docs</h3><p style="margin:0 0 6px">${esc(i.reference_answer)}</p>${facts(i.key_facts)}<h3 style="margin-top:10px">2024 passage: ${esc(i.source.title)}</h3><p class="passage">${mark(i.source_text,i.key_facts)}</p></div><div><h3>Answer in the 2026 docs</h3><p style="margin:0 0 6px">${esc(i.reference_answer_b)}</p>${facts(i.key_facts_b)}<h3 style="margin-top:10px">2026 passage: ${esc(i.source_b.title)}</h3><p class="passage">${mark(i.source_b_text,i.key_facts_b)}</p></div></div>`
 :`<div><h3>Kind</h3><p style="margin:0">${esc(i.kind.replace("_"," "))}: ${esc(i.why_not_covered)}</p></div>`;
document.getElementById("list").innerHTML=items.map(i=>`<article id="${esc(i.id)}"><div class="meta"><span class="tag">${label[i.slice]}</span><span>${esc(i.id)}</span>${i.type?`<span>${esc(i.type)}</span>`:""}${i.change_kind?`<span>${esc(i.change_kind.replace("_"," "))}</span>`:""}<span>drafted by ${esc(i.drafted_by.split(":")[1])}${i.edited_by?" · edited by "+esc(i.edited_by):""}</span></div><h2>${esc(i.question)}</h2>${body(i)}<div class="verdict" data-id="${esc(i.id)}"><button type="button" data-v="correct" aria-pressed="false">Correct</button><button type="button" data-v="fix" aria-pressed="false">Needs a fix</button><button type="button" data-v="reject" aria-pressed="false">Reject</button></div><textarea id="note-${esc(i.id)}" data-id="${esc(i.id)}" placeholder="Note (what's wrong, or the fix)" aria-label="Note for ${esc(i.id)}"></textarea></article>`).join("");
const paint=id=>{const s=state[id]||{};document.querySelectorAll(`.verdict[data-id="${id}"] button`).forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.v===s.verdict)));const ta=document.getElementById("note-"+id);if(ta&&document.activeElement!==ta)ta.value=s.note||"";document.getElementById(id).classList.toggle("done",!!s.verdict);const n=Object.values(state).filter(x=>x.verdict).length;document.getElementById("count").textContent=`${n} of ${N} checked`;document.getElementById("fill").style.width=(100*n/N)+"%"};
const saveEl=document.getElementById("save"), key="golden-__VERSION__";
const warn=()=>{document.getElementById("offline").style.display="block";saveEl.textContent="Download to save"};
const save=()=>{try{localStorage.setItem(key,JSON.stringify(state));saveEl.textContent="Saved in this browser"}catch{warn()}};
try{
 const previous=JSON.parse(localStorage.getItem(key)||"{}");
 for(const i of items)if(previous[i.id]){state[i.id]=previous[i.id];paint(i.id)}
}catch{warn()}
document.getElementById("list").addEventListener("click",e=>{const b=e.target.closest(".verdict button");if(!b)return;const id=b.parentElement.dataset.id;state[id]={...state[id],verdict:b.dataset.v};paint(id);save()});
document.getElementById("copy").addEventListener("click",async()=>{const out=JSON.stringify(items.map(i=>({id:i.id,...(state[i.id]||{})})));try{await navigator.clipboard.writeText(out);document.getElementById("copied").textContent="Copied. Paste it into the chat."}catch(e){document.getElementById("copied").textContent="Copy was blocked by the browser."}});
document.getElementById("list").addEventListener("input",e=>{const id=e.target.dataset.id;if(!id)return;state[id]={...state[id],note:e.target.value};save()});
document.getElementById("download").onclick=()=>{
 const a=document.createElement("a");
 a.href=URL.createObjectURL(new Blob([JSON.stringify(items.map(i=>({id:i.id,...state[i.id]})),null,2)],{type:"application/json"}));
 a.download="verdicts-__VERSION__.json";a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)
};
}
</script></body></html>
"""
