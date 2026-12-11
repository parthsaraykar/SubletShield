import base64
import pathlib
import re
import sys

import markdown

src, out, fig = sys.argv[1], sys.argv[2], sys.argv[3]
t = pathlib.Path(src).read_text()
meta = {}
if t.startswith("---"):
    _, fm, t = t.split("---", 2)
    for line in fm.strip().splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip().strip('"')

LIST = re.compile(r"^\s*(?:[-*]|\d+\.)\s")
out_lines: list[str] = []
for ln in t.split("\n"):
    m = re.match(r"^( +)([-*]|\d+\.)\s", ln)
    if m and len(m.group(1)) < 4:  # nested list items indented by 2 -> 4 spaces (Python-Markdown)
        ln = "    " + ln.lstrip()
    if LIST.match(ln) and out_lines and out_lines[-1].strip() and not LIST.match(out_lines[-1]):
        out_lines.append("")  # a list must be preceded by a blank line
    out_lines.append(ln)
t = "\n".join(out_lines)

body = markdown.markdown(t, extensions=["tables", "fenced_code", "sane_lists"])
img = base64.b64encode(pathlib.Path(fig).read_bytes()).decode()
figure = (f'<figure><img src="data:image/png;base64,{img}"/><figcaption>Figure 1. System and deployment '
          f"architecture (free tier). Full diagrams: architecture/diagrams.md.</figcaption></figure>")
body = re.sub(r"(<h2>3\. Multi-agent architecture</h2>)", figure + r"\1", body, count=1)
if len(sys.argv) > 4:  # optional product screenshot figure, placed at the end of section 2
    shot = base64.b64encode(pathlib.Path(sys.argv[4]).read_bytes()).decode()
    fig1 = (f'<figure class="wide"><img src="data:image/png;base64,{shot}"/><figcaption>Figure 2. The redesigned '
            "interface (Pearl Glass): a demonstration report (desktop) and the investigation workspace (phone). "
            "Real screenshots of the application.</figcaption></figure>")
    body = re.sub(r"(<h2>9\. Evaluation</h2>)", fig1 + r"\1", body, count=1)
css = """
body { font-family: 'Helvetica Neue', Helvetica, Arial, sans-serif; font-size: 9.3pt; line-height: 1.28; color: #111; }
h1 { font-size: 17pt; margin: 0 0 2pt; } h2 { font-size: 11pt; margin: 7pt 0 2pt; border-bottom: 1px solid #ccc; }
h3 { font-size: 10pt; margin: 6pt 0 2pt; } p { margin: 3pt 0; } ul, ol { margin: 2pt 0 2pt 16pt; padding: 0; }
li { margin: 1pt 0; } li ul { margin-top: 0; }
table { border-collapse: collapse; width: 100%; font-size: 8.2pt; margin: 4pt 0; page-break-inside: avoid; }
th, td { border: 1px solid #bbb; padding: 2pt 4pt; vertical-align: top; } th { background: #f0f0f0; }
code { font-size: 8.2pt; background: #f5f5f5; padding: 0 2px; }
figure { margin: 6pt auto; text-align: center; page-break-inside: avoid; } figure img { width: 50%; } figure.wide img { width: 58%; }
figcaption { font-size: 8pt; color: #444; } .sub { color: #444; font-size: 9.5pt; margin-bottom: 6pt; }
blockquote { margin: 4pt 0; padding: 3pt 8pt; border-left: 3px solid #999; color: #333; background: #fafafa; }
h2 { page-break-after: avoid; }
"""
sub = " · ".join(v for k, v in meta.items() if k in ("subtitle", "author", "date") and v)
if sub:
    body = body.replace("</h1>", f"</h1><div class='sub'>{sub}</div>", 1)
html = (f"<html><head><meta charset='utf-8'><title>{meta.get('title', 'SubletShield')}</title><style>{css}</style>"
        f"</head><body>{body}</body></html>")
pathlib.Path(out).write_text(html)
