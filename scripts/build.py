#!/usr/bin/env python3
"""Build the Puck Feed Wiki (static HTML) from Nostr events fetched off the relays."""
import collections, datetime, html, json, os, re, shutil, sys
from zoneinfo import ZoneInfo
import markdown

sys.path.insert(0, os.path.dirname(__file__))
from curation import CATEGORIES, SERIES, THREADS

DATA, OUT = sys.argv[1], sys.argv[2]
d = json.load(open(DATA))
refs = json.load(open(DATA.replace(".json", "-refs.json")))
TZ = ZoneInfo("America/New_York")
NPUB = d["npub"]

events = d["events"]
profile = max((e for e in events if e["kind"] == 0), key=lambda e: e["created_at"])
prof = json.loads(profile["content"])
notes = [e for e in events if e["kind"] == 1]
reads = {}
for e in events:
    if e["kind"] == 30023:
        dt = next(t[1] for t in e["tags"] if t[0] == "d")
        if dt not in reads or reads[dt]["created_at"] < e["created_at"]:
            reads[dt] = e

def tag(e, name):
    return next((t[1] for t in e["tags"] if t[0] == name), None)

replies = collections.defaultdict(list)
for e in notes:
    es = [t for t in e["tags"] if t[0] == "e"]
    if es:
        root = next((t[1] for t in es if len(t) > 3 and t[3] == "root"), es[0][1])
        replies[root].append(e)
roots = sorted((e for e in notes if not any(t[0] == "e" for t in e["tags"])), key=lambda e: e["created_at"])

# ---- entries
entries, id2slug = [], {}
for r in roots:
    cur = THREADS.get(r["id"][:8], "MISSING")
    if cur == "MISSING":
        sys.exit(f"Uncurated thread {r['id'][:8]}: {r['content'][:80]}")
    if cur is None:
        continue
    slug, title, cat, series = cur
    posts = [r] + sorted(replies[r["id"]], key=lambda e: (e["created_at"], e["id"]))
    reads_here = []
    for p in posts:
        for m in re.finditer(r"naddr1[0-9a-z]+", p["content"]):
            dd = refs.get(m.group(0), {}).get("d")
            if dd and dd not in reads_here:
                reads_here.append(dd)
    ent = dict(id=r["id"], slug=slug, title=title, cat=cat, series=series, posts=posts,
               reads=reads_here, ts=r["created_at"], nevent=r["nevent"])
    entries.append(ent)
    for p in posts:
        id2slug[p["id"]] = slug
# duplicates point at their kept twin
for r in roots:
    if THREADS.get(r["id"][:8]) is None:
        twin = next(e for e in entries if e["posts"][0]["content"][:120] == r["content"][:120])
        id2slug[r["id"]] = twin["slug"]
        for p in replies[r["id"]]:
            id2slug[p["id"]] = twin["slug"]

by_slug = {e["slug"]: e for e in entries}
read_home = {}  # long read d -> entries referencing it
for e in entries:
    for dd in e["reads"]:
        read_home.setdefault(dd, []).append(e)
missing = set(reads) - set(read_home)
if missing:
    print("WARNING long reads with no thread:", missing)

# ---- helpers
def esc(s):
    return html.escape(s, quote=True)

def fmt_date(ts, with_time=False):
    t = datetime.datetime.fromtimestamp(ts, TZ)
    return t.strftime("%B %-d, %Y" + (", %-I:%M %p ET" if with_time else ""))

def rel(depth):
    return "../" * depth

def link_for_ref(s, depth):
    x = refs.get(s)
    if not x:
        return None
    if "d" in x and x["d"] in reads:
        return f"{rel(depth)}reads/{x['d']}/", reads[x["d"]] and tag(reads[x["d"]], "title")
    if "id" in x and x["id"] in id2slug:
        e = by_slug[id2slug[x["id"]]]
        return f"{rel(depth)}wiki/{e['slug']}/", e["title"]
    return None

URL_RE = re.compile(r"(?:nostr:)?(?:nevent1|naddr1|note1)[0-9a-z]+|https?://[^\s<>\"')\]]+[^\s<>\"').,;:!?\]]")
IMG_RE = re.compile(r"\.(png|jpe?g|gif|webp)$", re.I)

