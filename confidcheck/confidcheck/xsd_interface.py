"""Interface XSD : lecture des métamodèles (fichiers XSD) des enclaves p et p+1.

Rôle : extraire de chaque XSD un *vocabulaire* = {type d'élément -> attributs autorisés},
puis calculer le DELTA entre le métamodèle de l'enclave p+1 et celui de l'enclave p.
Ce delta est exactement « l'information de sécurité » qui ne doit jamais descendre
dans l'enclave p (propriété * de Bell-LaPadula : no write down).

Aucune connaissance métier n'est codée en dur : tout est déduit des XSD
(critère « Genericity of the Solution »).
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

from lxml import etree

XS = "http://www.w3.org/2001/XMLSchema"
Q = lambda t: f"{{{XS}}}{t}"  # noqa: E731


def _local(name: str | None) -> str | None:
    """'xs:string' -> 'string', 'tns:Data' -> 'Data'."""
    if name is None:
        return None
    return name.split(":")[-1]


@dataclass
class Vocabulary:
    """Vocabulaire d'un métamodèle : kind -> ensemble des attributs déclarés."""

    kinds: dict[str, set[str]] = field(default_factory=dict)
    root_elements: set[str] = field(default_factory=set)  # éléments globaux (racines possibles)

    def add(self, kind: str, attrs: set[str]):
        self.kinds.setdefault(kind, set()).update(attrs)

    @property
    def all_attributes(self) -> set[str]:
        out: set[str] = set()
        for a in self.kinds.values():
            out |= a
        return out


@dataclass
class Delta:
    """Ce que le métamodèle p+1 ajoute au métamodèle p (= vocabulaire de sécurité)."""

    new_kinds: set[str]                 # types d'éléments propres à p+1 (ex. SecurityIncident)
    new_attrs: set[tuple[str, str]]     # (type existant, attribut ajouté) ex. (Data, AssetConfidential)
    new_attr_names: set[str]            # noms d'attributs inexistants dans p (détection de fuite)
    vocab_p: Vocabulary
    vocab_p1: Vocabulary

    def is_secret_kind(self, kind: str) -> bool:
        return kind in self.new_kinds

    @property
    def marker_attr_names(self) -> set[str]:
        """Attributs que p+1 greffe sur des types de p (ex. AssetConfidential).
        Leur présence sur N'IMPORTE QUEL élément de niveau p est une fuite."""
        return {a for (_, a) in self.new_attrs}

    def is_secret_attr(self, kind: str, attr: str) -> bool:
        return (kind, attr) in self.new_attrs or attr in self.marker_attr_names

    def allows_attr(self, kind: str, attr: str) -> bool:
        """Le métamodèle p+1 autorise-t-il `attr` sur `kind` ? (utile pour l'étiquetage auto)."""
        return attr in self.vocab_p1.kinds.get(kind, set())


class XsdSchema:
    """Un XSD chargé (avec ses xs:include / xs:import) + son vocabulaire."""

    def __init__(self, path: str):
        self.path = os.path.abspath(path)
        self._docs: list[etree._ElementTree] = []
        self._load(self.path, set())
        self.named_types: dict[str, etree._Element] = {}
        self.attribute_groups: dict[str, etree._Element] = {}
        for doc in self._docs:
            for ct in doc.getroot().findall(Q("complexType")):
                self.named_types[ct.get("name")] = ct
            for ag in doc.getroot().findall(Q("attributeGroup")):
                if ag.get("name"):
                    self.attribute_groups[ag.get("name")] = ag
        self.vocabulary = self._build_vocabulary()
        try:
            self._validator = etree.XMLSchema(etree.parse(self.path))
        except etree.XMLSchemaParseError as exc:  # pragma: no cover - XSD invalide
            raise ValueError(f"XSD invalide {path}: {exc}") from exc

    # -- chargement récursif -------------------------------------------------
    def _load(self, path: str, seen: set[str]):
        if path in seen:
            return
        seen.add(path)
        doc = etree.parse(path)
        self._docs.append(doc)
        for inc in doc.getroot():
            if inc.tag in (Q("include"), Q("import")) and inc.get("schemaLocation"):
                self._load(os.path.join(os.path.dirname(path), inc.get("schemaLocation")), seen)

    # -- extraction du vocabulaire --------------------------------------------
    def _attrs_of(self, ct: etree._Element, depth: int = 0) -> set[str]:
        """Attributs d'un complexType (y compris hérités par xs:extension)."""
        if depth > 20:
            return set()
        attrs: set[str] = set()
        stack = [ct]
        while stack:
            node = stack.pop()
            for child in node:
                if child.tag == Q("element"):
                    continue  # attributs d'un sous-élément : pas les nôtres
                if child.tag == Q("attribute"):
                    n = child.get("name") or _local(child.get("ref"))
                    if n:
                        attrs.add(n)
                elif child.tag == Q("attributeGroup") and child.get("ref"):
                    ag = self.attribute_groups.get(_local(child.get("ref")))
                    if ag is not None:
                        stack.append(ag)
                elif child.tag in (Q("extension"), Q("restriction")):
                    base = self.named_types.get(_local(child.get("base")))
                    if base is not None:
                        attrs |= self._attrs_of(base, depth + 1)
                    stack.append(child)
                elif child.tag in (Q("complexContent"), Q("simpleContent"),
                                   Q("sequence"), Q("choice"), Q("all")):
                    stack.append(child)
        return attrs

    def _build_vocabulary(self) -> Vocabulary:
        voc = Vocabulary()
        # 1) types nommés (utilisés via xsi:type, ex. Capella)
        for name, ct in self.named_types.items():
            voc.add(name, self._attrs_of(ct))
        # 2) déclarations d'éléments (globales et locales)
        for doc in self._docs:
            root = doc.getroot()
            for el in root.findall(Q("element")):
                if el.get("name"):
                    voc.root_elements.add(el.get("name"))
            for el in root.iter(Q("element")):
                name = el.get("name")
                if not name:
                    continue
                inline = el.find(Q("complexType"))
                if inline is not None:
                    voc.add(name, self._attrs_of(inline))
                elif el.get("type") and _local(el.get("type")) in self.named_types:
                    voc.add(name, self._attrs_of(self.named_types[_local(el.get("type"))]))
                else:
                    voc.add(name, set())
        return voc

    # -- validation ------------------------------------------------------------
    def can_validate(self, root_tag_local: str) -> bool:
        return root_tag_local in self.vocabulary.root_elements

    def validate(self, tree: etree._ElementTree) -> list[str]:
        ok = self._validator.validate(tree)
        return [] if ok else [f"ligne {e.line}: {e.message}" for e in self._validator.error_log]


def compute_delta(xsd_p: XsdSchema, xsd_p1: XsdSchema) -> Delta:
    vp, vp1 = xsd_p.vocabulary, xsd_p1.vocabulary
    new_kinds = set(vp1.kinds) - set(vp.kinds)
    new_attrs = {(k, a) for k in set(vp.kinds) & set(vp1.kinds) for a in vp1.kinds[k] - vp.kinds[k]}
    new_attr_names = vp1.all_attributes - vp.all_attributes
    return Delta(new_kinds, new_attrs, new_attr_names, vp, vp1)
