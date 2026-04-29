"""
Clone flowfest.co.uk into ./clone/ with rewritten local paths.
- Pulls HTML, then all referenced CSS/JS/images/fonts/video.
- Walks CSS files for url(...) refs and pulls those too.
- Walks JS files lightly for asset-looking URLs.
- Rewrites absolute URLs to ./assets/<host>/<path>.
"""
import os, re, sys, time, hashlib, urllib.parse as up
from html.parser import HTMLParser
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT  = os.path.join(ROOT, "clone")
ASSETS = os.path.join(OUT, "assets")
os.makedirs(ASSETS, exist_ok=True)

START_URL = "https://www.flowfest.co.uk/"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"

# Hosts we are willing to mirror. Anything else stays as an absolute URL.
ALLOWED_HOSTS = {
    "www.flowfest.co.uk",
    "flowfest.co.uk",
    "cdn.prod.website-files.com",
    "assets-global.website-files.com",
    "uploads-ssl.webflow.com",
    "d3e54v103j8qbb.cloudfront.net",
    "ajax.googleapis.com",
    "fonts.googleapis.com",
    "fonts.gstatic.com",
    "cdnjs.cloudflare.com",
    "unpkg.com",
    "cdn.jsdelivr.net",
    "slater.app",
}

downloaded = {}   # url -> local rel path under clone/
queue = []
seen = set()

def fetch(url, binary=True, retries=2):
    req = Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    last = None
    for _ in range(retries + 1):
        try:
            with urlopen(req, timeout=30) as r:
                data = r.read()
                ctype = r.headers.get("Content-Type", "")
                return data, ctype
        except (HTTPError, URLError, TimeoutError) as e:
            last = e
            time.sleep(0.6)
    raise last

def safe_path_for(url):
    """Map URL to a local path under clone/assets/<host>/<path>."""
    p = up.urlparse(url)
    host = p.netloc
    path = p.path
    if not path or path.endswith("/"):
        path += "index"
    # include query in filename so different variants don't collide
    if p.query:
        h = hashlib.md5(p.query.encode()).hexdigest()[:8]
        base, ext = os.path.splitext(path)
        path = f"{base}__{h}{ext}"
    rel = os.path.join("assets", host, path.lstrip("/"))
    rel = rel.replace("\\", "/")
    # ensure it has *some* extension; otherwise default to .bin for clarity
    return rel

def local_url_for(rel):
    # served as relative from index.html (which sits in clone/)
    return rel

def enqueue(url):
    if not url:
        return None
    url = url.strip().strip('"').strip("'")
    if url.startswith("data:") or url.startswith("javascript:") or url.startswith("mailto:") or url.startswith("tel:") or url.startswith("#"):
        return None
    # protocol-relative
    if url.startswith("//"):
        url = "https:" + url
    # relative -> absolute
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", url):
        url = up.urljoin(START_URL, url)
    p = up.urlparse(url)
    if p.scheme not in ("http", "https"):
        return None
    if p.netloc not in ALLOWED_HOSTS:
        return None
    # strip fragment
    url = up.urlunparse(p._replace(fragment=""))
    if url in seen:
        return downloaded.get(url)
    seen.add(url)
    queue.append(url)
    return None  # not yet downloaded

CSS_URL_RE = re.compile(r"url\(\s*([\"']?)([^\"')]+)\1\s*\)")
CSS_IMPORT_RE = re.compile(r"""@import\s+(?:url\()?\s*[\"']([^\"']+)[\"']\s*\)?""")

def rewrite_css(css_text, base_url, local_rel):
    """Rewrite url(...) and @import inside CSS, queueing referenced assets."""
    css_dir_local = os.path.dirname(local_rel)
    def rel_from_css(target_rel):
        return os.path.relpath(target_rel, css_dir_local).replace("\\", "/")

    def repl_url(m):
        quote, ref = m.group(1), m.group(2)
        absu = up.urljoin(base_url, ref)
        if absu.startswith("data:"):
            return m.group(0)
        p = up.urlparse(absu)
        if p.netloc not in ALLOWED_HOSTS:
            return m.group(0)
        rel = safe_path_for(absu)
        enqueue(absu)
        return f"url({quote}{rel_from_css(rel)}{quote})"

    def repl_import(m):
        ref = m.group(1)
        absu = up.urljoin(base_url, ref)
        p = up.urlparse(absu)
        if p.netloc not in ALLOWED_HOSTS:
            return m.group(0)
        rel = safe_path_for(absu)
        enqueue(absu)
        return f'@import "{rel_from_css(rel)}"'

    css_text = CSS_IMPORT_RE.sub(repl_import, css_text)
    css_text = CSS_URL_RE.sub(repl_url, css_text)
    return css_text

# Lightweight grep for asset-looking URLs in JS (Webflow ix2 sometimes embeds image URLs).
JS_ASSET_RE = re.compile(
    r"""(["'])(https?://[^"'\s)]+\.(?:png|jpg|jpeg|gif|svg|webp|avif|mp4|webm|mov|woff2?|ttf|otf|eot|json|txt|wasm))\1""",
    re.IGNORECASE,
)
def harvest_js(js_text):
    for m in JS_ASSET_RE.finditer(js_text):
        enqueue(m.group(2))

class HrefSrcParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.refs = []  # list of (attr_name, url)
        self.inline_styles = []  # CSS text inside <style>
        self.inline_style_attrs = []  # css text from style="..."
        self._in_style = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        # collect interesting URL-bearing attrs
        for attr in ("href", "src", "data-src", "poster", "data-poster"):
            if attr in a and a[attr]:
                self.refs.append((tag, attr, a[attr]))
        # srcset
        if "srcset" in a and a["srcset"]:
            for part in a["srcset"].split(","):
                u = part.strip().split(" ")[0]
                if u:
                    self.refs.append((tag, "srcset-item", u))
        # inline style
        if "style" in a and a["style"]:
            self.inline_style_attrs.append(a["style"])
        if tag.lower() == "style":
            self._in_style = True

    def handle_endtag(self, tag):
        if tag.lower() == "style":
            self._in_style = False

    def handle_data(self, data):
        if self._in_style and data.strip():
            self.inline_styles.append(data)

def write_bytes(rel, data):
    full = os.path.join(OUT, rel)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "wb") as f:
        f.write(data)

def write_text(rel, text):
    full = os.path.join(OUT, rel)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8", errors="ignore") as f:
        f.write(text)

# ---- Step 1: load and parse HTML ----
with open(os.path.join(OUT, "index.raw.html"), "rb") as f:
    html_bytes = f.read()
html = html_bytes.decode("utf-8", errors="ignore")

parser = HrefSrcParser()
parser.feed(html)

# Queue every URL the HTML references.
for tag, attr, url in parser.refs:
    enqueue(url)

# Inline <style> blocks may pull assets too. We'll rewrite these later when we
# have the local layout, but enqueue assets now.
for css in parser.inline_styles + parser.inline_style_attrs:
    for m in CSS_URL_RE.finditer(css):
        enqueue(up.urljoin(START_URL, m.group(2)))

print(f"[seed] {len(queue)} URLs queued from HTML")

# ---- Step 2: drain queue, recursively expanding via CSS/JS contents ----
processed = 0
while queue:
    url = queue.pop(0)
    if url in downloaded:
        continue
    rel = safe_path_for(url)
    try:
        data, ctype = fetch(url)
    except Exception as e:
        print(f"  [miss] {url}  ({e})")
        downloaded[url] = None
        continue

    is_css = "css" in ctype or url.split("?")[0].endswith(".css")
    is_js  = "javascript" in ctype or url.split("?")[0].endswith(".js")

    if is_css:
        try:
            text = data.decode("utf-8", errors="ignore")
        except Exception:
            text = data.decode("latin-1", errors="ignore")
        text = rewrite_css(text, url, rel)
        write_text(rel, text)
    elif is_js:
        try:
            text = data.decode("utf-8", errors="ignore")
        except Exception:
            text = data.decode("latin-1", errors="ignore")
        harvest_js(text)
        write_text(rel, text)
    else:
        write_bytes(rel, data)

    downloaded[url] = rel
    processed += 1
    if processed % 25 == 0:
        print(f"  [{processed}] downloaded; {len(queue)} queued; latest: {url}")

print(f"[done] downloaded {processed} assets, {sum(1 for v in downloaded.values() if v is None)} misses")

# ---- Step 3: rewrite the HTML so URLs point at the local copies ----
def rewrite_attr_url(raw):
    """Map an absolute or relative URL string to its local path if downloaded."""
    if not raw:
        return raw
    s = raw.strip()
    if s.startswith(("data:", "javascript:", "mailto:", "tel:", "#")):
        return raw
    absu = s
    if absu.startswith("//"):
        absu = "https:" + absu
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", absu):
        absu = up.urljoin(START_URL, absu)
    absu = up.urlunparse(up.urlparse(absu)._replace(fragment=""))
    rel = downloaded.get(absu)
    return rel if rel else raw

# Rewrite by regex on attributes — more forgiving than rebuilding the HTML.
ATTR_RE = re.compile(r'(?P<attr>\bhref|\bsrc|\bdata-src|\bposter|\bdata-poster)\s*=\s*"(?P<v>[^"]*)"', re.IGNORECASE)
def attr_repl(m):
    new = rewrite_attr_url(m.group("v"))
    return f'{m.group("attr")}="{new}"'
html2 = ATTR_RE.sub(attr_repl, html)

# srcset handling
SRCSET_RE = re.compile(r'\bsrcset\s*=\s*"([^"]*)"', re.IGNORECASE)
def srcset_repl(m):
    parts = []
    for item in m.group(1).split(","):
        item = item.strip()
        if not item: continue
        bits = item.split(None, 1)
        u = rewrite_attr_url(bits[0])
        parts.append(u + ((" " + bits[1]) if len(bits) > 1 else ""))
    return f'srcset="{", ".join(parts)}"'
html2 = SRCSET_RE.sub(srcset_repl, html2)

# inline style="background-image:url(...)" etc
def inline_style_repl(m):
    s = m.group(1)
    def url_repl(um):
        q, ref = um.group(1), um.group(2)
        new = rewrite_attr_url(ref)
        return f"url({q}{new}{q})"
    return f'style="{CSS_URL_RE.sub(url_repl, s)}"'
html2 = re.sub(r'style\s*=\s*"([^"]*)"', inline_style_repl, html2, flags=re.IGNORECASE)

# inline <style>...</style> blocks
def style_block_repl(m):
    inner = m.group(1)
    def url_repl(um):
        q, ref = um.group(1), um.group(2)
        new = rewrite_attr_url(ref)
        return f"url({q}{new}{q})"
    return f"<style>{CSS_URL_RE.sub(url_repl, inner)}</style>"
html2 = re.sub(r"<style[^>]*>(.*?)</style>", style_block_repl, html2, flags=re.DOTALL | re.IGNORECASE)

write_text("index.html", html2)

# Summary
print("\n--- summary ---")
print(f"HTML rewritten -> clone/index.html")
print(f"Assets         -> clone/assets/")
print(f"Total OK       : {sum(1 for v in downloaded.values() if v)}")
print(f"Total missed   : {sum(1 for v in downloaded.values() if v is None)}")
