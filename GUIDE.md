# Guide du projet – Problématique 1 : confidentialité dans les outils de modélisation

Ce guide explique **tout le projet** : le problème, la solution, le code, comment le vérifier,
comment se répartir le travail à trois et comment préparer la soutenance.

---

## 1. Le problème, en partant de zéro

### 1.1 Le contexte (CM2, slides 1-4)
L'industrie passe d'une ingénierie « par documents » à une ingénierie « par modèles » (MBSE) :
un seul modèle (Capella, SysML…) est partagé par tous (client, architecte, ingé système, IVVQ,
expert sécurité). Avantage : cohérence. Problème : **tout le monde voit tout**, y compris
l'analyse de sécurité (quels actifs sont sensibles, quels scénarios d'attaque existent).
Ces informations ne doivent être lues que par des personnes habilitées.

### 1.2 Les deux modèles de sécurité à connaître
| Modèle | Protège | Règle 1 | Règle 2 |
|---|---|---|---|
| **Bell-LaPadula** | confidentialité | *no read up* : on ne lit pas plus haut que son habilitation | *no write down* (propriété ★) : on n'écrit pas plus bas (sinon on fait fuiter) |
| **Biba** | intégrité | *no read down* : on ne lit pas de données moins fiables | *no write up* : on n'écrit pas plus haut que son niveau d'intégrité |

Exemple chiffré : niveaux 0 = Non classifié, 1 = Secret, 2 = Très secret. Une personne habilitée
Secret (1) peut lire 0 et 1, pas 2 (no read up). Si elle écrit, elle ne peut écrire qu'en 1 ou 2,
jamais en 0 (no write down) : sinon un document secret finirait dans le dossier public.

### 1.3 La solution du professeur (CM2, slides 21-31)
On coupe le monde en **enclaves** :
- **Enclave n (niveau p, bleu)** : les concepteurs font le modèle système (Capella « normal »).
- **Enclave n+1 (niveau p+1, rouge)** : l'analyste sécurité reçoit une **copie** du modèle
  (transfert n → n+1, autorisé car on monte) et l'**enrichit** avec un métamodèle étendu
  (`SecurityIncident`, attribut `AssetConfidential`…).
L'analyste lit le niveau p (lecture vers le bas autorisée) ; les concepteurs ne voient jamais p+1.

### 1.4 La problématique qu'on doit résoudre (slide 25)
Le développement est **itératif** (trottinette → vélo → moto → voiture). Les concepteurs
produisent une nouvelle version du modèle **sans voir** la sécurité. Alors, à l'étape 6 :
1. **Comment reporter automatiquement** l'analyse de sécurité de la version n sur la version n+1 ?
2. **Comment détecter les incohérences** entre deux versions ? (ex. : un incident de sécurité
   portait sur une chaîne fonctionnelle que les concepteurs viennent de supprimer)

Critères imposés (slide 31) : confidentialité/intégrité/cohérence, pas de fuite, stockage
confidentiel, **pas d'étiquetage manuel**, compatible flot itératif, **générique**,
intégré aux outils existants.

### 1.5 Ce que demande la mise en œuvre (slides 32-34)
Un outil qui charge **XSD p+1, XML v_n (p+1), XSD p, XML v_n+1 (p)** puis
« check inconsistencies ». Architecture : *Internal Engine*, *Interface XSD*, *IHM*,
puis *Refactoring Internal Engine*.

---

## 2. Notre solution (ce que fait `confidcheck`)

L'outil **tourne dans l'enclave p+1** (il a le droit de lire p) et **n'écrit que du p+1**.

```
XSD p ─┐                         ┌─ v_n (p+1) : modèle + analyse sécurité
XSD p+1┴─► Interface XSD ─► MOTEUR ◄─ v_n+1 (p) : nouvelle version des concepteurs
            (delta)            │
                               ├─► v_n+1 (p+1) régénéré automatiquement  (+ quarantaine)
                               └─► IHM : rapport console / HTML / JSON
```

