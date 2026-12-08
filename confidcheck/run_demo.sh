#!/usr/bin/env bash
# Démonstration complète (présentation de fin de cours). Usage : ./run_demo.sh
set -u
cd "$(dirname "$0")"
PY=${PYTHON:-python3}
echo "################ 1) EXEMPLE SIMPLE (MBCA, passage à niveau) ################"
for v in same add del rename leak; do
  $PY -m confidcheck --xsd-p examples/mbca/level_p.xsd --xsd-p1 examples/mbca/level_p1.xsd \
      --enriched examples/mbca/model_v1_p1.xml --new examples/mbca/model_v2_$v.xml --out out/mbca
  echo "  (code retour : $?)"; echo
done
echo "################ 2) JEU DE FICHIERS FOURNI (Capella SmokeDetector) ################"
for v in "SmokeDetector_M1" "SmokeDetector_M1'" "SmokeDetector_M1''" "SmokeDetector_M1_leak"; do
  $PY -m confidcheck --xsd-p examples/capella/capella_p.xsd --xsd-p1 examples/capella/capella_p1.xsd \
      --enriched examples/capella/SmokeDetector_M1.capella examples/capella/SmokeDetector_M1.security.xml \
      --new "examples/capella/$v.capella" --out out/capella
  echo "  (code retour : $?)"; echo
done
echo "Rapports HTML : out/mbca/*.report.html et out/capella/*.report.html"
