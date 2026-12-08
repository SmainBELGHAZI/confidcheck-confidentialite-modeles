"""Génère examples/capella/capella_p.xsd : description (simplifiée) du métamodèle Capella 7
utilisé par l'enclave p. Chaque métaclasse rencontrée (xsi:type) devient un complexType.

En production, ce fichier serait produit à partir des .ecore de Capella
(EMF > « Export Model > XML Schema »). Ici on se limite au vocabulaire, qui suffit
au calcul du delta p+1 \\ p et au contrôle de fuite.
Usage : python -I tools/gen_capella_xsd.py examples/capella/*.capella
"""
import sys
import xml.etree.ElementTree as ET

X = "{http://www.w3.org/2001/XMLSchema-instance}type"
kinds = {"Project"}
for f in sys.argv[1:]:
    for e in ET.parse(f).getroot().iter():
        if e.get(X):
            kinds.add(e.get(X).split(":")[-1])
lines = ['<?xml version="1.0" encoding="UTF-8"?>',
         "<!-- Métamodèle de l'ENCLAVE p : vocabulaire Capella 7 (généré par tools/gen_capella_xsd.py) -->",
         '<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema">']
for k in sorted(kinds):
    lines.append(f'  <xs:complexType name="{k}"><xs:attribute name="id" type="xs:string"/>'
                 f'<xs:attribute name="name" type="xs:string"/></xs:complexType>')
lines.append("</xs:schema>")
open("examples/capella/capella_p.xsd", "w", encoding="utf-8").write("\n".join(lines) + "\n")
print(f"{len(kinds)} métaclasses écrites")
