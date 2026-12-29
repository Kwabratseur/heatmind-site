"""Builds the whole site into a folder: the front page in two languages, the HeatMind wiki and the documentation of moprecont.

    python build.py --wiki DIR --app DIR --game DIR [--out _site]

Every link inside the site is relative, so it works under any address and behind a proxy. A link to a page or heading that
does not exist stops the build."""
import argparse
import html
import json
import os
import re
import shutil
import urllib.request
from pathlib import Path

import nh3
from markdown_it import MarkdownIt
from mdit_py_plugins.anchors import anchors_plugin
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name
from pygments.util import ClassNotFound

from texts import T

HERE = Path(__file__).resolve().parent
SITE = json.loads((HERE / "site.json").read_text(encoding="utf-8"))
e = html.escape


# ------------------------------------------------------------------ documentation
def slug(text):
    """The name GitHub gives a heading."""
    return re.sub(r"[^\w\- ]", "", text.strip().lower()).replace(" ", "-")


def code(text, language, _attrs):
    try:
        return highlight(text, get_lexer_by_name(language), HtmlFormatter(nowrap=True))
    except ClassNotFound:
        return e(text)


MD = MarkdownIt("gfm-like", {"html": True, "highlight": code}).use(anchors_plugin, max_level=4, slug_func=slug)
TAGS = nh3.ALLOWED_TAGS | {"input"}
ATTRIBUTES = {**nh3.ALLOWED_ATTRIBUTES, "*": {"id", "class", "align"}, "img": {"src", "alt", "width", "height"}, "a": {"href", "title"}}


def render(text, link):
    """HTML of a page; ``link(address)`` gives what an address becomes on this site."""
    out = nh3.clean(MD.render(text), tags=TAGS, attributes=ATTRIBUTES, link_rel=None)
    out = re.sub(r'(<a [^>]*?href|<img [^>]*?src)="([^"]*)"', lambda m: f'{m[1]}="{e(link(html.unescape(m[2]), m[1][1] == "i"))}"', out)
    out = re.sub(r'<(h[1-4]) id="([^"]+)">(.*?)</\1>', lambda m: m[0] if "<a " in m[3] else f'<{m[1]} id="{m[2]}"><a class="anker" href="#{m[2]}">{m[3]}</a></{m[1]}>', out, flags=re.S)
    return out.replace("<table>", '<div class="tabel"><table>').replace("</table>", "</table></div>").replace("<img ", '<img loading="lazy" ')


def plain(body):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", body))).strip()


def shell(title, about, body, up="", lang="en", head="", script=""):
    return f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(about)}">
<link rel="icon" href="{up}cat.svg" type="image/svg+xml">
<link rel="stylesheet" href="{up}style.css">{head}
</head>
<body>
{body}
{script}</body>
</html>
"""


SEARCH = """<script>
{ const box = document.getElementById("zoek"), list = document.getElementById("vond"), menu = document.getElementById("menu"); let pages = null;
  if (matchMedia("(max-width:860px)").matches) menu.open = false;
  box.onfocus = async () => { pages = pages || await (await fetch("search.json")).json(); };
  box.oninput = async () => { await box.onfocus(); const words = box.value.toLowerCase().split(/\\s+/).filter(Boolean); menu.hidden = !!words.length;
    const found = !words.length ? [] : pages.map(p => { const at = p.x.toLowerCase(), name = p.t.toLowerCase(); return [words.every(w => at.includes(w) || name.includes(w)) ? words.reduce((n, w) => n + (name.includes(w) ? 50 : 0) + at.split(w).length, 0) : 0, p]; }).filter(r => r[0]).sort((a, b) => b[0] - a[0]).slice(0, 12);
    list.replaceChildren(...found.map(([, p]) => { const li = document.createElement("li"), a = document.createElement("a"), s = document.createElement("small"), i = Math.max(0, p.x.toLowerCase().indexOf(words[0]) - 40); a.href = p.u; a.textContent = p.t; s.textContent = "\\u2026" + p.x.slice(i, i + 110) + "\\u2026"; a.append(s); li.append(a); return li; }));
    if (words.length && !found.length) list.textContent = "Nothing found"; }; }
