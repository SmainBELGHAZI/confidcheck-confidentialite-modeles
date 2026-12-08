"""Moteur interne (« Internal Engine ») : contrôle de cohérence inter-enclaves.

Entrées (cf. CM2, slide 33) :
  - XSD de l'enclave p        (métamodèle « conception système »)
  - XSD de l'enclave p+1      (métamodèle p + informations de sécurité)
  - XML v_n  de niveau p+1    (modèle de l'itération n ENRICHI des infos de sécurité ;
                               soit un fichier unique, soit fichier p + fichier « overlay »)
  - XML v_n+1 de niveau p     (nouvelle itération produite par l'équipe conception)

Traitements :
  1. Delta de métamodèles  (XSD p+1 \\ XSD p)        -> vocabulaire de sécurité
  2. Validation XSD + contrôle de FUITE sur v_n+1      -> « no write down »
  3. Projection de v_n sur le niveau p                -> base de comparaison
  4. Diff structurel par identifiant (ajout / suppression / modification)
  5. Règles d'incohérence (annotations orphelines, cibles modifiées, ...)
  6. Propagation automatique des étiquettes          -> « no manual labelling »
  7. Report automatique : génération de v_n+1 de niveau p+1 (étape 6 du processus)
"""
from __future__ import annotations

import copy
import os
import uuid
from collections import deque
from dataclasses import dataclass, field

from lxml import etree

from .model import Model, kind_of, local
from .xsd_interface import Delta, XsdSchema, compute_delta

ERROR, WARNING, INFO = "ERROR", "WARNING", "INFO"


@dataclass
class Finding:
    severity: str
    rule: str
    message: str
    element: str | None = None

    def as_dict(self):
        return {"severity": self.severity, "rule": self.rule, "message": self.message, "element": self.element}


@dataclass
class Annotation:
    """Information de niveau p+1 attachée à un (ou des) élément(s) de niveau p."""
    id: str | None          # id de l'élément d'annotation (None si attribut)
    kind: str               # ex. SecurityIncident, AssetConfidential
    targets: set[str]       # ids des éléments de niveau p visés
    value: str | None = None
    attr: str | None = None  # si annotation portée par un attribut (ex. Data@AssetConfidential)

    def describe(self, model: Model) -> str:
        what = f"@{self.attr}={self.value}" if self.attr else f"{self.kind} [{(self.id or '')[:8]}]"
        return what


@dataclass
class Result:
    delta: Delta
    findings: list[Finding] = field(default_factory=list)
    added: list[str] = field(default_factory=list)
    deleted: list[str] = field(default_factory=list)
    modified: list[str] = field(default_factory=list)
    annotations: list[Annotation] = field(default_factory=list)
    kept: list[Annotation] = field(default_factory=list)
    orphans: list[Annotation] = field(default_factory=list)
    propagated: list[str] = field(default_factory=list)
    output_files: list[str] = field(default_factory=list)
    validation: dict[str, str] = field(default_factory=dict)
    stats: dict = field(default_factory=dict)

    def add(self, sev, rule, msg, el=None):
        self.findings.append(Finding(sev, rule, msg, el))

    @property
    def status(self) -> str:
        sev = {f.severity for f in self.findings}
        return "REJETÉ" if ERROR in sev else ("À REVOIR" if WARNING in sev else "COHÉRENT")