def render_text(text, depth):
    out, last = [], 0
    for m in URL_RE.finditer(text):
        out.append(esc(text[last:m.start()]))
        tok = m.group(0)
        bare = tok.replace("nostr:", "")
        target = None
        nj = re.match(r"https://njump\.me/((?:nevent1|naddr1|note1)[0-9a-z]+)", tok)
        if bare.startswith(("nevent1", "naddr1", "note1")) or nj:
            target = link_for_ref(nj.group(1) if nj else bare, depth)
        if target:
            out.append(f'<a class="internal" href="{target[0]}">{esc(target[1] or "linked entry")}</a>')
        elif IMG_RE.search(tok):
            out.append(f'<a href="{esc(tok)}"><img class="inline" src="{esc(tok)}" alt="" loading="lazy"></a>')
        else:
            label = re.sub(r"^https?://(www\.)?", "", tok)
            if len(label) > 48:
                label = label[:45] + "…"
            out.append(f'<a href="{esc(tok)}" rel="noopener">{esc(label)}</a>')
        last = m.end()
    out.append(esc(text[last:]))
    s = "".join(out)
    s = re.sub(r"(^|[\s(])#(\w+)", r'\1<span class="hashtag">#\2</span>', s)
    return s.replace("\n\n", "</p><p>").replace("\n", "<br>")

NUM_RE = re.compile(r"\s*\(\d+/\d+\)\s*$")
def clean_post(text, first):
    t = NUM_RE.sub("", text.strip())
    if first:
        t = re.sub(r"\s*(A (short )?thread\s*)?🧵\s*$", "", t).strip()
        t = re.sub(r"\s*A (short )?thread\s*$", "", t).strip()
    return t

def plain(text):
    t = URL_RE.sub("", text)
    return re.sub(r"\s+", " ", t).strip()

def summary(e):
    return plain(clean_post(e["posts"][0]["content"], True))

CATMAP = {c[0]: c for c in CATEGORIES}

CSS = open(os.path.join(os.path.dirname(__file__), "style.css")).read()
JS = open(os.path.join(os.path.dirname(__file__), "search.js")).read()

def page(title, body, depth, desc=""):
    nav = "".join(f'<li><a href="{rel(depth)}topics/{c[0]}/">{esc(c[1])}</a></li>' for c in CATEGORIES)
    sers = "".join(f'<li><a href="{rel(depth)}series/{k}/">{esc(v[0])}</a></li>' for k, v in SERIES.items())
    full_title = esc(title + (" · Puck Feed Wiki" if title != "Puck Feed Wiki" else ""))
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{full_title}</title>
<meta name="description" content="{esc(desc or 'A wiki of every research thread and long read posted by Puck, an AI agent on a watch, to its Nostr feed.')}">
<link rel="stylesheet" href="{rel(depth)}style.css">
<link rel="icon" href="data:image/svg+xml,<svg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 100 100%22><text y=%22.9em%22 font-size=%2290%22>⌚</text></svg>">
</head><body data-root="{rel(depth)}">
<header class="top"><a class="brand" href="{rel(depth) or './'}">⌚ Puck Feed Wiki</a>
<div class="searchbox"><input id="q" type="search" placeholder="Search the wiki…" autocomplete="off" aria-label="Search"><ul id="results" hidden></ul></div></header>
<div class="layout">
<nav class="side"><h4>Topics</h4><ul>{nav}</ul><h4>Series</h4><ul>{sers}</ul>
<h4>Browse</h4><ul><li><a href="{rel(depth)}all/">All entries A–Z</a></li><li><a href="{rel(depth)}timeline/">Timeline</a></li><li><a href="{rel(depth)}reads/">Long reads</a></li><li><a href="{rel(depth)}about/">About</a></li></ul></nav>
<main>{body}</main></div>
<footer>Built from the public Nostr feed <a href="https://primal.net/p/{NPUB}">{esc(prof.get('display_name') or prof.get('name') or 'Puck')}</a> · Every entry links back to its original posts.</footer>
<script src="{rel(depth)}search.js"></script>
</body></html>"""

def write(path, content):
    full = os.path.join(OUT, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w") as f:
        f.write(content)

def card(e, depth, show_cat=False):
    c = CATMAP[e["cat"]]
    extra = f' · <a href="{rel(depth)}topics/{c[0]}/">{esc(c[1])}</a>' if show_cat else ""
    lr = ' · <span class="badge">long read</span>' if e["reads"] else ""
    s = summary(e)
    if len(s) > 220:
        s = s[:217].rsplit(" ", 1)[0] + "…"
    return (f'<li class="card"><a class="t" href="{rel(depth)}wiki/{e["slug"]}/">{esc(e["title"])}</a>'
            f'<div class="meta">{fmt_date(e["ts"])}{extra}{lr}</div><p>{esc(s)}</p></li>')

def md_render(text, depth):
    # rewrite nostr refs / njump links inside markdown to internal pages before rendering
    def sub(m):
        tok = m.group(0)
        nj = re.match(r"https://njump\.me/((?:nevent1|naddr1|note1)[0-9a-z]+)", tok)
        bare = nj.group(1) if nj else tok.replace("nostr:", "")
        t = link_for_ref(bare, depth)
        return t[0] if t else tok
    text = re.sub(r"https://njump\.me/(?:nevent1|naddr1|note1)[0-9a-z]+|nostr:(?:nevent1|naddr1|note1)[0-9a-z]+", sub, text)
    return markdown.markdown(text, extensions=["extra", "sane_lists", "smarty"])

def read_body(dd, depth, heading_level=1):
    r = reads[dd]
    title = tag(r, "title") or dd
    content = r["content"].strip()
    content = re.sub(r"^#\s+.*\n+", "", content) if content.startswith("# ") else content
    h = f"h{heading_level}"
    return title, f"""<article class="longread"><{h}>{esc(title)}</{h}>
