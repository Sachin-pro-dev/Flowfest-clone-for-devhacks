"""
Convert clone/index.html into a working Next.js (App Router) app under nextjs/.

Strategy:
  - Move clone/assets -> nextjs/public/assets
  - Extract head metadata, body attrs, body innerHTML, and every <script>
  - Generate app/layout.js (html+head+body wrapper) and app/page.js (body content)
  - Inject scripts via next/script in original order
"""
import os, re, shutil, json, html as ihtml
import urllib.parse as up

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC  = os.path.join(ROOT, "clone")
DST  = os.path.join(ROOT, "nextjs")
PUB  = os.path.join(DST, "public")
APP  = os.path.join(DST, "app")

os.makedirs(APP, exist_ok=True)
os.makedirs(PUB, exist_ok=True)

# 1. Copy assets ---------------------------------------------------------
src_assets = os.path.join(SRC, "assets")
dst_assets = os.path.join(PUB, "assets")
if os.path.exists(dst_assets):
    shutil.rmtree(dst_assets)
shutil.copytree(src_assets, dst_assets)
print(f"[assets] copied {sum(len(fs) for _,_,fs in os.walk(dst_assets))} files into public/assets")

# 2. Read source HTML ----------------------------------------------------
with open(os.path.join(SRC, "index.html"), "r", encoding="utf-8", errors="ignore") as f:
    html = f.read()

# Make every relative asset reference absolute from site root.
# clone uses "assets/..." -> nextjs needs "/assets/..."
def absolutize(s):
    s = re.sub(r'(href|src|data-src|poster)="assets/', r'\1="/assets/', s)
    s = re.sub(r"(href|src|data-src|poster)='assets/", r"\1='/assets/", s)
    # srcset items
    def srcset_repl(m):
        items = []
        for it in m.group(1).split(","):
            it = it.strip()
            if it.startswith("assets/"):
                it = "/" + it
            items.append(it)
        return f'srcset="{", ".join(items)}"'
    s = re.sub(r'srcset="([^"]*)"', srcset_repl, s)
    # inline style url(assets/...)
    s = re.sub(r'url\((["\']?)assets/', r'url(\1/assets/', s)
    return s
html = absolutize(html)

# 3. Slice document --------------------------------------------------------
m = re.search(r"<html\b([^>]*)>", html, flags=re.IGNORECASE)
html_attrs = m.group(1) if m else ""
m = re.search(r"<head\b[^>]*>(.*?)</head>", html, flags=re.IGNORECASE | re.DOTALL)
head_inner = m.group(1) if m else ""
m = re.search(r"<body\b([^>]*)>(.*)</body>", html, flags=re.IGNORECASE | re.DOTALL)
body_attrs = m.group(1) if m else ""
body_inner = m.group(2) if m else ""

# 4. Pull metadata from <head> --------------------------------------------
def pluck(pattern, src, flags=re.IGNORECASE):
    return re.findall(pattern, src, flags=flags)

title_match = re.search(r"<title>(.*?)</title>", head_inner, flags=re.IGNORECASE | re.DOTALL)
page_title = ihtml.unescape(title_match.group(1).strip()) if title_match else "FlowFest 2025"

def meta_value(prop_attr, prop_val):
    pat = rf'<meta[^>]*{prop_attr}=["\']{re.escape(prop_val)}["\'][^>]*>'
    found = re.search(pat, head_inner, flags=re.IGNORECASE)
    if not found: return None
    cm = re.search(r'content=["\']([^"\']*)["\']', found.group(0), flags=re.IGNORECASE)
    return ihtml.unescape(cm.group(1)) if cm else None

description = meta_value("name", "description") or ""
og_title    = meta_value("property", "og:title") or page_title
og_desc     = meta_value("property", "og:description") or description
og_image    = meta_value("property", "og:image") or ""
tw_title    = meta_value("property", "twitter:title") or page_title
tw_desc     = meta_value("property", "twitter:description") or description
tw_image    = meta_value("property", "twitter:image") or og_image