</script>
"""


def doc_page(title, nav, body, here):
    bar = "".join(f'<a href="../{u}"{" aria-current=page" if u.startswith(here) else ""}>{n}</a>' for u, n in (("wiki/index.html", "HeatMind"), ("moprecont/index.html", "moprecont")))
    return shell(f"{title} · {'HeatMind' if here == 'wiki' else 'moprecont'}", plain(body)[:150], f"""<header class="top"><b><a href="../index.html">Keep the cat warm</a></b>{bar}</header>
<div class="doc"><nav aria-label="Pages"><input id="zoek" type="search" placeholder="Search" aria-label="Search these pages"><ul id="vond" aria-live="polite"></ul><details id="menu" open><summary>All pages</summary>{nav}</details></nav>
<main>{body}</main></div>""", "../", script=SEARCH + (YOURS if "data-os" in body else ""))


def place(body, after, more):
    """``more`` behind the first ``after``. A page that no longer has that place stops the build."""
    found = re.search(after, body, re.S)
    if not found:
        raise SystemExit(f"the wiki changed: nothing looks like {after}")
    return body[:found.end()] + more + body[found.end():]


def section(out, here, pages, nav, link, extra=lambda name, body: body):
    """pages: {file name without .html: (title, markdown)}; ``extra(name, html)`` may add to a page"""
    folder = out / here
    folder.mkdir()
    index = []
    for name, (title, text) in pages.items():
        body = render(text, link)
        if not re.search(r"<h1[ >]", body):
            body = f"<h1>{e(title)}</h1>{body}"
        body = extra(name, body)
        menu = nav.replace(f'href="{name}.html"', f'href="{name}.html" aria-current="page"')
        (folder / f"{name}.html").write_text(doc_page(title, menu, body, here), encoding="utf-8")
        index.append({"t": title, "u": f"{name}.html", "x": plain(body)})
    (folder / "search.json").write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")


def wiki(out, source, got):
    files = {p.stem: p.read_text(encoding="utf-8") for p in sorted(source.glob("*.md")) if not p.stem.startswith("_")}
    site = f"https://github.com/{SITE['wiki_repo']}"

    def link(to, image):
        page, _, part = to.partition("#")
        page = page.removeprefix(site + "/wiki/")
        if page == "" or re.match(r"[a-z]+:", page):
            return to
        if image:
            return f"https://raw.githubusercontent.com/wiki/{SITE['wiki_repo']}/{page}"
        name = page.removesuffix(".md")
        return f"{'index' if name == 'Home' else name}.html{'#' + part if part else ''}" if name in files else f"{site}/wiki/{page}"

    def title(name, text):
        first = re.search(r"^# (.+)$", text, re.M)
        return plain(MD.renderInline(first[1])) if first else name.replace("-", " ")

    def downloads(name, body):
        """The app stands on the first page and on its own page: buttons under the title, and the packages for every system."""
        if name == "index":
            block = f'<section class="haal" id="download"><h2>{e(T["lab"]["en"])}</h2><p>{e(T["lab1"]["en"])}</p>{packages("en", got)}</section>'
            row = f'<div class="row"><a class="btn" href="#download">{e(T["getlab"]["en"])}</a><a class="btn soft" href="Setup-guide.html">{e(T["getha"]["en"])}</a></div>'
            return place(place(body, r"</h1>", row), r'(?=<h2 id="see-what-it-does")', block)
        if name == "HeatMind-Lab":
            row = f'<div class="row"><a class="btn" href="#install">{e(T["getlab"]["en"])}</a></div>'
            return place(place(body, r"</h1>", row), r'<h2 id="install">.*?</h2>', f'<section class="haal">{packages("en", got)}</section>')
        return body

    nav = render((source / "_Sidebar.md").read_text(encoding="utf-8"), link)
    section(out, "wiki", {"index" if n == "Home" else n: (title(n, t), t) for n, t in files.items()}, nav, link, downloads)


def engine(out, source):
    repo = SITE["app_repo"]
    texts = {"index": ("moprecont", source / "README.md")}
    texts |= {p.stem: (re.search(r"^# (.+)$", p.read_text(encoding="utf-8"), re.M)[1], p) for p in sorted((source / "docs").glob("*.md"))}
    known = {p.relative_to(source).as_posix(): name for name, (_, p) in texts.items()}

    def link(to, image):
        path, _, part = to.partition("#")
        if path == "" or re.match(r"[a-z]+:", path):
            return to
        path = path.removeprefix("./")
        if path in known:
            return f"{known[path]}.html{'#' + part if part else ''}"
        return f"https://raw.githubusercontent.com/{repo}/main/{path}" if image else f"https://github.com/{repo}/blob/main/{to}"

    readme = texts["index"][1].read_text(encoding="utf-8")
    parts = "".join(f'<li><a href="index.html#{slug(plain(MD.renderInline(h)))}">{plain(MD.renderInline(h))}</a></li>' for h in re.findall(r"^## (.+)$", re.sub(r"^```.*?^```", "", readme, flags=re.M | re.S), re.M))
    nav = "<ul>" + "".join(f'<li><a href="{n}.html">{e(t)}</a></li>' for n, (t, _) in texts.items()) + f"</ul><p><strong>On the first page</strong></p><ul>{parts}</ul>"
    section(out, "moprecont", {n: (t, p.read_text(encoding="utf-8")) for n, (t, p) in texts.items()}, nav, link)


# ------------------------------------------------------------------ the front page
def release():
    """The newest release with the app in it: (version, {ending: (address, MB)}, address of the page)."""
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "heatmind-site"}
    if os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    with urllib.request.urlopen(urllib.request.Request(f"https://api.github.com/repos/{SITE['app_repo']}/releases?per_page=20", headers=headers), timeout=30) as answer:
        found = json.load(answer)
    for one in found:                                                   # the packages arrive some time after the release itself
        files = {a["name"].rsplit(".", 1)[-1]: (a["browser_download_url"], round(a["size"] / 1e6)) for a in one["assets"]}
        if not one["draft"] and not one["prerelease"] and {"exe", "dmg", "rpm", "deb", "AppImage", "SHA256SUMS"} <= set(files):
            return one["tag_name"], files, one["html_url"]
    raise SystemExit("no release has all packages")


def packages(lang, got):
    """The app for every system, with the sums."""
    version, files, page = got

    def button(kind, name):
        return f'<a class="btn" href="{e(files[kind][0])}">{name}<small>{files[kind][1]} MB</small></a>'

    systems = "".join(f'<section data-os="{os_}"><h3>{name}</h3>{"".join(button(k, n) for k, n in kinds)}<p>{e(T[os_][lang])}</p></section>' for os_, name, kinds in (
        ("windows", "Windows", [("exe", "Installer")]), ("mac", "macOS", [("dmg", "Disk image")]),
        ("linux", "Linux", [("AppImage", "AppImage"), ("deb", "Debian, Ubuntu"), ("rpm", "Fedora")])))
    sums = T["sums"][lang].format(a=f'<a href="{e(files["SHA256SUMS"][0])}">', b="</a>", c=f'<a href="{e(page)}">', d="</a>", v=e(version.lstrip("v")))
    return f'<div class="os">{systems}</div><p class="note">{sums}</p>'


YOURS = """<script>
{ const ua = navigator.userAgent, mine = /Windows/.test(ua) ? "windows" : /Macintosh/.test(ua) && !navigator.maxTouchPoints ? "mac" : /Linux|X11/.test(ua) && !/Android/.test(ua) ? "linux" : null;
  for (const s of document.querySelectorAll("[data-os]")) if (s.dataset.os === mine) { s.className = "mine"; s.parentNode.prepend(s); } }
