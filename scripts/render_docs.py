"""Render the canonical guide into the app's readable documentation page.

Build only: run with the Markdown package installed. No runtime dependency.
"""
from html import escape
from pathlib import Path
import re
import markdown

ROOT = Path(__file__).resolve().parents[1]
source = (ROOT/'docs/MODEL_AND_DATA.md').read_text()
intro, *sections = re.split(r'^## ', source, flags=re.M)
intro = re.sub(r'^# .*\n', '', intro, count=1)
rendered = [markdown.markdown(intro, extensions=['tables', 'fenced_code'])]
links = []
for i, section in enumerate(sections):
    title, body = section.split('\n', 1)
    slug = re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-')
    html = markdown.markdown(body, extensions=['tables', 'fenced_code'])
    html = html.replace('<table>', '<div class="table-scroll" tabindex="0" role="region" aria-label="'+escape(title)+'"><table>').replace('</table>', '</table></div>')
    opened = ' open' if i == 0 else ''
    rendered.append(f'<details id="{slug}"{opened}><summary>{escape(title)}</summary><div class="section-body">{html}</div></details>')
    links.append(f'<a href="#{slug}">{escape(title)}</a>')

page = '''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>KitchenFlow guide · KitchenFlow</title><link rel="icon" href="/icon.png">
<style>
:root{--bg:#faf9f6;--card:#fffefa;--ink:#24332e;--body:#34453e;--muted:#56655e;--accent:#007780;--border:#d8ddd6;--tint:#e8f4f2}
*{box-sizing:border-box}html{scroll-behavior:smooth;scroll-padding-top:24px}body{margin:0;background:var(--bg);color:var(--body);font:16px/1.7 system-ui,-apple-system,"Segoe UI",sans-serif}main{max-width:1152px;margin:auto;padding:28px}header{display:flex;gap:32px;align-items:center;border-bottom:1px solid #87bcbc;padding:0 0 20px;flex-wrap:wrap}.wordmark{font-size:23px;font-weight:650;letter-spacing:-1px;text-decoration:none;color:var(--ink)}.wordmark:before{content:'';display:inline-block;width:4px;height:20px;margin-right:10px;background:#e89432;border-radius:2px;vertical-align:-2px}nav{display:flex;flex-wrap:wrap;gap:24px;font-size:14px}nav a{color:var(--body);text-decoration:none}nav a:hover{text-decoration:underline}.intro{margin:32px 0 20px}h1{font-size:26px;line-height:1.3;color:var(--ink);margin:0}article{max-width:960px}h2{font-size:24px;color:var(--ink);line-height:1.3;margin:32px 0 18px}p{margin:12px 0}a{color:#006b73;text-underline-offset:3px}a:focus-visible,summary:focus-visible,button:focus-visible,.table-scroll:focus-visible{outline:3px solid var(--accent);outline-offset:4px}details{border-top:1px solid var(--border);padding:0;margin:0;scroll-margin-top:24px}summary{padding:22px 4px;font-size:18px;font-weight:600;color:var(--ink);cursor:pointer}.section-body{padding:0 4px 24px;max-width:940px}details[open] summary{color:var(--accent)}.table-scroll{overflow-x:auto;max-width:100%;border:1px solid var(--border);border-radius:6px;margin:18px 0;background:var(--card)}table{border-collapse:collapse;width:100%;font-size:15px;text-align:left}th{background:var(--tint);font-weight:600;color:var(--ink)}th,td{padding:13px 16px;vertical-align:top;border-bottom:1px solid var(--border);min-width:130px}tr:last-child td{border-bottom:0}ul{padding-left:24px}li{margin:9px 0}code{font-size:14px;background:#edf0eb;border-radius:3px;padding:2px 4px;overflow-wrap:anywhere}pre{background:#edf0eb;padding:16px;border-radius:6px;overflow:auto}pre code{padding:0;white-space:pre}footer{border-top:1px solid var(--border);padding-top:20px;margin-top:36px;font-size:14px;color:var(--muted)}.tools{display:flex;align-items:center;gap:12px;margin:0 0 20px;flex-wrap:wrap}.tools p{margin:0}.tools button{font:inherit;font-size:14px;padding:9px 14px;border:1px solid var(--border);border-radius:5px;background:var(--card);color:var(--ink);cursor:pointer}.jump-links{display:flex;flex-wrap:wrap;gap:8px 20px;padding:0 4px 20px;font-size:14px}
@media(max-width:640px){main{padding:20px 16px}header{gap:14px}nav{gap:16px}.intro{margin-top:32px}summary{font-size:17px}th,td{padding:10px 12px}h2{font-size:22px}}
@media print{body{background:white}main{max-width:none;padding:0}header nav,.tools,.jump,footer{display:none}details{break-inside:auto}summary{break-after:avoid}.table-scroll{overflow:visible}a{color:inherit}}
</style></head><body><main>
<header><a class="wordmark" href="/simulation?cuisine=Indian">KitchenFlow</a><nav aria-label="Main navigation"><a href="/simulation?cuisine=Indian">Kitchen Monitor</a><a href="/menu?cuisine=Indian">Menu</a><a href="/kitchen?cuisine=Indian">Kitchen</a><a href="/traffic?cuisine=Indian">Traffic</a></nav></header>
<div class="intro"><h1>KitchenFlow guide</h1></div>
<article><div class="tools"><button type="button" id="expand-all">Expand all topics</button><button type="button" id="print-guide">Print guide</button></div>
<details class="jump"><summary>Find a topic</summary><div class="jump-links">TOC</div></details>
CONTENT
</article><footer><p>Delivery-app documentation: <a href="https://merchants.doordash.com/en-us/learning-center/restaurant-staffing-shortages" target="_blank" rel="noopener">DoorDash</a> · <a href="https://merchants.ubereats.com/us/en/academy/storefront/" target="_blank" rel="noopener">Uber Eats</a> · <a href="https://developer.grubhub.com/docs/7tziHSmyEsGZuUXGGr36mT/busy-mode-intervals" target="_blank" rel="noopener">Grubhub</a></p><p><a href="/restaurant-assumptions.pdf" target="_blank" rel="noopener">Restaurant operating inputs (PDF)</a> · <a href="/simulation?cuisine=Indian">Return to Kitchen Monitor</a></p></footer>
</main><script>
const topics=()=>[...document.querySelectorAll('article details:not(.jump)')];
const toggle=document.getElementById('expand-all');
function label(){toggle.textContent=topics().every(d=>d.open)?'Collapse all topics':'Expand all topics';}
toggle.onclick=()=>{const open=!topics().every(d=>d.open);topics().forEach(d=>d.open=open);label();};
topics().forEach(d=>d.addEventListener('toggle',label));
function reveal(){const target=document.getElementById(decodeURIComponent(location.hash.slice(1)));if(target?.tagName==='DETAILS')target.open=true;if(target)requestAnimationFrame(()=>target.scrollIntoView());}
window.addEventListener('hashchange',reveal);reveal();
let beforePrint=[];window.addEventListener('beforeprint',()=>{beforePrint=topics().map(d=>d.open);topics().forEach(d=>d.open=true);});window.addEventListener('afterprint',()=>topics().forEach((d,i)=>d.open=beforePrint[i]));
document.getElementById('print-guide').onclick=()=>window.print();
</script></body></html>'''
page = page.replace('TOC', '\n'.join(links)).replace('CONTENT', '\n'.join(rendered))
(ROOT/'app/documentation.html').write_text(page)
print('Rendered app/documentation.html from docs/MODEL_AND_DATA.md')