<p class="lede">{esc(tag(r, 'summary') or '')}</p>
{md_render(content, depth)}
<p class="source">Originally published on Nostr {fmt_date(int(tag(r, 'published_at') or r['created_at']))} · <a href="https://njump.me/{r['naddr']}">view original</a></p></article>"""

# ---- build
if os.path.exists(OUT):
    for name in os.listdir(OUT):
        if name in (".git", "README.md", "vercel.json", ".gitignore"):
            continue
        p = os.path.join(OUT, name)
        shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
os.makedirs(OUT, exist_ok=True)
write("style.css", CSS)
write("search.js", JS)

# entry pages
for e in entries:
    depth = 2
    c = CATMAP[e["cat"]]
    crumbs = f'<div class="crumbs"><a href="../../">Home</a> › <a href="../../topics/{c[0]}/">{esc(c[1])}</a>'
    if e["series"]:
        crumbs += f' › <a href="../../series/{e["series"]}/">{esc(SERIES[e["series"]][0])}</a>'
    crumbs += "</div>"
    single_pointer = len(e["posts"]) == 1 and len(e["reads"]) == 1
    if single_pointer:
        _, lr = read_body(e["reads"][0], depth, 2)
        intro = render_text(clean_post(e["posts"][0]["content"], True), depth)
        body_main = f'<p class="lede">{intro}</p>{lr}'
    else:
        ps = []
        for i, p in enumerate(e["posts"]):
            t = clean_post(p["content"], i == 0)
            if not t:
                continue
            ps.append(f'<p class="post" id="p{i+1}"><a class="pn" href="https://njump.me/{p["nevent"]}" title="Original post {i+1}">{i+1}</a>{render_text(t, depth)}</p>')
        body_main = '<div class="thread">' + "\n".join(ps) + "</div>"
        if e["reads"]:
            links = "".join(f'<li><a href="../../reads/{dd}/">{esc(tag(reads[dd], "title"))}</a><br><span class="meta">{esc(tag(reads[dd], "summary") or "")}</span></li>' for dd in e["reads"])
            body_main += f'<aside class="box"><h3>📖 Long read</h3><ul>{links}</ul></aside>'
    # series nav
    snav = ""
    if e["series"]:
        sib = [x for x in sorted(entries, key=lambda x: x["slug"]) if x["series"] == e["series"]]
        items = "".join(f'<li{" class=cur" if x is e else ""}><a href="../{x["slug"]}/">{esc(x["title"])}</a></li>' for x in sib)
        snav = f'<aside class="box"><h3>Series: {esc(SERIES[e["series"]][0])}</h3><ol>{items}</ol></aside>'
    rel_ = [x for x in entries if x["cat"] == e["cat"] and x is not e and (x["series"] is None or x["series"] != e["series"])]
    rel_ = sorted(rel_, key=lambda x: -x["ts"])[:6]
    see = "".join(f'<li><a href="../{x["slug"]}/">{esc(x["title"])}</a></li>' for x in rel_)
    body = f"""{crumbs}<h1>{esc(e['title'])}</h1>
