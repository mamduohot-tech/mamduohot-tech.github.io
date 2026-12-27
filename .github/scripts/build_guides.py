# -*- coding: utf-8 -*-
"""Builds one static page per guide from index.html (dalil al-shira al-dhaki).

Runs in GitHub Actions on every push that changes index.html, so the guide
pages and sitemap.xml always follow the main page. Standard library only.

  python3 .github/scripts/build_guides.py [repo_root]

For each <section id="slug" data-g=".." data-k=".."> in index.html it writes
<slug>/index.html, rewrites sitemap.xml and deletes guide folders whose guide
is gone. With --link-index it also adds a "صفحة الدليل" link inside each
section of index.html (once); on the main page a small script adds that link
to any section that lacks it, so new guides get it without rewriting index.html.
"""
import datetime
import html
import json
import os
import re
import shutil
import sys

SITE = "https://mamduohot-tech.github.io/"
MARK = "<!--guide-page-->"
ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
ROOT = ARGS[0] if ARGS else "."


def read(p):
    with open(os.path.join(ROOT, p), encoding="utf-8") as f:
        return f.read()


def write(p, s):
    full = os.path.join(ROOT, p)
    os.makedirs(os.path.dirname(full) or ".", exist_ok=True)
    with open(full, "w", encoding="utf-8", newline="") as f:
        f.write(s)


def one(pattern, text, what, flags=re.S):
    m = re.search(pattern, text, flags)
    if not m:
        sys.exit(f"build_guides: could not find {what} in index.html")
    return m


def text_of(fragment):
    return html.unescape(re.sub(r"<[^>]+>", "", fragment)).strip()


def attr(s):
    return html.escape(s, quote=True)


idx = read("index.html")
style = one(r"<style>.*?</style>", idx, "<style>").group(0)
footer = one(r"<footer>.*?</footer>", idx, "<footer>").group(0)
prime = one(r'<div class="note prime">.*?</div>', idx, "prime box").group(0)
disclosure = one(r'<div class="note"><strong>إفصاح:</strong>.*?</div>', idx, "disclosure").group(0)
follow_m = re.search(r'<div class="follow" id="follow">.*?</div></div>', idx, re.S)
follow = follow_m.group(0) if follow_m else ""

SEC = re.compile(r'<section id="([a-z0-9-]+)" data-g="([^"]*)" data-k="([^"]*)">(.*?)</section>', re.S)
guides = []
for m in SEC.finditer(idx):
    slug, group, keys, body = m.groups()
    h2 = one(r"<h2>(.*?)</h2>", body, f"h2 of {slug}").group(1)
    icon_m = re.search(r"<svg.*?</svg>", h2, re.S)
    title = text_of(h2)
    lead_m = re.search(r'<p class="lead">(.*?)</p>', body, re.S)
    lead = text_of(lead_m.group(1)) if lead_m else ""
    table = one(r'<div class="tw">.*?</table></div>', body, f"table of {slug}").group(0)
    names = [text_of(n) for n in re.findall(r'<td data-l="المنتج"><a [^>]*>(.*?)</a>', table, re.S)]
    asins = re.findall(r'<td data-l="المنتج"><a href="https://www\.amazon\.sa/dp/([A-Z0-9]{10})', table)
    fits = [text_of(n) for n in re.findall(r'<td data-l="الأنسب لـ">(.*?)</td>', table, re.S)]
    guides.append(dict(slug=slug, group=group, keys=keys, title=title, lead=lead,
                       icon=icon_m.group(0) if icon_m else "", table=table, names=names,
                       asins=asins, fits=fits))

if len(guides) < 5:
    sys.exit(f"build_guides: only {len(guides)} guides found, refusing to continue")

# Optional extra content per guide (buying tips and FAQ), kept out of index.html
# so the main page stays short: .github/guide-extra.json {slug: {tips, faq}}.
EXTRA_PATH = os.path.join(ROOT, ".github", "guide-extra.json")
EXTRA = {}
if os.path.isfile(EXTRA_PATH):
    with open(EXTRA_PATH, encoding="utf-8") as f:
        EXTRA = json.load(f)

# Optional hub pages that gather several guides (e.g. ramadan/): .github/hubs.json
# {hubslug: {title, lead, intro, sections: [{h, text, slugs}], when: [[time, what]], faq}}
HUBS_PATH = os.path.join(ROOT, ".github", "hubs.json")
HUBS = {}
if os.path.isfile(HUBS_PATH):
    with open(HUBS_PATH, encoding="utf-8") as f:
        HUBS = json.load(f)


