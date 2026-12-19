# Textolab

Textolab est un outil à base de règles pour l'annotation sémantique automatique de textes, développé par Motasem Alrahabi (Sorbonne Université, ObTIC). Il prolonge la plateforme EXCOM-2 (Alrahabi, 2010), issue de la méthode d'exploration contextuelle : des marqueurs linguistiques, éventuellement précisés par des indices de leur contexte, déclenchent l'attribution d'étiquettes sémantiques (modalité, polarité, jugement, etc.).

Le traitement se fait en surface, sans analyse morphosyntaxique préalable. Les règles sont déclaratives et reposent sur des chaînes de caractères et des expressions régulières.

## Historique

- **2010 — EXCOM-2** : premier développement, dans le cadre de la thèse de doctorat de l'auteur (Université Paris-Sorbonne).
- **2022 — Textolab Java** : nouvelle version d'EXCOM-2, avec interface graphique. Elle reste disponible dans le dossier [`java/`](java/) et dans la release [java-2022](../../releases/tag/java-2022).
- **2026 — Textolab 1.0 (Python)** : réécriture en Python, segmentation en phrases commune aux fichiers XML-TEI et texte, annotation à la phrase, prise en compte de la négation. Le moteur de règles est appelé à s'enrichir de nouveaux mécanismes de contexte.

## Utilisation

### 1. Segmentation

Placer les fichiers `.xml` ou `.txt` dans `input/`, puis lancer :

```
python segmenteur.py
```

Les fichiers segmentés sont écrits dans `output_segmented/` :
- XML-TEI : chaque phrase des `<p>` est entourée d'un élément `<s>` ; les éléments internes (`<hi>`, `<persName>`, `<note>`…) sont conservés et une phrase n'est jamais coupée à l'intérieur d'un élément ;
- texte : une phrase par ligne, une ligne vide entre les paragraphes.

Les règles de découpe sont modifiables sans toucher au code :
- `resources/separateursTypo.txt` : signes qui terminent une phrase ;
- `resources/signesIgnores.txt` : passages où ces signes ne coupent pas (abréviations, nombres, adresses, etc.).

Dépendances : `pip install -r requirements.txt`

### 2. Annotation

```
python annotateur.py                  # demande le dossier : 1 = ./input, 2 = ./output_segmented
python annotateur.py ./mon_dossier    # ou des dossiers / fichiers donnés en argument
```

Chaque phrase (ligne d'un `.txt`, ou élément `<s>` d'un XML-TEI segmenté) est confrontée aux expressions régulières de l'ontologie.

Ressources, dans `resources/` :
- `ontology.csv` : une ligne par marqueur, `annotation;regex` ou `annotation;regex;non` (le 3e champ facultatif désactive la recherche de négation pour ce marqueur). Les noms d'annotation sont hiérarchiques, niveaux séparés par des points : `Ontologie.Pos_Beaute` ;
- `negation_declencheurs_*.txt`, `negation_coupe_portee_*.txt`, `negation_double_*.txt`, `negation_inverseurs_*.txt` : une regex par ligne, puis une tabulation et sa description.

Négation : un marqueur précédé d'un déclencheur (« ne… pas », « aucun »…) dans les six mots qui précèdent, sans coupe-portée (« mais », virgule…) ni double négation (« pas sans »), sort avec le suffixe `_NOT`. Un inverseur placé juste après (« disparaît », « diminue ») inverse le résultat. Ces réglages se trouvent en tête du script (`NEGATION`, `PORTEE_MOTS`, `PORTEE_INVERSEURS`).

Sorties :
- `output_annotated/` : fichiers annotés. En texte, une phrase par ligne suivie d'une tabulation et de ses étiquettes ; en XML-TEI, un attribut `@ana` sur chaque `<s>` (un pointeur par occurrence) et la taxonomie de l'ontologie ajoutée au `teiHeader` ;
- `results/results.txt` : chaque passage trouvé, encadré par `|…|` ;
- `results/results.csv` : une ligne par phrase, nombre d'occurrences par étiquette ;
- `results/output_average.csv` : totaux par fichier.

Exemple de sortie texte :

```
M. Jean Richepin, avec une audace qui ne déplaît pas, a sauté dans le réel à pieds joints, […]	#Ontologie.Neg_Deplaire_NOT #Ontologie.Pos_Courage
```

Les fichiers déjà annotés peuvent être réannotés : les nouvelles étiquettes s'ajoutent aux anciennes.

## Applications

Depuis 2010, EXCOM-2 puis Textolab ont servi à annoter des corpus très divers, en français et en arabe : discours rapporté et citations (presse, textes multilingues), phrases spéculatives dans la littérature biomédicale, concepts philosophiques (Bergson), jugement critique et valeur littéraire dans la critique du XIXe siècle et dans l'*Histoire naturelle* de Buffon, ironie et style polémique (controverses théâtrales, correspondances de Voltaire, de Ponge et Paulhan), anecdotes dans le discours critique sur Molière, rapports d'étudiants en médecine, ou encore réception du Salon de 1874 et de la première exposition impressionniste. Depuis 2022, Textolab a notamment servi à l'étude de la réception de Jean Richepin, où il est comparé à des grands modèles de langue. La liste des publications se trouve sur [la page de l'auteur](https://scholar.google.com/citations?user=tzCxc40AAAAJ).

## Référence

Alrahabi, Motasem, *EXCOM-2 : plateforme d'annotation automatique de catégories sémantiques. Conception, modélisation et réalisation informatique. Application à la catégorisation des citations en français et en arabe*, thèse de doctorat, Université Paris-Sorbonne, 2010.

Guide détaillé de la version Java : [ici](https://docs.google.com/document/d/e/2PACX-1vSypiNyWROYBjvc3LmsMTzLJZAw3zqjIJjnV7iV_i-ihisRfp_QMusgwZwCfPO3-vF2uX-nnZ_YsA6W/pub).
