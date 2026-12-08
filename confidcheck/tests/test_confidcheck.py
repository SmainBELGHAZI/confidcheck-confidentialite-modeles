"""Tests de non-régression du démonstrateur. Lancer : python -m pytest -q"""
import os

import pytest
from lxml import etree

from confidcheck import ConfidentialityChecker

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MB = os.path.join(ROOT, "examples", "mbca")
CA = os.path.join(ROOT, "examples", "capella")


def rules(res):
    return {f.rule for f in res.findings}


@pytest.fixture(scope="module")
def mbca():
    return ConfidentialityChecker(f"{MB}/level_p.xsd", f"{MB}/level_p1.xsd")


@pytest.fixture(scope="module")
def capella():
    return ConfidentialityChecker(f"{CA}/capella_p.xsd", f"{CA}/capella_p1.xsd")


ENR_MB = [f"{MB}/model_v1_p1.xml"]
ENR_CA = [f"{CA}/SmokeDetector_M1.capella", f"{CA}/SmokeDetector_M1.security.xml"]


# ---------------------------------------------------------------- interface XSD
def test_delta_mbca(mbca):
    assert mbca.delta.new_kinds == {"SecurityAnalysis", "SecurityIncident"}
    assert mbca.delta.new_attrs == {("Data", "AssetConfidential")}


def test_delta_capella(capella):
    assert capella.delta.new_kinds == {"SecurityModel", "SecurityIncident", "AssetConfidential"}


def test_enriched_files_are_valid(mbca):
    res = mbca.run(ENR_MB, f"{MB}/model_v2_same.xml")
    assert res.validation["model_v1_p1.xml"] == "valide"


# ---------------------------------------------------------------- exemple simple
def test_nominal(mbca, tmp_path):
    res = mbca.run(ENR_MB, f"{MB}/model_v2_same.xml", str(tmp_path))
    assert res.status == "COHÉRENT" and not res.findings
    assert len(res.kept) == 3  # @AssetConfidential + fe1 + os2


def test_addition_propagates_label(mbca, tmp_path):
    res = mbca.run(ENR_MB, f"{MB}/model_v2_add.xml", str(tmp_path))
    assert res.status == "À REVOIR"
    assert res.added == ["af2", "d2"] and res.modified == ["ie1"]
    assert res.propagated == ["d2"]                         # d2 transportée avec d1 -> confidentielle
    out = etree.parse(str(tmp_path / "model_v2_add.enriched.xml"))
    assert out.find(".//Data[@id='d2']").get("AssetConfidential") == "true"
    assert out.find(".//Data[@id='d1']").get("AssetConfidential") == "true"
    assert out.find(".//SecurityIncident[@id='fe1']") is not None


def test_deletion_creates_orphan(mbca, tmp_path):
    res = mbca.run(ENR_MB, f"{MB}/model_v2_del.xml", str(tmp_path))
    assert res.status == "REJETÉ"
    assert {"ORPHAN", "DANGLING-REF"} <= rules(res)
    assert [a.id for a in res.orphans] == ["fe1"]
    out = etree.parse(str(tmp_path / "model_v2_del.enriched.xml"))
    assert out.find(".//SecurityIncident") is None            # retiré du modèle ...
    q = etree.parse(str(tmp_path / "model_v2_del.quarantine.xml"))
    assert q.find(".//SecurityIncident[@id='fe1']") is not None  # ... mais conservé en quarantaine


def test_rename_requires_revalidation(mbca):
    res = mbca.run(ENR_MB, f"{MB}/model_v2_rename.xml")
    assert rules(res) == {"TARGET-MODIFIED"} and res.modified == ["d1"]


def test_leak_is_rejected_and_nothing_written(mbca, tmp_path):
    res = mbca.run(ENR_MB, f"{MB}/model_v2_leak.xml", str(tmp_path))
    assert res.status == "REJETÉ" and {"LEAK", "XSD", "NO-OUTPUT"} <= rules(res)
    assert not list(tmp_path.iterdir())


def test_iteration_chaining_mbca(mbca, tmp_path):
    """La sortie de l'itération n+1 sert d'entrée à l'itération n+2 (flot itératif)."""
    mbca.run(ENR_MB, f"{MB}/model_v2_add.xml", str(tmp_path))
    res = mbca.run([str(tmp_path / "model_v2_add.enriched.xml")], f"{MB}/model_v2_add.xml")
    assert res.status == "COHÉRENT" and not (res.added or res.deleted or res.modified)


# ---------------------------------------------------------------- jeu Capella fourni
def test_capella_same(capella):
    res = capella.run(ENR_CA, f"{CA}/SmokeDetector_M1.capella")
    assert res.status == "COHÉRENT" and len(res.kept) == 5


def test_capella_m1_prime_addition(capella, tmp_path):
    res = capella.run(ENR_CA, f"{CA}/SmokeDetector_M1'.capella", str(tmp_path))
    assert len(res.added) == 2 and not res.deleted
    assert "4f8155b3-0433-4cfe-aa25-ea24f9a30668" in res.propagated  # fonction physique « Test »
    ov = etree.parse(str(tmp_path / "SmokeDetector_M1'.security.xml"))
    assert len(ov.findall(".//AssetConfidential[@origin='propagated']")) == 2
    assert ov.getroot().get("baseModel") == "SmokeDetector_M1'.capella"


def test_capella_m1_second_deletion(capella, tmp_path):
    res = capella.run(ENR_CA, f"{CA}/SmokeDetector_M1''.capella", str(tmp_path))
    assert res.status == "REJETÉ" and [a.id for a in res.orphans] == ["SI1"]
    assert "8b19b471-aee9-4e1a-89e1-2084105e1a4e" in res.deleted     # FunctionalChain 2 (PA)
    ov = etree.parse(str(tmp_path / "SmokeDetector_M1''.security.xml"))
    assert ov.find(".//SecurityIncident[@id='SI1']") is None
    assert ov.find(".//SecurityIncident[@id='SI2']") is not None
    assert res.validation["SmokeDetector_M1''.security.xml"] == "valide"


def test_capella_leak(capella, tmp_path):
    res = capella.run(ENR_CA, f"{CA}/SmokeDetector_M1_leak.capella", str(tmp_path))
    assert "LEAK" in rules(res) and not res.added and not res.propagated
    assert not list(tmp_path.iterdir())


def test_iteration_chaining_capella(capella, tmp_path):
    capella.run(ENR_CA, f"{CA}/SmokeDetector_M1'.capella", str(tmp_path))
    res = capella.run([f"{CA}/SmokeDetector_M1'.capella", str(tmp_path / "SmokeDetector_M1'.security.xml")],
                      f"{CA}/SmokeDetector_M1'.capella")
    assert res.status == "COHÉRENT" and len(res.kept) == 7


def test_source_models_never_modified(capella, tmp_path):
    """Le .capella de l'enclave p n'est jamais réécrit (no write down)."""
    before = open(f"{CA}/SmokeDetector_M1'.capella", "rb").read()
    capella.run(ENR_CA, f"{CA}/SmokeDetector_M1'.capella", str(tmp_path))
    assert open(f"{CA}/SmokeDetector_M1'.capella", "rb").read() == before
    assert not any(p.suffix == ".capella" for p in tmp_path.iterdir())