# Stylesheets in head
stylesheets = []
for m in re.finditer(r'<link\b[^>]*\brel=["\']?stylesheet["\']?[^>]*>', head_inner, flags=re.IGNORECASE):
    href = re.search(r'href=["\']([^"\']+)["\']', m.group(0))
    if href:
        stylesheets.append(href.group(1))

# Favicons
icons = {"icon": None, "apple": None}
m = re.search(r'<link\b[^>]*\brel=["\']?(?:shortcut\s+)?icon["\']?[^>]*>', head_inner, flags=re.IGNORECASE)
if m:
    href = re.search(r'href=["\']([^"\']+)["\']', m.group(0))
    if href: icons["icon"] = href.group(1)
m = re.search(r'<link\b[^>]*\brel=["\']apple-touch-icon["\'][^>]*>', head_inner, flags=re.IGNORECASE)
if m:
    href = re.search(r'href=["\']([^"\']+)["\']', m.group(0))
    if href: icons["apple"] = href.group(1)

# Inline scripts in head
head_inline_scripts = []
for m in re.finditer(r'<script(?![^>]*\bsrc=)([^>]*)>(.*?)</script>', head_inner, flags=re.IGNORECASE | re.DOTALL):
    head_inline_scripts.append((m.group(1).strip(), m.group(2)))

# 5. Pull scripts from <body> --------------------------------------------
body_scripts = []  # ordered list of dicts {kind: 'inline'|'src', code/src, attrs}
def collect_scripts(m):
    tag = m.group(0)
    src_m = re.search(r'\bsrc=["\']([^"\']+)["\']', tag, flags=re.IGNORECASE)
    if src_m:
        body_scripts.append({"kind": "src", "src": src_m.group(1), "raw": tag})
    else:
        inner = re.search(r'<script[^>]*>(.*?)</script>', tag, flags=re.IGNORECASE | re.DOTALL)
        body_scripts.append({"kind": "inline", "code": inner.group(1) if inner else "", "raw": tag})
    return ""  # remove from body
body_inner_clean = re.sub(r'<script\b[^>]*>.*?</script>', collect_scripts, body_inner, flags=re.IGNORECASE | re.DOTALL)

print(f"[parse] title={page_title!r}")
print(f"[parse] {len(stylesheets)} stylesheet(s), {len(head_inline_scripts)} head inline script(s)")
print(f"[parse] {len(body_scripts)} body script(s)")

# 6. Generate Next.js files ----------------------------------------------
def js_str(s):
    """Encode as a JavaScript string literal."""
    return json.dumps(s, ensure_ascii=False)

# layout.js — html/body wrapper, metadata, stylesheets, head inline scripts as next/script
def parse_attrs(attr_str):
    out = {}
    for m in re.finditer(r'([\w:-]+)\s*=\s*"([^"]*)"', attr_str):
        out[m.group(1)] = m.group(2)
    for m in re.finditer(r"([\w:-]+)\s*=\s*'([^']*)'", attr_str):
        out.setdefault(m.group(1), m.group(2))
    return out

html_attr_dict = parse_attrs(html_attrs)
body_attr_dict = parse_attrs(body_attrs)

def react_attrs(d, exclude=()):
    """Render a dict as JSX prop list (string)."""
    parts = []
    rename = {"class": "className", "for": "htmlFor"}
    for k, v in d.items():
        if k in exclude: continue
        rk = rename.get(k, k)
        parts.append(f"{rk}={js_str(v)}")
    return " ".join(parts)

html_attrs_jsx = react_attrs(html_attr_dict)
body_attrs_jsx = react_attrs(body_attr_dict)

stylesheets_jsx = "\n        ".join(
    f'<link rel="stylesheet" href={js_str(h)} />' for h in stylesheets
)
icons_jsx = ""
if icons["icon"]:
    icons_jsx += f'\n        <link rel="shortcut icon" type="image/x-icon" href={js_str(icons["icon"])} />'