</script>
"""


def front(lang, book, got, play):
    t = {k: v[lang] for k, v in T.items() if lang in v}
    up, version = "" if lang == "en" else "../", got[0]
    cat = f'<div class="poes">{(HERE / "static" / "cat.svg").read_text(encoding="utf-8")}</div>'
    ready = SITE["game_in_download"]
    chapters = "".join(f'<li><b>{c["id"]}</b><div><h3>{e(c["title"][lang])}</h3><p>{e(c["about"][lang])}</p></div></li>' for c in book["chapters"])
    other = f'<a href="{"nl/index.html" if lang == "en" else "../index.html"}" lang="{"nl" if lang == "en" else "en"}">{t["other"]}</a>'
    start = f'<a class="btn" href="{up}play/index.html?lang={lang}">{t["play"]}</a>' if play else ""
    small = f'<p class="klein">{t["play1"]}</p>' if play else ""
    body = f"""<header class="top"><b>{t["title"]}</b><a href="{up}wiki/index.html">{t["docs"]}</a><a href="{up}moprecont/index.html">{t["engine"]}</a>{other}</header>
<main>
<section class="hero"><div><h1>{t["title"]}</h1><p>{t["hero"]}</p><p>{t["hero2"]}</p><div class="row">{start}<a class="btn{" soft" if play else ""}" href="#download">{t["get"]}</a><a class="btn soft" href="#chapters">{t["what"]}</a></div>{small}</div>
<div class="shot">{cat}<div class="zegt">{t["says"]}</div><img src="{up}img/{lang}-play.webp" width="1700" height="996" alt="{t["alt1"]}"></div></section>
<section class="band"><div class="two"><img src="{up}img/{lang}-battery.webp" width="1700" height="996" loading="lazy" alt="{t["alt2"]}"><div><h2>{t["learn"]}</h2><p>{t["learn1"]}</p><p>{t["learn2"]}</p></div></div></section>
<section class="band deep" id="chapters"><h2>{t["chapters"]}</h2><ol class="ch">{chapters}</ol></section>
<section class="band" id="download"><h2>{t["now" if ready else "soon"]}</h2><p>{t["now1" if ready else "soon1"].format(v=version.lstrip("v"))}</p>{packages(lang, got)}</section>
<section class="band"><h2>{t["more"]}</h2><div class="links"><p><a href="{up}wiki/index.html">HeatMind</a><br>{t["m1"]}</p><p><a href="{up}moprecont/index.html">moprecont</a><br>{t["m2"]}</p><p><a href="https://github.com/{SITE["game_repo"]}">heatmind-game</a><br>{t["m3"]}</p></div></section>
</main>
<footer><p>{t["foot"]}</p></footer>"""
    return shell(t["title"], t["about"], body, up, lang, script=YOURS)


# ------------------------------------------------------------------ all of it
def check(out):
    """Every link inside the site leads somewhere."""
    pages = {p: p.read_text(encoding="utf-8") for p in out.rglob("*.html") if p.parent.name != "play"}     # the game makes its links itself
    ids = {p: set(re.findall(r'\bid="([^"]+)"', text)) for p, text in pages.items()}
    wrong = []
    for page, text in pages.items():
        for to in re.findall(r'(?:href|src)="([^"]+)"', text):
            if re.match(r"[a-z]+:", to):
                continue
            path, _, part = html.unescape(to).partition("#")
            path = path.partition("?")[0]
            goal = (page.parent / path).resolve() if path else page
            if not goal.is_file() or (part and goal in ids and part not in ids[goal]):
                wrong.append(f"{page.relative_to(out)}: {to}")
    return sorted(set(wrong))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for name in ("wiki", "app", "game"):
        parser.add_argument(f"--{name}", type=Path, required=True, help=f"a checkout of the {name}")
    parser.add_argument("--play", type=Path, help="the game for the browser, as made by tools/build_web.py of the game")
    parser.add_argument("--out", type=Path, default=HERE / "_site")
    args = parser.parse_args()
    out = args.out.resolve()
    if out.exists():
        if not (out / ".nojekyll").exists():
            raise SystemExit(f"{out} is not a site made by this program")
        shutil.rmtree(out)
    shutil.copytree(HERE / "static", out)
    (out / ".nojekyll").touch()
    book, got = json.loads((args.game / "src" / "heatmind_game" / "data" / "missions.json").read_text(encoding="utf-8")), release()
    (out / "nl").mkdir()
    (out / "index.html").write_text(front("en", book, got, args.play), encoding="utf-8")
    (out / "nl" / "index.html").write_text(front("nl", book, got, args.play), encoding="utf-8")
    wiki(out, args.wiki, got)
    engine(out, args.app)
    if args.play:
        shutil.copytree(args.play, out / "play")
    wrong = check(out)
    print(f"{len(list(out.rglob('*.html')))} pages, downloads of {got[0]}")
    if wrong:
        raise SystemExit("links that lead nowhere:\n" + "\n".join(wrong))


if __name__ == "__main__":
    main()