def hub_links(slug):
    out = ""
    for hs, h in HUBS.items():
        if any(slug in s.get("slugs", []) for s in h.get("sections", [])):
            out += f'<p class="nf" style="border-color:var(--acc);background:#f0fdfa"><a href="../{hs}/" style="color:var(--acc);font-weight:700;text-decoration:none">{html.escape(h["title"])} ←</a> {html.escape(h.get("teaser", ""))}</p>'
    return out


_today = datetime.date.today()
YEAR = _today.year + (1 if _today.month == 12 else 0)



def extra_html(slug):
    e = EXTRA.get(slug) or {}
    out = ""
    if e.get("tips") or e.get("notfor"):
        lis = "".join(f"<li><strong>{html.escape(h)}:</strong> {html.escape(t)}</li>" for h, t in e.get("tips", []))
        nf = f'<p class="nf"><strong>لمين ما يناسب؟</strong> {html.escape(e["notfor"])}</p>' if e.get("notfor") else ""
        out += f'<section class="tips"><h2>كيف تختار؟</h2><ul>{lis}</ul>{nf}</section>'
    if e.get("faq"):
        qs = "".join(f"<h3>{html.escape(q)}</h3><p>{html.escape(a)}</p>" for q, a in e["faq"])
        out += f'<section class="faq"><h2>أسئلة شائعة</h2>{qs}</section>'
    return out


def dp(asin, text):
    return f'<a class="btn" href="https://www.amazon.sa/dp/{asin}?tag=smartbuyg0f85-21" rel="nofollow sponsored noopener" target="_blank">{html.escape(text)}</a>'


def answer_html(slug):
    rows = (EXTRA.get(slug) or {}).get("answer")
    if not rows:
        return ""
    lis = "".join(f"<li><strong>{html.escape(h)}:</strong> {html.escape(t)} {dp(a, 'عرض المنتج')}</li>" for h, t, a in rows)
    return f'<div class="ans"><h2>الجواب السريع</h2><ul>{lis}</ul></div>'


def compare_html(slug):
    c = (EXTRA.get(slug) or {}).get("compare")
    if not c:
        return ""
    head = "".join(f'<th scope="col">{html.escape(x)}</th>' for x in c["cols"])
    body = "".join('<tr><th scope="row">' + html.escape(r[0]) + "</th>" + "".join(f"<td>{html.escape(x)}</td>" for x in r[1:]) + "</tr>" for r in c["rows"])
    btns = "".join(f"<td>{dp(a, 'عرض المنتج')}</td>" for a in c["asins"])
    return (f'<section class="cmp"><h2>{html.escape(c["title"])}</h2><table><thead><tr><td></td>{head}</tr></thead>'
            f'<tbody>{body}<tr><td></td>{btns}</tr></tbody></table><p><strong>الخلاصة:</strong> {html.escape(c["verdict"])}</p></section>')


def note_html(slug):
    n = (EXTRA.get(slug) or {}).get("note")
    return f'<div class="note">{html.escape(n)}</div>' if n else ""


EXTRA_CSS = (".tips ul{margin:0;padding:0 18px}.tips li{margin:8px 0;line-height:1.8}"
             ".faq h3{font-size:16px;margin:16px 0 4px}.faq h3:first-of-type{margin-top:4px}.faq p{margin:0;line-height:1.8}"
             ".crumb{font-size:14px;margin:0 0 10px;opacity:.85}.crumb a{color:#fff}"
             "header .home{color:#fff;text-decoration:none;font-weight:600}"
             ".rel ul{margin:0;padding:0 18px}.rel li{margin:4px 0}.rel a{color:var(--acc);font-weight:600;text-decoration:none}"
             ".rel a.allg{display:inline-block;margin-top:12px;color:#fff;background:var(--acc);padding:6px 14px;border-radius:8px;text-decoration:none}"
             ".nf{margin:12px 0 0;padding:10px 14px;border-right:4px solid #c2410c;background:#fff7ed;border-radius:8px;line-height:1.8}"
             ".pickr{background:#fff;border:1px solid var(--line);border-radius:12px;padding:12px 14px;margin:0 0 12px}.pickr p{margin:0 0 8px;font-weight:700}"
             ".pickr button{font:inherit;font-size:14px;border:1px solid var(--line);background:var(--bg);color:var(--ink);padding:6px 12px;border-radius:999px;cursor:pointer;margin:0 0 6px 6px}"
             ".pickr button.on{background:var(--acc);color:#fff;border-color:var(--acc)}tr.pick td{background:#ecfdf5}tr.dim{opacity:.45}"
             ".ans{background:#f0fdfa;border:1px solid var(--acc);border-radius:10px;padding:14px 16px;margin:0 0 18px}.ans h2{font-size:18px}.ans ul{margin:0;padding:0 18px}.ans li{margin:10px 0;line-height:1.8}"
             ".btn{display:inline-block;font-size:14px;color:#fff;background:var(--acc);padding:5px 12px;border-radius:6px;text-decoration:none;white-space:nowrap}"
             ".cmp table{table-layout:fixed}.cmp thead th{font-size:15px;color:var(--ink)}.cmp p{margin:14px 0 0;line-height:1.8}"
             ".hubsec{margin:18px 0}.hubsec ul{margin:0;padding:0 18px}.hubsec li{margin:6px 0;line-height:1.8}.hubsec li a{color:var(--acc);font-weight:700;text-decoration:none}"
             ".when{counter-reset:w;list-style:none;padding:0!important}.when li{background:#fff;border:1px solid var(--line);border-radius:10px;padding:8px 12px}")