if icons["apple"]:
    icons_jsx += f'\n        <link rel="apple-touch-icon" href={js_str(icons["apple"])} />'

# Head inline scripts -> next/script with id
head_script_jsx = []
for i, (attrs, code) in enumerate(head_inline_scripts):
    sid = f"head-inline-{i}"
    # strategy: beforeInteractive runs before page becomes interactive
    head_script_jsx.append(
        f'<Script id={js_str(sid)} strategy="beforeInteractive" dangerouslySetInnerHTML={{ {{ __html: {js_str(code)} }} }} />'
    )
# (We'll attach beforeInteractive scripts inside <head> via Next.js; per docs they belong in layout.)
head_scripts_block = "\n        ".join(head_script_jsx)

# Body scripts -> next/script with afterInteractive (preserves declaration order)
body_script_jsx = []
for i, s in enumerate(body_scripts):
    if s["kind"] == "src":
        body_script_jsx.append(
            f'<Script src={js_str(s["src"])} strategy="afterInteractive" />'
        )
    else:
        sid = f"body-inline-{i}"
        body_script_jsx.append(
            f'<Script id={js_str(sid)} strategy="afterInteractive" dangerouslySetInnerHTML={{ {{ __html: {js_str(s["code"])} }} }} />'
        )
body_scripts_block = "\n      ".join(body_script_jsx)

# Body innerHTML payload — render via dangerouslySetInnerHTML so JSX doesn't try to parse it
body_html_literal = js_str(body_inner_clean)

layout_js = f"""import Script from "next/script";

export const metadata = {{
  title: {js_str(page_title)},
  description: {js_str(description)},
  openGraph: {{
    title: {js_str(og_title)},
    description: {js_str(og_desc)},
    images: [{js_str(og_image)}],
    type: "website",
  }},
  twitter: {{
    card: "summary_large_image",
    title: {js_str(tw_title)},
    description: {js_str(tw_desc)},
    images: [{js_str(tw_image)}],
  }},
}};

export default function RootLayout({{ children }}) {{
  return (
    <html {html_attrs_jsx}>
      <head>
        {stylesheets_jsx}{icons_jsx}
        {head_scripts_block}
      </head>
      <body {body_attrs_jsx}>
        {{children}}
      </body>
    </html>
  );
}}
"""

page_js = f"""import Script from "next/script";

export default function Home() {{
  return (
    <>
      <div dangerouslySetInnerHTML={{ {{ __html: {body_html_literal} }} }} />
      {body_scripts_block}
    </>
  );
}}
"""

# 7. Project scaffolding -------------------------------------------------
package_json = {
    "name": "flowfest-clone",
    "version": "0.1.0",
    "private": True,
    "scripts": {
        "dev": "next dev",
        "build": "next build",
        "start": "next start",
    },
    "dependencies": {
        "next": "15.1.0",
        "react": "19.0.0",
        "react-dom": "19.0.0",
    },
}

next_config = """/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: false,
  // The Webflow runtime touches the DOM in ways React doesn't model;
  // strict-mode double-invocation can confuse its init. Disabled for safety.
};
module.exports = nextConfig;
"""

jsconfig = {"compilerOptions": {"baseUrl": "."}}

# write files
def w(p, s):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(s)

w(os.path.join(DST, "package.json"), json.dumps(package_json, indent=2))
w(os.path.join(DST, "next.config.js"), next_config)
w(os.path.join(DST, "jsconfig.json"), json.dumps(jsconfig, indent=2))
w(os.path.join(DST, ".gitignore"), "node_modules\n.next\nout\n.DS_Store\n")
w(os.path.join(APP, "layout.js"), layout_js)
w(os.path.join(APP, "page.js"), page_js)

print(f"[write] nextjs/ scaffolded")
print(f"        package.json, next.config.js, jsconfig.json, app/layout.js, app/page.js")
print(f"\nNext: cd nextjs && npm install && npm run dev")
