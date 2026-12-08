"""Chargement d'un modèle XML/XMI sous forme de graphe.

Chaque élément XML portant un attribut `id` devient un nœud :
  - kind   : xsi:type (Capella/XMI) sinon nom de balise (XML « classique »)
  - name   : attribut name
  - attrs  : autres attributs (hors id / name / xsi:type)
  - refs   : identifiants référencés (jetons de la forme « #id », convention XMI)
  - parent : identifiant du plus proche ancêtre identifié (arbre de contenance)

Les éléments sans id (ex. <involves ref="#x"/>) sont « repliés » dans leur ancêtre
identifié : leurs références et leurs attributs comptent pour lui.
Le parcours est générique : il fonctionne aussi bien sur l'exemple MBCA que sur
un fichier .capella (Capella 7).
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

from lxml import etree

XSI_TYPE = "{http://www.w3.org/2001/XMLSchema-instance}type"
IGNORED_ATTRS = {"id", "name", XSI_TYPE}


def local(tag: str) -> str:
    return tag.split("}")[-1] if isinstance(tag, str) else ""


def kind_of(el: etree._Element) -> str:
    t = el.get(XSI_TYPE)
    return t.split(":")[-1] if t else local(el.tag)


def refs_in(value: str) -> set[str]:
    """'#a #b' -> {'a','b'} ; les références XMI intra-fichier commencent par '#'."""
    return {tok[1:] for tok in value.split() if tok.startswith("#") and len(tok) > 1}


@dataclass
class Node:
    id: str
    kind: str
    name: str | None
    attrs: dict[str, str]
    refs: set[str]
    parent: str | None
    element: etree._Element = field(repr=False)
    source: str = ""
    folded: list[str] = field(default_factory=list)  # signature des sous-éléments sans id

    def signature(self, hidden_attrs: set[str] = frozenset(), keep_refs: set[str] | None = None):
        """Empreinte servant à détecter une MODIFICATION entre deux itérations."""
        attrs = tuple(sorted((k, v) for k, v in self.attrs.items() if k not in hidden_attrs))
        refs = self.refs if keep_refs is None else (self.refs & keep_refs)
        return (self.kind, self.name, attrs, tuple(sorted(refs)), self.parent, tuple(self.folded))


class Model:
    """Ensemble de fichiers XML chargés dans un même espace d'identifiants."""

    def __init__(self, paths: list[str]):
        self.paths = [os.path.abspath(p) for p in paths]
        self.trees: dict[str, etree._ElementTree] = {}
        self.nodes: dict[str, Node] = {}
        self.duplicates: list[str] = []
        parser = etree.XMLParser(remove_blank_text=False, huge_tree=True)
        for p in self.paths:
            tree = etree.parse(p, parser)
            self.trees[p] = tree
            self._walk(tree.getroot(), None, p)

    def _walk(self, el, parent_id, src):
        if not isinstance(el.tag, str):  # commentaires, PI
            return
        eid = el.get("id")
        if eid:
            if eid in self.nodes:
                self.duplicates.append(eid)
            attrs = {local(k): v for k, v in el.attrib.items() if k not in IGNORED_ATTRS
                     and not k.startswith("{http://www.omg.org/XMI}")}
            refs = set()
            for v in attrs.values():
                refs |= refs_in(v)
            self.nodes[eid] = Node(eid, kind_of(el), el.get("name"), attrs, refs, parent_id, el, src)
            parent_id = eid
        elif parent_id is not None:
            # élément sans id : on le replie dans son ancêtre identifié
            owner = self.nodes[parent_id]
            for k, v in el.attrib.items():
                owner.refs |= refs_in(v)
            owner.folded.append(f"{kind_of(el)}:{sorted((local(k), v) for k, v in el.attrib.items())}")
        for child in el:
            self._walk(child, parent_id, src)

    # -- utilitaires -----------------------------------------------------------
    def label(self, nid: str) -> str:
        n = self.nodes.get(nid)
        if n is None:
            return f"<{nid}>"
        return f"{n.kind} '{n.name}' [{nid[:8]}]" if n.name else f"{n.kind} [{nid[:8]}]"

    def dangling_refs(self) -> set[tuple[str, str]]:
        """Références '#id' vers un identifiant absent du modèle (intégrité référentielle)."""
        return {(n.id, r) for n in self.nodes.values() for r in n.refs if r not in self.nodes}
