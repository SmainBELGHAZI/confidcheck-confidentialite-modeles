"""Restitution (IHM) : console, JSON et page HTML autonome."""
from __future__ import annotations

import html
import json
import os

from .engine import ERROR, INFO, WARNING, Result

COLORS = {ERROR: "#c0392b", WARNING: "#d68910", INFO: "#2471a3"}


def to_dict(res: Result, ctx: dict) -> dict:
    return {"context": ctx, "status": res.status, "stats": res.stats, "validation": res.validation,
            "findings": [f.as_dict() for f in res.findings], "outputs": res.output_files}


def console(res: Result, ctx: dict) -> str:
    lines = [f"=== Contrôle de confidentialité : {ctx.get('new')} vs {', '.join(ctx.get('enriched', []))}",
             f"Delta XSD (vocabulaire p+1) : types={res.stats['xsd_delta_kinds']} "
             f"attributs={res.stats['xsd_delta_attrs']}",
             f"Diff : +{res.stats['added']} / -{res.stats['deleted']} / ~{res.stats['modified']}   "
             f"Annotations : {res.stats['annotations']} (reportées {res.stats['kept']}, "
             f"orphelines {res.stats['orphans']}, proposées {res.stats['propagated']})"]
    for f, v in res.validation.items():
        lines.append(f"  XSD {f} : {v}")
    for sev in (ERROR, WARNING, INFO):
        for f in res.findings:
            if f.severity == sev:
                lines.append(f"  [{sev:7}] {f.rule:16} {f.message}")
    for o in res.output_files:
        lines.append(f"  -> généré : {os.path.basename(o)}")
    lines.append(f"STATUT : {res.status}")
    return "\n".join(lines)


def to_html(res: Result, ctx: dict) -> str:
    e = html.escape
    rows = "".join(
        f"<tr><td><span class='b' style='background:{COLORS[f.severity]}'>{f.severity}</span></td>"
        f"<td><code>{e(f.rule)}</code></td><td>{e(f.message)}</td></tr>"
        for sev in (ERROR, WARNING, INFO) for f in res.findings if f.severity == sev)
    st = res.stats
    status_color = {"REJETÉ": COLORS[ERROR], "À REVOIR": COLORS[WARNING]}.get(res.status, "#1e8449")
    val = "".join(f"<li><code>{e(k)}</code> : {e(v)}</li>" for k, v in res.validation.items())
    outs = "".join(f"<li><code>{e(os.path.basename(o))}</code></li>" for o in res.output_files) or "<li>aucun</li>"
    return f"""<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">
<title>Rapport confidentialité – {e(ctx.get('new',''))}</title>
<style>body{{font-family:system-ui,sans-serif;max-width:1100px;margin:2em auto;color:#222}}
table{{border-collapse:collapse;width:100%}}td,th{{border-bottom:1px solid #ddd;padding:6px;text-align:left;vertical-align:top}}
.b{{color:#fff;border-radius:4px;padding:2px 6px;font-size:.8em}}.k{{display:inline-block;margin:0 1.5em .8em 0}}
.k b{{font-size:1.6em;display:block}}.s{{color:#fff;background:{status_color};padding:6px 12px;border-radius:6px}}</style>
</head><body>
<h1>Contrôle de confidentialité inter-enclaves</h1>
<p>Modèle itération n (niveau p+1) : <code>{e(', '.join(ctx.get('enriched', [])))}</code><br>
Modèle itération n+1 (niveau p) : <code>{e(ctx.get('new',''))}</code><br>
XSD p : <code>{e(ctx.get('xsd_p',''))}</code> — XSD p+1 : <code>{e(ctx.get('xsd_p1',''))}</code></p>
<p>Statut : <span class="s">{e(res.status)}</span></p>
<div><span class="k"><b>+{st['added']}</b>ajouts</span><span class="k"><b>-{st['deleted']}</b>suppressions</span>
<span class="k"><b>~{st['modified']}</b>modifications</span><span class="k"><b>{st['kept']}/{st['annotations']}</b>annotations reportées</span>
<span class="k"><b>{st['orphans']}</b>orphelines</span><span class="k"><b>{st['propagated']}</b>étiquettes proposées</span></div>
<h2>Vocabulaire de sécurité déduit des XSD (p+1 \\ p)</h2>
<p>Types : {e(', '.join(st['xsd_delta_kinds']) or '—')}<br>Attributs : {e(', '.join(st['xsd_delta_attrs']) or '—')}</p>
<h2>Validation</h2><ul>{val}</ul>
<h2>Constats</h2><table><tr><th>Gravité</th><th>Règle</th><th>Détail</th></tr>{rows}</table>
<h2>Fichiers générés (enclave p+1 uniquement)</h2><ul>{outs}</ul>
</body></html>"""


def write_all(res: Result, ctx: dict, out_dir: str, stem: str):
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, f"{stem}.report.json"), "w", encoding="utf-8") as fh:
        json.dump(to_dict(res, ctx), fh, ensure_ascii=False, indent=2)
    with open(os.path.join(out_dir, f"{stem}.report.html"), "w", encoding="utf-8") as fh:
        fh.write(to_html(res, ctx))