# «ساعدني أختار»: buttons from the "الأنسب لـ" cells; a click highlights the matching row.
PICK_JS = r"""<script>(function(){var t=document.querySelector('main section table');if(!t)return;var rows=[].slice.call(t.querySelectorAll('tbody tr'));if(rows.length<2)return;var b=document.createElement('div');b.className='pickr';b.innerHTML='<p>ساعدني أختار: وش يهمك أكثر؟</p>';rows.forEach(function(r,i){var c=r.querySelector('td[data-l="الأنسب لـ"]');if(!c)return;var k=document.createElement('button');k.type='button';k.textContent=c.textContent.trim();k.onclick=function(){var on=k.classList.contains('on');[].forEach.call(b.querySelectorAll('button'),function(x){x.classList.remove('on')});rows.forEach(function(x){x.classList.remove('pick','dim')});if(!on){k.classList.add('on');rows.forEach(function(x,j){x.classList.add(j===i?'pick':'dim')});r.scrollIntoView({behavior:'smooth',block:'center'})}};b.appendChild(k)});var tw=t.closest('.tw')||t;tw.parentNode.insertBefore(b,tw)})();</script>"""
page_style = style.replace("</style>", EXTRA_CSS + "</style>")

SHARE_JS = r"""<script>(function(){var u=document.querySelector('link[rel=canonical]').href,t=document.querySelector('h1').textContent.trim(),s=document.querySelector('main section'),W=window.navigator,e=encodeURIComponent,x=e(t+' — دليل الشراء الذكي'),l=e(u),d=document.createElement('div');d.className='share';d.innerHTML='<span>شارك الدليل:</span><a target="_blank" rel="noopener" href="https://wa.me/?text='+x+'%20'+l+'">واتساب</a><a target="_blank" rel="noopener" href="https://x.com/intent/post?text='+x+'&url='+l+'">X</a><a target="_blank" rel="noopener" href="https://t.me/share/url?url='+l+'&text='+x+'">تيليجرام</a><button type="button">نسخ الرابط</button>';var b=d.querySelector('button');b.addEventListener('click',function(){if(W.share&&/Android|iPhone|iPad/i.test(W.userAgent)){W.share({title:t,url:u}).catch(function(){})}else if(W.clipboard){W.clipboard.writeText(u).then(function(){b.textContent='تم النسخ ✓';setTimeout(function(){b.textContent='نسخ الرابط'},2000)})}else{prompt('انسخ الرابط:',u)}});s.appendChild(d)})();</script>"""