class ConfidentialityChecker:
    def __init__(self, xsd_p: str, xsd_p1: str, confidential_marker: str = "AssetConfidential",
                 propagation_depth: int = 2):
        self.xsd_p = XsdSchema(xsd_p)
        self.xsd_p1 = XsdSchema(xsd_p1)
        self.delta = compute_delta(self.xsd_p, self.xsd_p1)
        self.marker = confidential_marker
        self.depth = propagation_depth

    # =====================================================================
    def run(self, enriched_paths: list[str], new_path: str, out_dir: str | None = None) -> Result:
        res = Result(self.delta)
        d = self.delta
        if not d.new_kinds and not d.new_attrs:
            res.add(WARNING, "XSD-DELTA", "Les XSD p et p+1 ont le même vocabulaire : aucune information "
                    "de sécurité à protéger n'a été identifiée.")

        enriched = Model(enriched_paths)
        new = Model([new_path])
        for m, label in ((enriched, "v_n (p+1)"), (new, "v_n+1 (p)")):
            for dup in m.duplicates:
                res.add(ERROR, "ID-DUP", f"Identifiant dupliqué dans {label} : {dup}")

        # ---- 2. validation XSD -------------------------------------------
        for p, tree in enriched.trees.items():
            self._validate(res, self.xsd_p1, p, tree)
        self._validate(res, self.xsd_p, new_path, new.trees[os.path.abspath(new_path)])

        # ---- 2bis. fuite : v_n+1 ne doit contenir AUCUN vocabulaire p+1 -----
        leaked: set[str] = set()
        for n in new.nodes.values():
            if self._is_secret_el(n.element):
                leaked.add(n.id)
                res.add(ERROR, "LEAK", f"Élément de niveau p+1 présent dans le modèle de niveau p : "
                        f"{new.label(n.id)} (violation « no write down »)", n.id)
            for a in n.attrs:
                if d.is_secret_attr(n.kind, a):
                    res.add(ERROR, "LEAK", f"Attribut de niveau p+1 '{a}' présent sur {new.label(n.id)} "
                            f"(violation « no write down »)", n.id)
        for el in new.trees[os.path.abspath(new_path)].getroot().iter():
            if isinstance(el.tag, str) and not el.get("id") and d.is_secret_kind(kind_of(el)):
                res.add(ERROR, "LEAK", f"Élément sans id de niveau p+1 '{kind_of(el)}' dans le modèle p")

        # ---- 3. projection de v_n (p+1) sur le niveau p -------------------
        base_ids, ann = self._split(enriched)
        res.annotations = ann
        base_ids_set = set(base_ids)
        hidden = d.marker_attr_names | {a for (_, a) in d.new_attrs}

        # ---- 4. diff structurel ----------------------------------------------
        new_ids = set(new.nodes) - leaked  # un élément fuité n'est pas un « ajout » légitime
        res.deleted = sorted(base_ids_set - new_ids)
        res.added = sorted(new_ids - base_ids_set)
        for i in sorted(base_ids_set & new_ids):
            a = enriched.nodes[i].signature(hidden, keep_refs=base_ids_set)
            b = new.nodes[i].signature(hidden)
            if a != b:
                res.modified.append(i)

        # ---- 5. règles d'incohérence ---------------------------------------
        deleted, modified = set(res.deleted), set(res.modified)
        for an in ann:
            lost = an.targets & deleted
            if lost:
                res.orphans.append(an)
                for t in sorted(lost):
                    res.add(ERROR, "ORPHAN", f"Annotation {an.describe(enriched)} : sa cible "
                            f"{enriched.label(t)} a été supprimée à l'itération n+1. "
                            f"L'analyse de sécurité correspondante doit être revue.", an.id or t)
            else:
                res.kept.append(an)
                for t in sorted(an.targets & modified):
                    res.add(WARNING, "TARGET-MODIFIED", f"Annotation {an.describe(enriched)} : sa cible "
                            f"{new.label(t)} a été modifiée ({self._what_changed(enriched, new, t, hidden, base_ids_set)}). "
                            f"Annotation reportée, à revalider.", t)

        # intégrité référentielle : seules les NOUVELLES références pendantes nous intéressent
        before = {(s, r) for (s, r) in enriched.dangling_refs() if s in base_ids_set}
        for s, r in sorted(new.dangling_refs() - before):
            res.add(WARNING, "DANGLING-REF", f"{new.label(s)} référence un élément inexistant [{r[:8]}] "
                    f"(suppression incomplète ?)", s)

        # ---- 6. propagation des étiquettes de confidentialité ---------------
        confidential = {t for an in res.kept if self._is_conf(an) for t in an.targets}
        exposed = self._exposed(new, confidential & new_ids, set(res.added))
        for nid, (dist, via) in sorted(exposed.items()):
            res.propagated.append(nid)
            res.add(WARNING, "PROPAGATED-LABEL", f"Nouvel élément {new.label(nid)} à distance {dist} de "
                    f"l'actif confidentiel {new.label(via)} : étiquette {self.marker}=true proposée "
                    f"automatiquement (principe de précaution BLP), à confirmer par l'analyste sécurité.", nid)
        for nid in res.added:
            if nid not in exposed:
                res.add(INFO, "NEW-ELEMENT", f"Nouvel élément non couvert par l'analyse de sécurité : "
                        f"{new.label(nid)}", nid)
        for nid in res.modified:
            if not any(nid in an.targets for an in ann):
                res.add(INFO, "MODIFIED", f"Élément modifié sans annotation de sécurité : {new.label(nid)} "
                        f"({self._what_changed(enriched, new, nid, hidden, base_ids_set)})", nid)

        res.stats = {
            "xsd_delta_kinds": sorted(d.new_kinds),
            "xsd_delta_attrs": sorted(f"{k}@{a}" for k, a in d.new_attrs),
            "elements_v_n": len(base_ids_set), "elements_v_n+1": len(new_ids),
            "added": len(res.added), "deleted": len(res.deleted), "modified": len(res.modified),
            "annotations": len(ann), "kept": len(res.kept), "orphans": len(res.orphans),
            "propagated": len(res.propagated),
        }

        # ---- 7. report automatique (étape 6) --------------------------------
        if out_dir and not any(f.rule in ("LEAK", "ID-DUP") for f in res.findings):
            self._emit(res, enriched, new, new_path, out_dir)
        elif out_dir:
            res.add(ERROR, "NO-OUTPUT", "Report automatique refusé : le modèle de niveau p est corrompu "
                    "(fuite ou identifiants dupliqués).")
        return res

    # =====================================================================
    def _validate(self, res, xsd: XsdSchema, path, tree):
        name = os.path.basename(path)
        if xsd.can_validate(local(tree.getroot().tag)):
            errs = xsd.validate(tree)
            res.validation[name] = "valide" if not errs else "INVALIDE"
            for e in errs[:10]:
                res.add(ERROR, "XSD", f"{name} non conforme à {os.path.basename(xsd.path)} : {e}")
        else:
            res.validation[name] = "racine hors XSD : contrôle par vocabulaire uniquement"

    def _split(self, m: Model):
        """Sépare les éléments de niveau p (base) des annotations de niveau p+1."""
        d = self.delta
        base, ann = [], []
        # Un élément est de niveau p+1 si son type est propre à p+1 OU s'il est contenu dans un
        # élément de type p+1 (ex. un Scenario d'attaque rangé dans <SecurityAnalysis>).
        secret_ids = {n.id for n in m.nodes.values() if self._is_secret_el(n.element)}
        for n in m.nodes.values():
            if n.id in secret_ids:
                targets = {r for r in n.refs if r not in secret_ids}
                if targets:  # un conteneur sans cible (ex. racine SecurityModel) n'est pas une annotation
                    ann.append(Annotation(n.id, n.kind, targets, n.attrs.get("value")))
            else:
                base.append(n.id)
                for a, v in n.attrs.items():
                    if d.is_secret_attr(n.kind, a):
                        ann.append(Annotation(None, a, {n.id}, v, attr=a))
        return base, ann

    def _is_secret_el(self, el) -> bool:
        if self.delta.is_secret_kind(kind_of(el)):
            return True
        return any(isinstance(a.tag, str) and self.delta.is_secret_kind(kind_of(a)) for a in el.iterancestors())

    def _is_conf(self, an: Annotation) -> bool:
        return an.kind == self.marker and str(an.value).lower() in ("true", "1", "none")

    def _exposed(self, m: Model, sources: set[str], added: set[str]):
        """BFS sur le graphe NON orienté des références (sans la contenance, trop large)."""
        adj: dict[str, set[str]] = {i: set() for i in m.nodes}
        for n in m.nodes.values():
            for r in n.refs:
                if r in adj:
                    adj[n.id].add(r)
                    adj[r].add(n.id)
        out: dict[str, tuple[int, str]] = {}
        for s in sorted(sources):
            seen, q = {s: 0}, deque([s])
            while q:
                cur = q.popleft()
                if seen[cur] >= self.depth:
                    continue
                for nb in adj[cur]:
                    if nb not in seen:
                        seen[nb] = seen[cur] + 1
                        q.append(nb)
                        if nb in added and (nb not in out or out[nb][0] > seen[nb]):
                            out[nb] = (seen[nb], s)
        return out

    @staticmethod
    def _what_changed(a: Model, b: Model, i, hidden, keep):
        na, nb = a.nodes[i], b.nodes[i]
        parts = []
        if na.kind != nb.kind:
            parts.append(f"type {na.kind}→{nb.kind}")
        if na.name != nb.name:
            parts.append(f"nom '{na.name}'→'{nb.name}'")
        if na.parent != nb.parent:
            parts.append("déplacé")
        if (na.refs & keep) != nb.refs:
            parts.append("références")
        aa = {k: v for k, v in na.attrs.items() if k not in hidden}
        ab = {k: v for k, v in nb.attrs.items() if k not in hidden}
        if aa != ab:
            parts.append("attributs " + ", ".join(sorted(k for k in set(aa) | set(ab) if aa.get(k) != ab.get(k))))
        return "; ".join(parts) or "contenu"

    # =====================================================================
    def _emit(self, res: Result, enriched: Model, new: Model, new_path: str, out_dir: str):
        """Étape 6 : construit le modèle v_n+1 de niveau p+1 sans intervention manuelle."""
        os.makedirs(out_dir, exist_ok=True)
        d = self.delta
        orphan_ids = {an.id for an in res.orphans if an.id}
        overlay_files = [p for p, t in enriched.trees.items()
                         if d.is_secret_kind(kind_of(t.getroot()))]
        stem = os.path.splitext(os.path.basename(new_path))[0]

        if overlay_files:
            # --- mode « overlay » : le modèle p reste intact, on régénère le fichier de sécurité
            for p in overlay_files:
                tree = copy.deepcopy(enriched.trees[p])
                root = tree.getroot()
                for el in list(root.iter()):
                    if isinstance(el.tag, str) and el.get("id") in orphan_ids:
                        note = etree.Comment(f" {el.get('id')} retiré automatiquement : cible supprimée "
                                             f"à l'itération n+1 (voir fichier quarantine) ")
                        el.addprevious(note)
                        el.getparent().remove(el)
                template = next((e for e in root.iter() if isinstance(e.tag, str)
                                 and kind_of(e) == self.marker), None)
                for nid in res.propagated:
                    if template is None:
                        break
                    clone = copy.deepcopy(template)
                    clone.set("id", f"auto-{uuid.uuid5(uuid.NAMESPACE_URL, nid)}")
                    for k, v in list(clone.attrib.items()):
                        if v.startswith("#"):
                            clone.set(k, f"#{nid}")
                    if d.allows_attr(self.marker, "origin"):
                        clone.set("origin", "propagated")
                    clone.tail = template.tail
                    template.getparent().append(clone)
                if "baseModel" in root.attrib:
                    root.set("baseModel", os.path.basename(new_path))
                out = os.path.join(out_dir, f"{stem}.security.xml")
                etree.indent(tree, space="  ")
                tree.write(out, xml_declaration=True, encoding="UTF-8")
                res.output_files.append(out)
                self._validate(res, self.xsd_p1, out, etree.parse(out))
        else:
            # --- mode « fichier unique enrichi » : on ré-injecte les annotations dans v_n+1
            tree = copy.deepcopy(new.trees[os.path.abspath(new_path)])
            by_id = {e.get("id"): e for e in tree.getroot().iter() if isinstance(e.tag, str) and e.get("id")}
            for an in res.kept:
                if an.attr:  # annotation-attribut : ré-injectée sur l'élément cible
                    for t in an.targets:
                        by_id[t].set(an.attr, an.value)
            # sous-arbres de niveau p+1 (ex. <SecurityAnalysis>) recopiés, privés des orphelins
            for p, etree_ in enriched.trees.items():
                for el in etree_.getroot().iter():
                    if not isinstance(el.tag, str) or not self.delta.is_secret_kind(kind_of(el)):
                        continue
                    par = el.getparent()
                    if par is not None and self._is_secret_el(par):
                        continue  # pas une racine de sous-arbre secret
                    sub = copy.deepcopy(el)
                    for x in list(sub.iter()):
                        if isinstance(x.tag, str) and x.get("id") in orphan_ids and x is not sub:
                            x.getparent().remove(x)
                    if sub.get("id") in orphan_ids:
                        continue
                    pid = par.get("id") if par is not None else None
                    dest = by_id.get(pid) if pid else None
                    (dest if dest is not None else tree.getroot()).append(sub)
            for nid in res.propagated:
                el = by_id[nid]
                if d.allows_attr(kind_of(el), self.marker):
                    el.set(self.marker, "true")
            out = os.path.join(out_dir, f"{stem}.enriched.xml")
            etree.indent(tree, space="  ")
            tree.write(out, xml_declaration=True, encoding="UTF-8")
            res.output_files.append(out)
            self._validate(res, self.xsd_p1, out, etree.parse(out))

        if res.orphans:  # quarantaine : rien n'est perdu, l'analyste décide
            q = etree.Element("Quarantine", source=os.path.basename(new_path))
            for an in res.orphans:
                if an.id:
                    q.append(copy.deepcopy(enriched.nodes[an.id].element))
                else:
                    etree.SubElement(q, "AttributeAnnotation", attr=an.attr, value=str(an.value),
                                     target=" ".join(f"#{t}" for t in an.targets))
            out = os.path.join(out_dir, f"{stem}.quarantine.xml")
            etree.ElementTree(q).write(out, xml_declaration=True, encoding="UTF-8", pretty_print=True)
            res.output_files.append(out)