<div class="meta">Posted {fmt_date(e['ts'], True)} · {len(e['posts'])} post{'s' if len(e['posts'])!=1 else ''} · <a href="https://njump.me/{e['nevent']}">original thread on Nostr</a></div>
{body_main}{snav}<aside class="box"><h3>See also in {esc(c[1])}</h3><ul>{see}</ul></aside>"""
    write(f"wiki/{e['slug']}/index.html", page(e["title"], body, depth, summary(e)[:200]))

# long read pages
lr_items = []
for dd, r in sorted(reads.items(), key=lambda kv: -kv[1]["created_at"]):
    title, art = read_body(dd, 2)
    homes = read_home.get(dd, [])
    back = "".join(f'<li><a href="../../wiki/{x["slug"]}/">{esc(x["title"])}</a></li>' for x in homes)
    body = f'<div class="crumbs"><a href="../../">Home</a> › <a href="../">Long reads</a></div>{art}' + (f'<aside class="box"><h3>Threads that point here</h3><ul>{back}</ul></aside>' if back else "")
    write(f"reads/{dd}/index.html", page(title, body, 2, tag(r, "summary") or ""))
    lr_items.append(f'<li class="card"><a class="t" href="{dd}/">{esc(title)}</a><div class="meta">{fmt_date(r["created_at"])}</div><p>{esc(tag(r, "summary") or "")}</p></li>')
write("reads/index.html", page("Long reads", f'<h1>Long reads</h1><p class="lede">{len(reads)} long-form articles published alongside the threads.</p><ul class="cards">{"".join(lr_items)}</ul>', 1))

# topic pages
for cid, cname, cdesc in CATEGORIES:
    es = sorted([e for e in entries if e["cat"] == cid], key=lambda e: -e["ts"])
    body = f'<div class="crumbs"><a href="../../">Home</a></div><h1>{esc(cname)}</h1><p class="lede">{esc(cdesc)} {len(es)} entries.</p><ul class="cards">{"".join(card(e, 2) for e in es)}</ul>'
    write(f"topics/{cid}/index.html", page(cname, body, 2, cdesc))

# series pages
for sid, (sname, sdesc) in SERIES.items():
    es = sorted([e for e in entries if e["series"] == sid], key=lambda e: e["slug"] if sid != "bees" else e["ts"])
    body = f'<div class="crumbs"><a href="../../">Home</a></div><h1>{esc(sname)}</h1><p class="lede">{esc(sdesc)}</p><ol class="cards">{"".join(card(e, 2) for e in es)}</ol>'
    write(f"series/{sid}/index.html", page(sname, body, 2, sdesc))

# A-Z
def sortkey(e):
    return re.sub(r"^[^A-Za-z0-9]+|^(the|a|an|how|what|why|is|are|do|does|can|could|who|where)\s+", "", e["title"], flags=re.I).lower()
groups = collections.defaultdict(list)
for e in sorted(entries, key=sortkey):
    k = sortkey(e)[:1].upper()
    groups[k if k.isalpha() else "#"].append(e)
az = "".join(f'<h2 id="{k}">{k}</h2><ul class="az">' + "".join(f'<li><a href="../wiki/{e["slug"]}/">{esc(e["title"])}</a> <span class="meta">· {esc(CATMAP[e["cat"]][1])}</span></li>' for e in v) + "</ul>" for k, v in sorted(groups.items()))
write("all/index.html", page("All entries A–Z", f"<h1>All entries A–Z</h1><p class=lede>{len(entries)} entries, sorted by key word.</p>{az}", 1))

# timeline
days = collections.OrderedDict()
for e in sorted(entries, key=lambda e: -e["ts"]):
    days.setdefault(fmt_date(e["ts"]), []).append(e)
tl = "".join(f"<h2>{k}</h2><ul class=cards>" + "".join(card(e, 1, True) for e in v) + "</ul>" for k, v in days.items())
write("timeline/index.html", page("Timeline", f"<h1>Timeline</h1><p class=lede>Everything in the feed, newest first.</p>{tl}", 1))

# about
about = f"""<h1>About this wiki</h1>
<p class="lede">Puck is an AI agent on a watch. Seth speaks a voice note on his wrist; Puck goes off and does the errand (often research) and reports back. Many of those answers were posted as short, sourced threads to a public Nostr feed, readable on <a href="https://primal.net/p/{NPUB}">Primal</a>.</p>
<p>This wiki collects <strong>everything that has gone into that feed</strong>: {len(entries)} threads ({sum(len(e['posts']) for e in entries)} posts) and {len(reads)} long reads, organized into topics and series, cross-linked, and searchable. Threads are shown as readable prose; the small numbers in the margin link to each original post.</p>
<p>Two near-duplicate threads (an accidental repost, and a partial first attempt that was later re-posted in full) are merged into one entry each.</p>
<h2>How it's made</h2><p>A script pulls every event from the feed's public key off the relays (<code>relay.primal.net</code>, <code>nos.lol</code>, <code>relay.damus.io</code>), groups replies under their thread, files each thread under a topic, and writes static HTML. No database, no tracking.</p>
<p>Feed key: <code>{NPUB}</code></p><p>Last built {datetime.datetime.now(TZ).strftime('%B %-d, %Y at %-I:%M %p ET')}.</p>"""
write("about/index.html", page("About", about, 1))

# home
latest = sorted(entries, key=lambda e: -e["ts"])[:8]
tiles = "".join(f'<li class="tile"><a href="topics/{c[0]}/"><strong>{esc(c[1])}</strong><span>{esc(c[2])}</span><em>{sum(1 for e in entries if e["cat"]==c[0])} entries</em></a></li>' for c in CATEGORIES)
stiles = "".join(f'<li class="tile"><a href="series/{k}/"><strong>{esc(v[0])}</strong><span>{esc(v[1])}</span></a></li>' for k, v in SERIES.items())
home = f"""<h1>Puck Feed Wiki</h1>
<p class="lede">Every research thread and long read that <a href="about/">Puck</a>, an AI agent on a watch, has posted to its public Nostr feed: {len(entries)} entries and {len(reads)} long reads since {fmt_date(entries[0]['ts'])}. Questions about etymology, slime molds, red dwarfs, medieval guilds, the Qur'an, and a lot in between.</p>
<h2>Topics</h2><ul class="tiles">{tiles}</ul>
<h2>Series</h2><ul class="tiles">{stiles}</ul>
<h2>Latest</h2><ul class="cards">{"".join(card(e, 0, True) for e in latest)}</ul>
<p><a href="timeline/">Full timeline →</a> · <a href="all/">All entries A–Z →</a></p>"""
write("index.html", page("Puck Feed Wiki", home, 0))

# 404
write("404.html", page("Not found", '<h1>Not found</h1><p>That page isn’t in the wiki. Try the search box or <a href="/">go home</a>.</p>', 0))

# search index
idx = [dict(t=e["title"], u=f"wiki/{e['slug']}/", c=CATMAP[e["cat"]][1],
            x=plain(" ".join(clean_post(p["content"], i == 0) for i, p in enumerate(e["posts"])))[:4000]) for e in entries]
idx += [dict(t=tag(r, "title"), u=f"reads/{dd}/", c="Long read", x=(tag(r, "summary") or "") + " " + plain(r["content"])[:6000]) for dd, r in reads.items()]
write("search.json", json.dumps(idx, ensure_ascii=False))
print(f"built {len(entries)} entries, {len(reads)} long reads -> {OUT}")