### Étape 1 – Delta de métamodèles (« XSD files description comparison »)
On lit les deux XSD et on en tire un vocabulaire `{type → attributs}`.
**Delta = ce que p+1 ajoute à p** = le vocabulaire de sécurité.
Exemple simple : delta = types `SecurityAnalysis`, `SecurityIncident` + attribut
`Data@AssetConfidential`. Rien n'est écrit en dur dans le code → **généricité**.

### Étape 2 – Validation + contrôle de fuite
La nouvelle version (niveau p) est validée contre XSD p. Si elle contient un mot du delta
(ex. un concepteur a recopié `AssetConfidential="true"`), c'est une **fuite** = violation
de *no write down* → rejet, rien n'est généré.

### Étape 3 – Projection
On sépare v_n (p+1) en : la **base** (éléments de niveau p) et les **annotations**
(éléments/attributs de sécurité + ce qu'ils visent via `#id`).
Astuce : un scénario d'attaque est un `Scenario` (type de niveau p) mais il est rangé dans
`<SecurityAnalysis>` → on le reconnaît comme p+1 par sa **contenance**.

### Étape 4 – Diff structurel par identifiant
Chaque élément a un id (UUID dans Capella). Avec B = ids de la base, N = ids de la nouvelle version :
- ajoutés = N \ B, supprimés = B \ N,
- modifiés = ids communs dont l'empreinte (type, nom, attributs, références, parent) change.

Pourquoi par id ? Kolovos et al. (2009) : la correspondance par identifiants statiques est la plus
fiable et la plus rapide quand l'outil les conserve — c'est le cas de Capella.

### Étape 5 – Règles d'incohérence
| Règle | Gravité | Exemple concret |
|---|---|---|
| `LEAK` | ERREUR | `AssetConfidential` présent dans le modèle des concepteurs |
| `XSD` | ERREUR | fichier non conforme |
| `ORPHAN` | ERREUR | l'incident SI1 visait « FunctionalChain 2 », supprimée dans M1'' |
| `TARGET-MODIFIED` | AVERT. | la donnée confidentielle d1 a été renommée → étiquette à revalider |
| `PROPAGATED-LABEL` | AVERT. | nouvelle donnée d2 transportée avec d1 → proposée confidentielle |
| `DANGLING-REF` | AVERT. | oe1 pointe encore vers os1 supprimé |
| `NEW-ELEMENT`, `MODIFIED` | INFO | changement hors périmètre sécurité |

Statut final : **COHÉRENT** (code 0), **À REVOIR** (1), **REJETÉ** (2).

### Étape 6 – Propagation (= « pas d'étiquetage manuel »)
On parcourt le graphe des références depuis chaque actif confidentiel (parcours en largeur,
distance ≤ 2). Tout **nouvel** élément atteint reçoit `AssetConfidential=true` avec
`origin="propagated"`. Principe de précaution : en cas de doute on classe haut ; l'analyste
confirme ou retire.
Exemple : d1 (confidentielle) ← ie1 (échange) → d2 (nouvelle). Distance d1→d2 = 2 → d2 étiquetée.

### Étape 7 – Report automatique (la réponse à « étape 6 »)
L'outil **réécrit le modèle p+1 de la version n+1** : annotations valides conservées,
orphelines retirées et mises en **quarantaine** (rien n'est perdu), étiquettes propagées ajoutées,
puis revalidation contre XSD p+1. Ce fichier sert d'entrée à l'itération suivante (testé).

### Pourquoi un fichier « overlay » pour Capella ?
On ne modifie pas le `.capella` : l'analyse de sécurité est dans un fichier séparé
(`SmokeDetector_M1.security.xml`) qui pointe vers les éléments Capella par leur UUID.
Avantages : Capella reste utilisable tel quel (intégration outil), le fichier sécurité est
stocké uniquement dans l'enclave p+1 (stockage confidentiel).

---

## 3. Ce qu'on a découvert dans les fichiers fournis

| Fichier | Différence avec M1 | Ce que dit l'outil |
|---|---|---|
| `SmokeDetector_M1.capella` | référence | COHÉRENT, 5/5 annotations reportées |
| `SmokeDetector_M1'.capella` | **+ fonction physique « Test »** + son allocation au composant « Physical System » | À REVOIR : 2 étiquettes proposées (Physical System est un actif confidentiel) |
| `SmokeDetector_M1''.capella` | **– « FunctionalChain 2 »** (niveau physique) + 15 éléments liés (implications, réalisation, traces) = 16 suppressions | REJETÉ : l'incident SI1 est orphelin → quarantaine, 4/5 reportées |
| `SmokeDetector_M1_leak.capella` | (construit par nous) une annotation collée dans le .capella | REJETÉ : fuite, rien n'est écrit |

Les fichiers fournis ne contiennent **aucune** info de sécurité : l'analyse de niveau p+1
(2 incidents, 3 actifs confidentiels) a été **créée par nous** dans l'overlay. Il faut le dire à l'oral.

---

## 4. Le code, fichier par fichier
| Fichier | Lignes | À comprendre |
|---|---|---|
| `confidcheck/xsd_interface.py` | ~175 | lecture XSD (include, extension, attributeGroup), vocabulaire, `compute_delta` |
| `confidcheck/model.py` | ~100 | XML → graphe : `id`, `kind` (xsi:type ou balise), `refs` (« #id »), `parent` |
| `confidcheck/engine.py` | ~370 | `run()` = étapes 1 à 7 ci-dessus, dans l'ordre et commentées |
| `confidcheck/report.py` | ~75 | affichage console, JSON, HTML |
| `tests/test_confidcheck.py` | 15 tests | un test par scénario + enchaînement d'itérations + « le .capella n'est jamais modifié » |
| `examples/mbca/` | | exemple simple : XSD p, XSD p+1, v1 enrichi, 5 versions v2 |
| `examples/capella/` | | fichiers fournis + XSD + overlay + cas de fuite |
| `tools/gen_capella_xsd.py` | | génère `capella_p.xsd` (68 métaclasses Capella) |

---

## 5. Comment TOUT vérifier soi-même (15 min)
```bash
cd confidcheck
python3 -m pip install lxml pytest
python3 -m pytest -q            # attendu : 15 passed
./run_demo.sh                    # 9 exécutions commentées
# ouvrir out/capella/SmokeDetector_M1''.report.html dans un navigateur
diff examples/capella/SmokeDetector_M1.capella "examples/capella/SmokeDetector_M1''.capella"
```
Vérifications manuelles conseillées :
1. Ouvrir `examples/mbca/model_v1_p1.xml` et `model_v2_add.xml` côte à côte, prédire le résultat
   **avant** de lancer l'outil, puis comparer.
2. Ouvrir `out/mbca/model_v2_add.enriched.xml` : d2 doit avoir `AssetConfidential="true"`.
3. Ouvrir `out/capella/SmokeDetector_M1''.quarantine.xml` : SI1 doit y être.
4. Ouvrir `SmokeDetector_M1'.capella` dans Capella 7 : il s'ouvre (on ne l'a pas touché).

Vérifications que j'ai faites : 15/15 tests OK ; sorties revalidées contre XSD p+1 ;
diff manuel des fichiers Capella confirmé (M1' = +2 éléments, M1'' = −16) ;
~10 ms par itération sur 452 éléments ; article compilé (aperçu local) sans erreur.

---

## 6. Répartition du travail à trois

| Rôle | Responsabilités | Fichiers | Doit savoir expliquer à l'oral |
|---|---|---|---|
| **A – Chef de projet / Moteur** (proposé : Smain) | planning, points d'avancement à chaque cours, moteur, overlay Capella, intégration | `engine.py`, `examples/capella/*.security.xml`, `run_demo.sh` | étapes 3-7, règles, propagation, résultats Capella |
| **B – Interface XSD / Modèles / Tests** | XSD p et p+1, exemple simple, chargement des modèles, tests | `xsd_interface.py`, `model.py`, `examples/mbca/`, `tests/` | delta XSD, fuite, diff par id, pourquoi les tests prouvent les critères |
| **C – Article / IHM / Biblio** | état de l'art, Overleaf LNCS, rapport HTML, Gantt, slides | `article/`, `report.py`, `gestion/` | Bell-LaPadula/Biba, état de l'art et limites, critères d'évaluation |

Règle d'équipe : **chacun relit le code des deux autres** (revue croisée) et sait faire tourner la démo seul.

### Jalons (passage à la phase suivante)
| Jalon | Fin de | Critère de passage |
|---|---|---|
| J1 Problématique validée | séance 1 | les 2 questions + 7 critères reformulés, validés par l'enseignant |
| J2 Spécification validée | séance 2 | architecture, format overlay, liste des règles, XSD de l'exemple simple |
| J3 Démo exemple simple | séance 4 | 5 scénarios MBCA OK, tests verts |
| J4 Résultats Capella | séance 5 | M1/M1'/M1'' analysés, tableau de résultats dans l'article |
| J5 Soutenance | séance 6 | article compilé sous Overleaf, slides, démo répétée 2 fois |

Diagramme de Gantt : `gestion/gantt.png` (modifiable via `gestion/gantt.py` si vous avez
plus ou moins de séances).

### Point de visibilité à chaque cours (modèle de 3 lignes)
- **Fait** depuis la dernière séance / **Prévu** pour la prochaine / **Blocages**.

---

## 7. L'article (Overleaf, template LNCS)
1. Overleaf → *New Project* → *Upload Project* → envoyer `article/main.tex` et `article/biblio.bib`.
2. Menu → Compiler = pdfLaTeX → *Recompile*. Overleaf fournit `llncs.cls` et `splncs04.bst`.
3. Remplacer « Prénom2 Nom2 » / « Prénom3 Nom3 » par vos noms.
Plan conforme aux attendus : besoin & problématique → état de l'art & limites → solution →
mise en œuvre & résultats (exemple simple + jeu fourni) → conclusion.

Note bibliographique : la slide cite « Nouar & al. – RE'21 ». La publication réelle est
Foisil, Kermarrec, El Hachem, **Naouar**, Voirin, *Towards the Integration of Cybersecurity Risk
Assessment into Model-based Requirements Engineering*, RE 2021 — c'est elle qui est citée.

---

## 8. Questions probables à l'oral (et réponses courtes)
- **Pourquoi l'outil est-il dans l'enclave p+1 et pas p ?** Il doit lire l'analyse de sécurité ;
  dans p ce serait un *read up*. Dans p+1 il lit p (autorisé) et n'écrit que p+1.
- **Que se passe-t-il si un concepteur supprime puis recrée un élément ?** Nouvel UUID → vu comme
  suppression + ajout. Limite assumée ; piste : correspondance par similarité (nom, type, voisins).
- **La propagation ne sur-étiquette-t-elle pas ?** Si, volontairement (précaution BLP) ;
  `origin="propagated"` permet à l'analyste de trier. Piste : pondérer par type de lien.
- **Pourquoi pas de validation XSD complète du .capella ?** Capella est défini en Ecore ;
  notre `capella_p.xsd` ne contient que le vocabulaire (suffisant pour le delta et la fuite).
  En production : export XSD depuis les .ecore.
- **Et avec plus de 2 niveaux ?** On enchaîne les paires (p, p+1), (p+1, p+2)…
- **Où est Biba ?** L'intégrité est assurée côté p+1 : la sortie est revalidée contre XSD p+1
  et une version p corrompue (fuite, ids dupliqués) n'est jamais fusionnée.
