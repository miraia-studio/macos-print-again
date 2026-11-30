"""The stylesheet of the website, style.css.

STYLESHEET is a fixed text, as described in the design's "Look": a light
grey page, a top row with the four-bar mark drawn only with CSS, and the
content in one card styled like a macOS window. The only colours are the
ones of the design's colour table (light and dark) and the three mark
colours #00A3D9, #D6247F and #F2C200, all as six-digit hex. pages.py
imports it and keeps the name ``pages.STYLESHEET``; it lives in a module
of its own so that pages.py stays under 500 lines. It holds no URL, no
url(), no @import and no @font-face, and loads nothing.

Font sizes follow the design's "Font sizes": h1 26px, h2 and the site name
21px, body 17px (h3 too, in bold), and 15px only for the quiet lines the
design names. No other size, also not on narrow screens.
"""
from __future__ import annotations

STYLESHEET = """\
:root {
  color-scheme: light dark;
  --page: #F3F5F7;
  --card: #FFFFFF;
  --text: #14181C;
  --quiet: #5B6670;
  --line: #D5DBE0;
  --accent: #0B6FA4;
  --on-accent: #FFFFFF;
  --bar: #E7EBEF;
}
@media (prefers-color-scheme: dark) {
  :root {
    --page: #0F1418;
    --card: #171D22;
    --text: #E8EDF1;
    --quiet: #9AA6B0;
    --line: #2B343C;
    --accent: #4DB3E6;
    --on-accent: #06202E;
    --bar: #1E252B;
  }
}
[hidden] { display: none !important; }
* { box-sizing: border-box; }
body {
  margin: 0;
  padding: 0 16px 48px;
  font-family: -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif;
  font-size: 17px;
  line-height: 1.5;
  color: var(--text);
  background: var(--page);
}
a { color: var(--accent); text-decoration: underline; }
a:focus-visible, summary:focus-visible, input:focus-visible {
  outline: 3px solid var(--accent);
  outline-offset: 3px;
  border-radius: 2px;
}
.top {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 4px 16px;
  max-width: 840px;
  margin: 0 auto;
  padding: 22px 0 18px;
}
.site-name {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  font-size: 21px;
  font-weight: 700;
  color: var(--text);
  text-decoration: none;
}
.mark {
  display: inline-block;
  width: 26px;
  height: 24px;
  background: linear-gradient(90deg,
    transparent 0 3%, #00A3D9 3% 22%,
    transparent 22% 28%, #D6247F 28% 47%,
    transparent 47% 53%, #F2C200 53% 72%,
    transparent 72% 78%, var(--text) 78% 97%,
    transparent 97% 100%);
}
.site-line { font-size: 15px; color: var(--quiet); }
.window {
  max-width: 840px;
  margin: 0 auto;
  background: var(--card);
  border: 1px solid var(--line);
  border-radius: 12px;
  box-shadow: 0 6px 20px var(--line);
  overflow: hidden;
}
.titlebar {
  display: flex;
  align-items: center;
  gap: 14px;
  height: 38px;
  padding: 0 14px;
  background: var(--bar);
  border-bottom: 1px solid var(--line);
}
.dots {
  flex: none;
  width: 12px;
  height: 12px;
  margin-right: 40px;
  border-radius: 50%;
  background: var(--line);
  box-shadow: 20px 0 0 var(--line), 40px 0 0 var(--line);
}
.window-title {
  overflow: hidden;
  font-size: 15px;
  color: var(--quiet);
  white-space: nowrap;
  text-overflow: ellipsis;
}
main { padding: 28px; }
main > :first-child { margin-top: 0; }
h1 { font-size: 26px; line-height: 1.25; margin: 8px 0 14px; }
h2 { font-size: 21px; line-height: 1.3; margin: 34px 0 10px; }
h3 { font-size: 17px; font-weight: 700; margin: 22px 0 8px; }
p { margin: 10px 0; }
ul { color: var(--quiet); padding-left: 22px; }
ul li { margin: 8px 0; }
nav { color: var(--quiet); margin-bottom: 6px; }
.crumb::before { content: "/"; margin: 0 8px; }
.hero { margin-bottom: 8px; }
.free { font-size: 21px; line-height: 1.35; font-weight: 700; color: var(--accent);
        border-left: 4px solid var(--accent); padding: 4px 0 4px 12px; margin: 0 0 16px; }
.search { margin-top: 18px; }
.search label { display: block; font-weight: 600; margin-bottom: 6px; }
.search input {
  width: 100%;
  min-height: 48px;
  padding: 8px 12px;
  font: inherit;
  color: var(--text);
  background: var(--card);
  border: 1px solid var(--line);
  border-radius: 8px;
}
.search-hint, .search-none { color: var(--quiet); }
.brand {
  margin: 0;
  border-bottom: 1px solid var(--line);
}
.brand:first-of-type { border-top: 1px solid var(--line); }
.brand > summary {
  padding: 12px 4px;
  color: var(--text);
}
.model-list {
  list-style: none;
  padding: 0 4px 12px;
  margin: 0;
  color: var(--text);
  column-width: 220px;
  column-count: 3;
  column-gap: 24px;
}
.model-list li { break-inside: avoid; margin: 4px 0; }
.download {
  display: inline-block;
  min-height: 48px;
  padding: 12px 26px;
  font-size: 17px;
  font-weight: 700;
  text-align: center;
  text-decoration: none;
  color: var(--on-accent);
  background: var(--accent);
  border-radius: 10px;
}
.download:hover { text-decoration: underline; }
.download:focus-visible {
  outline: 3px solid var(--text);
  outline-offset: 3px;
}
.build-link {
  color: var(--accent);
  text-decoration: underline;
  background: none;
  border: 0;
}
.familiar ul { color: var(--text); }
.familiar-source { display: block; color: var(--quiet); }
.familiar > p { color: var(--quiet); }
.card {
  margin: 22px 0;
  padding: 4px 20px 8px;
  background: var(--page);
  border: 1px solid var(--line);
  border-radius: 10px;
}
.card h2 { margin-top: 14px; }
.tested, .macos-support { font-size: 15px; color: var(--quiet); }
.note { color: var(--quiet); }
.tested-label { font-weight: 600; }
.get { margin: 24px 0 12px; }
.get p { margin: 8px 0; font-size: 15px; color: var(--quiet); }
.build-model { margin: 18px 0 8px; }
.steps { padding-left: 26px; }
.steps > li { margin: 18px 0; }
.steps > li > .step { font-weight: 600; }
.steps > li > ol { list-style-type: lower-alpha; }
.steps li { margin: 8px 0; }
.steps img { display: block; max-width: 100%; height: auto; margin: 10px 0; border-radius: 8px; }
details ol { list-style-type: decimal; }
details { margin: 14px 0; }
summary {
  cursor: pointer;
  padding: 6px 0;
  font-weight: 600;
  color: var(--accent);
}
summary:hover { text-decoration: underline; }
.sources {
  margin-top: 40px;
  padding-top: 8px;
  border-top: 1px solid var(--line);
  font-size: 15px;
  color: var(--quiet);
}
.sources h2 { margin: 12px 0 6px; }
.sources h3 { margin: 12px 0 2px; }
.sources p { margin: 2px 0; }
.development {
  padding: 8px 12px;
  font-weight: 700;
  color: var(--text);
  border: 2px solid var(--text);
  border-radius: 8px;
}
code, .path { font-family: ui-monospace, Menlo, Monaco, monospace; }
.tech ul, .paths + p { font-size: 15px; }
.path, .sha256 { word-break: break-all; }
@media (max-width: 600px) {
  body { padding: 0 0 32px; }
  .top { padding: 16px 16px 12px; }
  .window { border-left: 0; border-right: 0; border-radius: 0; }
  main { padding: 18px 16px; }
  .steps { padding-left: 22px; }
  .model-list { column-count: 1; }
  .download { display: block; width: 100%; }
}
"""
