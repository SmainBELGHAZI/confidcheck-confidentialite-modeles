# ConfidCheck — confidentialité dans un flot de conception itératif (MBSE)

Projet d'**initiation à la recherche** réalisé en **ING5 (S1) à ESIEE-IT**.

En ingénierie système par modèles (Capella, SysML…), le modèle est partagé par tout le monde, y compris l'analyse de sécurité qui ne devrait être visible que par des personnes habilitées. La solution étudiée sépare le travail en **enclaves** de niveaux de confidentialité différents (modèle **Bell-LaPadula** : *no read up*, *no write down*).

**Problématique traitée :** quand les concepteurs produisent une nouvelle version du modèle sans voir l'analyse de sécurité, comment **reporter automatiquement** cette analyse sur la nouvelle version, et comment **détecter les incohérences** entre deux itérations ?

## Contenu

| Dossier | Contenu |
|---|---|
| `confidcheck/` | L'outil Python : lecture des métamodèles XSD, chargement des modèles XML/Capella en graphe, moteur de règles, rapports console/JSON/HTML, 15 tests `pytest` |
| `confidcheck/examples/` | Jeux d'essai : exemple MBCA simple et modèle Capella *SmokeDetector* |
| `confidcheck/out/` | Rapports générés par la démonstration |
| `article/` | Article LaTeX (`main.tex`, bibliographie) et son aperçu PDF |
| `gestion/` | Script de génération du diagramme de Gantt |
| `docs/` | Analyse de l'article Galileo, analyse des fichiers WSDL, planning |
| `GUIDE.md` | Explication complète du projet, de A à Z |

## Règles détectées

`LEAK` (fuite de vocabulaire p+1 dans le niveau p), `XSD` (non-conformité), `ORPHAN` (annotation sur un élément supprimé → quarantaine), `TARGET-MODIFIED`, `PROPAGATED-LABEL`, `DANGLING-REF`, `NEW-ELEMENT` / `MODIFIED`.

## Lancer

```bash
cd confidcheck
python -m pip install lxml pytest
./run_demo.sh        # 9 cas de démonstration
python -m pytest -q  # tests
```

Le détail des options est dans [`confidcheck/README.md`](confidcheck/README.md).

**Technos :** Python, lxml, XSD/XML, Capella, pytest, LaTeX
