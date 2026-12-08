# confidcheck — Gestion de la confidentialité dans un flot de conception itératif

Démonstrateur de la **problématique 1** (CM2 « Initiation à la recherche », ESIEE-IT) :
*comment reporter automatiquement les modifications d'un modèle de niveau p dans l'enclave
de sécurité p+1 (étape 6), et comment détecter les incohérences entre deux itérations ?*

## Installation
```bash
python3 -m pip install lxml pytest      # Python ≥ 3.9
```

## Lancer la démonstration
```bash
./run_demo.sh                 # 5 cas sur l'exemple simple + 4 cas sur le jeu Capella fourni
python3 -m pytest -q          # 15 tests de non-régression
```
Les rapports sont dans `out/**/*.report.html` (à ouvrir dans un navigateur).

## Utilisation
```bash
python3 -m confidcheck \
  --xsd-p   examples/capella/capella_p.xsd   \   # métamodèle enclave p
  --xsd-p1  examples/capella/capella_p1.xsd  \   # métamodèle enclave p+1
  --enriched examples/capella/SmokeDetector_M1.capella examples/capella/SmokeDetector_M1.security.xml \
  --new     "examples/capella/SmokeDetector_M1''.capella" \
  --out out/capella
```
Code retour : `0` cohérent, `1` à revoir, `2` rejeté.

## Architecture (slide 34 du CM2)
| Module | Rôle |
|---|---|
| `confidcheck/xsd_interface.py` | **Interface XSD** : lit les XSD p et p+1, calcule le delta = vocabulaire de sécurité |
| `confidcheck/model.py` | Charge un XML/XMI en graphe (id, type, nom, références `#id`, contenance) |
| `confidcheck/engine.py` | **Moteur interne** : fuite, projection, diff, règles d'incohérence, propagation, report auto |
| `confidcheck/report.py` | **IHM** : console + JSON + HTML |

## Règles implémentées
| Règle | Gravité | Signification |
|---|---|---|
| `LEAK` | ERROR | Le modèle de niveau p contient du vocabulaire p+1 (violation *no write down*) |
| `XSD` | ERROR | Fichier non conforme à son métamodèle |
| `ORPHAN` | ERROR | Une annotation de sécurité vise un élément supprimé → mise en quarantaine |
| `TARGET-MODIFIED` | WARNING | La cible d'une annotation a changé → annotation reportée, à revalider |
| `PROPAGATED-LABEL` | WARNING | Nouvel élément voisin d'un actif confidentiel → étiquette proposée automatiquement |
| `DANGLING-REF` | WARNING | Nouvelle référence vers un élément inexistant |
| `NEW-ELEMENT` / `MODIFIED` | INFO | Changement hors périmètre de l'analyse de sécurité |

## Jeux d'essai
- `examples/mbca/` : exemple simple (passage à niveau, extrait du métamodèle MBCA) ;
  `model_v1_p1.xml` = itération n enrichie, `model_v2_*.xml` = 5 itérations n+1 (identique,
  ajout, suppression, renommage, fuite).
- `examples/capella/` : fichiers fournis `SmokeDetector_M1*.capella` + analyse de sécurité
  `SmokeDetector_M1.security.xml` (overlay) + `SmokeDetector_M1_leak.capella` (cas de fuite construit).

## Limites connues
- `capella_p.xsd` décrit le vocabulaire Capella (métaclasses) mais pas toute sa structure :
  les `.capella` sont contrôlés par vocabulaire, pas validés structurellement.
- Le diff repose sur la stabilité des identifiants (vrai pour Capella/XMI) ; un élément
  supprimé puis recréé est vu comme suppression + ajout.
- La propagation (distance ≤ 2 dans le graphe des références) est une heuristique prudente :
  elle peut sur-étiqueter ; c'est volontaire (principe de précaution), l'analyste confirme.