today = datetime.date.today().isoformat()
for g in guides:
    url = f"{SITE}{g['slug']}/"
    seo = (EXTRA.get(g["slug"]) or {}).get("seo_title")
    page_title = f"{seo or g['title'] + ' ' + str(YEAR)} | دليل الشراء الذكي"
    desc = g["lead"] or g["title"]
    if g["names"]:
        desc = f"{desc} ترشيحاتنا: {'، '.join(g['names'][:3])}."
    desc = desc[:300]
    same = [x for x in guides if x["group"] == g["group"] and x["slug"] != g["slug"]]
    others = [x for x in guides if x["group"] != g["group"]]
    rel = "".join(f'<li><a href="../{x["slug"]}/">{html.escape(x["title"])}</a></li>' for x in (same + others)[:8])
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "دليل الشراء الذكي", "item": SITE},
            {"@type": "ListItem", "position": 2, "name": g["group"], "item": f"{SITE}#{g['slug']}"},
            {"@type": "ListItem", "position": 3, "name": g["title"], "item": url}]},
        {"@type": "ItemList", "name": g["title"], "url": url,
         "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": n} for i, n in enumerate(g["names"])]},
    ]}
    faq = (EXTRA.get(g["slug"]) or {}).get("faq")
    if faq:
        ld["@graph"].append({"@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]})
    ld = json.dumps(ld, ensure_ascii=False).replace("</", "<\\/")
    page = (
        '<!DOCTYPE html><html lang="ar" dir="rtl"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>{html.escape(page_title)}</title>'
        f'<meta name="description" content="{attr(desc)}">'
        f'<link rel="canonical" href="{url}"><meta name="robots" content="index,follow,max-image-preview:large">'
        '<meta name="theme-color" content="#14213d">'
        f'<meta property="og:type" content="article"><meta property="og:title" content="{attr(page_title)}">'
        f'<meta property="og:description" content="{attr(desc)}"><meta property="og:url" content="{url}">'
        f'<meta property="og:image" content="{SITE}og.png"><meta property="og:image:width" content="1200">'
        '<meta property="og:image:height" content="630"><meta property="og:locale" content="ar_SA">'
        '<meta name="twitter:card" content="summary_large_image"><meta name="twitter:site" content="@SmartBuyGuideSA">'
        f'<meta name="twitter:title" content="{attr(page_title)}"><meta name="twitter:description" content="{attr(desc)}">'
        f'<meta name="twitter:image" content="{SITE}og.png">'
        f'<script type="application/ld+json">{ld}</script>{page_style}</head><body>'
        '<header><div class="w">'
        f'<p class="crumb"><a class="home" href="../">دليل الشراء الذكي</a> › {html.escape(g["group"])}</p>'
        f'<h1>{html.escape(g["title"])}</h1><p>{html.escape(g["lead"])}</p><p class="disc">بصفتي مشارك لأمازون، فإنني أكسب من عمليات الشراء المؤهلة.</p></div></header>'
        '<main class="w">'
        f'<section id="{g["slug"]}">{answer_html(g["slug"])}<h2>{g["icon"]}الترشيحات</h2>{g["table"]}</section>{compare_html(g["slug"])}'
        f'{extra_html(g["slug"])}{note_html(g["slug"])}{hub_links(g["slug"])}{prime}'
        f'<section class="rel"><h2>أدلة أخرى قد تهمك</h2><ul>{rel}</ul>'
        '<a class="allg" href="../">كل الأدلة والبحث</a></section>'
        f'{follow}{disclosure}</main>{footer}{SHARE_JS}{PICK_JS}{MARK}</body></html>'
    )
    write(f"{g['slug']}/index.html", page)

gmap = {g["slug"]: g for g in guides}
for hs, h in HUBS.items():
    url = f"{SITE}{hs}/"
    ptitle = f"{h['title']} {YEAR} | دليل الشراء الذكي"
    desc = h.get("lead", h["title"])[:300]
    secs, items = "", []
    for s in h.get("sections", []):
        lis = ""
        for sl in s.get("slugs", []):
            g = gmap.get(sl)
            if not g:
                continue
            items.append(g)
            top = f" — أعلى ترشيح: {html.escape(g['names'][0])} ({html.escape(g['fits'][0])})" if g["names"] and g["fits"] else ""
            lis += f'<li><a href="../{sl}/">{html.escape(g["title"])}</a>{top}</li>'
        if lis:
            secs += f'<section class="hubsec"><h2>{html.escape(s["h"])}</h2><p>{html.escape(s.get("text", ""))}</p><ul>{lis}</ul></section>'
    when = "".join(f"<li><strong>{html.escape(a)}:</strong> {html.escape(b)}</li>" for a, b in h.get("when", []))
    whens = f'<section class="hubsec"><h2>{html.escape(h.get("when_title", "متى تشتري؟"))}</h2><ol class="when">{when}</ol></section>' if when else ""
    faq = h.get("faq") or []
    faqs = ("<section class=\"faq\"><h2>أسئلة شائعة</h2>" + "".join(f"<h3>{html.escape(q)}</h3><p>{html.escape(a)}</p>" for q, a in faq) + "</section>") if faq else ""
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "دليل الشراء الذكي", "item": SITE},
            {"@type": "ListItem", "position": 2, "name": h["title"], "item": url}]},
        {"@type": "ItemList", "name": h["title"], "url": url,
         "itemListElement": [{"@type": "ListItem", "position": i + 1, "url": f"{SITE}{g['slug']}/", "name": g["title"]} for i, g in enumerate(items)]}]}
    if faq:
        ld["@graph"].append({"@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]})
    ld = json.dumps(ld, ensure_ascii=False).replace("</", "<\\/")
    page = (
        '<!DOCTYPE html><html lang="ar" dir="rtl"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>{html.escape(ptitle)}</title><meta name="description" content="{attr(desc)}">'
        f'<link rel="canonical" href="{url}"><meta name="robots" content="index,follow,max-image-preview:large">'
        '<meta name="theme-color" content="#14213d">'
        f'<meta property="og:type" content="article"><meta property="og:title" content="{attr(ptitle)}">'
        f'<meta property="og:description" content="{attr(desc)}"><meta property="og:url" content="{url}">'
        f'<meta property="og:image" content="{SITE}og.png"><meta property="og:image:width" content="1200">'
        '<meta property="og:image:height" content="630"><meta property="og:locale" content="ar_SA">'
        '<meta name="twitter:card" content="summary_large_image"><meta name="twitter:site" content="@SmartBuyGuideSA">'
        f'<meta name="twitter:title" content="{attr(ptitle)}"><meta name="twitter:description" content="{attr(desc)}">'
        f'<meta name="twitter:image" content="{SITE}og.png">'
        f'<script type="application/ld+json">{ld}</script>{page_style}</head><body>'
        '<header><div class="w">'
        f'<p class="crumb"><a class="home" href="../">دليل الشراء الذكي</a> › {html.escape(h["title"])}</p>'
        f'<h1>{html.escape(h["title"])}</h1><p>{html.escape(h.get("lead", ""))}</p><p class="disc">بصفتي مشارك لأمازون، فإنني أكسب من عمليات الشراء المؤهلة.</p></div></header>'
        f'<main class="w"><section><p>{html.escape(h.get("intro", ""))}</p></section>{whens}{secs}{faqs}{prime}'
        '<section class="rel"><a class="allg" href="../">كل الأدلة والبحث</a></section>'
        f'{follow}{disclosure}</main>{footer}'
        + SHARE_JS + MARK + '</body></html>')
    write(f"{hs}/index.html", page)

# Remove pages of guides that no longer exist (only folders this script made).
slugs = {g["slug"] for g in guides} | set(HUBS)
for name in os.listdir(ROOT):
    p = os.path.join(ROOT, name, "index.html")
    if name not in slugs and os.path.isfile(p):
        with open(p, encoding="utf-8") as f:
            if MARK in f.read():
                shutil.rmtree(os.path.join(ROOT, name))

# Link each section on the main page to its own page (once).
def add_link(m):
    slug, body = m.group(1), m.group(4)
    if 'class="more"' in body:
        return m.group(0)
    link = f'<p class="more"><a href="{slug}/">صفحة الدليل كاملة ←</a></p>'
    return m.group(0).replace("</section>", link + "</section>")

# Only with --link-index (run by hand): the Action must not rewrite index.html,
# because the weekly task checks index.html right after it commits.
new_idx = SEC.sub(add_link, idx) if "--link-index" in sys.argv else idx
if new_idx != idx and ".more{" not in new_idx:
    new_idx = new_idx.replace("</style>", ".more{margin:10px 0 0;font-size:14px}.more a{color:var(--acc);font-weight:600;text-decoration:none}</style>", 1)
if new_idx != idx:
    if new_idx.count("<!DOCTYPE") != 1:
        sys.exit("build_guides: DOCTYPE check failed")
    write("index.html", new_idx)

urls = [(SITE, "weekly")] + [(f"{SITE}{hs}/", "weekly") for hs in HUBS] + [(f"{SITE}{g['slug']}/", "weekly") for g in guides]
write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n'
      '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
      + "".join(f"  <url><loc>{u}</loc><lastmod>{today}</lastmod><changefreq>{c}</changefreq></url>\n" for u, c in urls)
      + "</urlset>\n")
print(f"built {len(guides)} guide pages and {len(HUBS)} hub pages")
