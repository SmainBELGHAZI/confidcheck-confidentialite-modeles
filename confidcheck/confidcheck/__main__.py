"""Ligne de commande.

Exemple :
  python -m confidcheck --xsd-p examples/mbca/level_p.xsd --xsd-p1 examples/mbca/level_p1.xsd \\
      --enriched examples/mbca/model_v1_p1.xml --new examples/mbca/model_v2_add.xml --out out/
Code retour : 0 = cohérent, 1 = à revoir (warnings), 2 = rejeté (erreurs).
"""
from __future__ import annotations

import argparse
import os
import sys

from .engine import ConfidentialityChecker
from .report import console, write_all


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="confidcheck", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--xsd-p", required=True, help="métamodèle de l'enclave p (conception)")
    ap.add_argument("--xsd-p1", required=True, help="métamodèle de l'enclave p+1 (sécurité)")
    ap.add_argument("--enriched", required=True, nargs="+",
                    help="modèle itération n de niveau p+1 (fichier enrichi, ou modèle p + overlay)")
    ap.add_argument("--new", required=True, help="modèle itération n+1 de niveau p")
    ap.add_argument("--out", help="dossier de sortie (modèle p+1 régénéré + rapports)")
    ap.add_argument("--marker", default="AssetConfidential", help="type/attribut signalant un actif confidentiel")
    ap.add_argument("--depth", type=int, default=2, help="profondeur de propagation des étiquettes")
    a = ap.parse_args(argv)

    chk = ConfidentialityChecker(a.xsd_p, a.xsd_p1, a.marker, a.depth)
    res = chk.run(a.enriched, a.new, a.out)
    ctx = {"enriched": [os.path.basename(p) for p in a.enriched], "new": os.path.basename(a.new),
           "xsd_p": os.path.basename(a.xsd_p), "xsd_p1": os.path.basename(a.xsd_p1)}
    print(console(res, ctx))
    if a.out:
        write_all(res, ctx, a.out, os.path.splitext(os.path.basename(a.new))[0])
    return {"COHÉRENT": 0, "À REVOIR": 1, "REJETÉ": 2}[res.status]


if __name__ == "__main__":
    sys.exit(main())
