"""HTML report of the manual company-website pilot."""

import json
from html import escape

_STYLE = (
    "body{font:15px system-ui;margin:32px;color:#24332c;background:#faf9f6}"
    "table{border-collapse:collapse;width:100%;background:white}"
    "td,th{text-align:left;padding:14px;vertical-align:top;border-bottom:1px solid #ddd}"
    "a{color:#176e64}small{color:#666}pre{white-space:pre-wrap;max-width:500px}"
    "img{vertical-align:middle}details{margin-top:8px}"
)
_INTRO = (
    "<h1>Company website pilot · 100 companies</h1><p>Deterministic rules, exact registration-number "
    "evidence. Unverified results are not published to company profiles. Phone labels and original "
    "evidence are retained in results.json.</p>"
)
_HEAD = (
    "<table><thead><tr><th>Company</th><th>Status</th><th>Website and evidence</th>"
    "<th>Public business contacts</th></tr></thead><tbody>"
)


def _evidence(summary, source_url, excerpt):
    return (
        f'<details><summary>{summary}</summary><a href="{escape(source_url, quote=True)}">Source</a>'
        f"<pre>{escape(excerpt)}</pre></details>"
    )


def report_html(summary, results):
    rows = []
    for r in results:
        sites = r["websites"]
        websites = "".join(
            f'<a href="{escape(w["url"], quote=True)}">{escape(w["url"])}</a>' for w in sites
        )
        evidence = "".join(
            _evidence("Matching evidence", w["evidence"]["source_url"], w["evidence"]["excerpt"])
            for w in sites
        )
        icons = "".join(
            f'<img width="24" height="24" src="{escape(w["favicon"]["path"], quote=True)}" alt="">'
            for w in sites
            if w.get("favicon")
        )
        phones = "".join(
            _evidence(escape(p["number"] + " · " + p["label"]), p["source_url"], p["evidence"])
            for p in r["phones"]
        )
        company = f"{icons} <strong>{escape(r['name'])}</strong><br><small>{r['registration_number']}</small>"
        rows.append(
            f"<tr><td>{company}</td><td>{r['status']}</td><td>{websites}{evidence}</td><td>{phones}</td></tr>"
        )
    return (
        '<!doctype html><meta charset="utf-8"><title>Salikums company web pilot</title>'
        f"<style>{_STYLE}</style>{_INTRO}<p>{escape(json.dumps(summary, ensure_ascii=False))}</p>"
        f"{_HEAD}{''.join(rows)}</tbody></table>"
    )
