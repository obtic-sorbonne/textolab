'''
Segmentation en phrases des fichiers XML TEI et des fichiers texte (.txt).
- .xml -> .xml : chaque phrase des paragraphes est entourée d'un élément <s>
- .txt -> .txt : une phrase par ligne, une ligne vide entre les paragraphes (voir PARAGRAPHE_TXT)
Les mêmes règles de découpe s'appliquent aux deux formats.

Chaque phrase est entourée d'un vrai élément <s> (dans l'espace de noms TEI)

Règles :
- resources/signesIgnores.txt : passages où . ; ! ? … ne doivent PAS couper (abréviations, citations, nombres...)
- resources/separateursTypo.txt : signes qui coupent les phrases

Les éléments à l'intérieur des paragraphes (<hi>, <persName>, <note>...) sont conservés tels quels.
Une phrase n'est jamais coupée à l'intérieur d'un élément.

À faire : améliorer la couverture des abréviations du nouveau corpus (fichier signesIgnores).
Les références bibliographiques et les titres ?
'''

import os
import sys
import regex
from lxml import etree

# entrée : ./input par défaut, ou les fichiers et dossiers donnés en argument, où qu'ils soient
# (ex. python segmenteur.py C:/Users/moi/Downloads/texte.txt D:/corpus) ; la sortie va toujours dans ./output_segmented
input_folder = "./input"
output_folder = "./output_segmented"
entrees = sys.argv[1:] or [input_folder]
resources_folder = "./resources"

# Éléments TEI dont le contenu est découpé en phrases
ELEMENTS_A_SEGMENTER = {"p"}
# Éléments gardés en bloc, sans tenir compte de leur ponctuation (une note ne coupe pas la phrase qui l'entoure)
ELEMENTS_OPAQUES = {"note", "bibl", "figure", "formula", "graphic"}
# Fichiers .txt : "ligne" = chaque ligne est un paragraphe ;
# "bloc" = les paragraphes sont séparés par une ligne vide (pour les textes où une phrase peut continuer à la ligne suivante)
PARAGRAPHE_TXT = "ligne"
# Feuille de style ajoutée en tête de fichier (None pour ne rien ajouter)
FEUILLE_DE_STYLE = "../../Teinte/tei2html.xsl"

# Les signes protégés sont remplacés par des caractères privés (même longueur : les positions restent valables)
SIGNES_PROTEGES = ".;!?…·؟؛"
TABLE_PROTECTION = str.maketrans({c: chr(0xE000 + i) for i, c in enumerate(SIGNES_PROTEGES)})
CAR_OPAQUE = "￼"  # représente un élément opaque ou un commentaire dans le texte à analyser


def charger_regex(nom_fichier):
    motifs = []
    with open(os.path.join(resources_folder, nom_fichier), 'r', encoding='utf-8') as f:
        for ligne in f:
            ligne = ligne.strip()
            if not ligne or ligne.startswith('#'):
                continue
            try:
                motifs.append(regex.compile(ligne))
            except regex.error as e:
                print(f"Regex invalide ignorée dans {nom_fichier} : {ligne} ({e})")
    return motifs


signesIgnores = charger_regex('signesIgnores.txt')
separateurs = charger_regex('separateursTypo.txt')


def nom_local(el):
    return etree.QName(el).localname if isinstance(el.tag, str) else None


def est_opaque(el):
    # commentaires, instructions de traitement et éléments de ELEMENTS_OPAQUES
    return not isinstance(el.tag, str) or nom_local(el) in ELEMENTS_OPAQUES


def normaliser(texte):
    return regex.sub(r'\s+', ' ', texte or '')


def texte_visible(el):
    """Texte d'un élément tel que vu par les regex (les éléments opaques internes valent un seul caractère)."""
    parts = [el.text or '']
    for enfant in el:
        parts.append(CAR_OPAQUE if est_opaque(enfant) else texte_visible(enfant))
        parts.append(enfant.tail or '')
    return ''.join(parts)


def aplatir(paragraphe):
    """Découpe le contenu du paragraphe en morceaux (début, fin, objet), objet étant du texte ou un élément enfant."""
    morceaux, plat, pos = [], [], 0

    def ajouter(objet, representation):
        nonlocal pos
        if representation:
            morceaux.append((pos, pos + len(representation), objet))
            plat.append(representation)
            pos += len(representation)

    t = normaliser(paragraphe.text)
    ajouter(t, t)
    for enfant in paragraphe:
        ajouter(enfant, CAR_OPAQUE if est_opaque(enfant) else normaliser(texte_visible(enfant)) or CAR_OPAQUE)
        t = normaliser(enfant.tail)
        ajouter(t, t)
    return ''.join(plat), morceaux


def trouver_coupures(plat, morceaux):
    # 1. protéger les signes qui ne terminent pas une phrase
    protege = plat
    for motif in signesIgnores:
        protege = motif.sub(lambda m: m.group(0).translate(TABLE_PROTECTION), protege)

    # 2. repérer les séparateurs
    coupures = set()
    for motif in separateurs:
        for m in motif.finditer(protege):
            coupures.add(m.end())

    # 3. ne jamais couper à l'intérieur d'un élément : reporter la coupure à la fin de l'élément
    elements = [(d, f) for d, f, o in morceaux if not isinstance(o, str)]
    resultat = set()
    for c in coupures:
        for d, f in elements:
            if d < c < f:
                c = f
        # une note (ou un autre élément opaque) collée après le point reste dans la phrase qui précède
        while c < len(plat) and plat[c] == CAR_OPAQUE:
            c += 1
        resultat.add(c)
    return sorted(c for c in resultat if 0 < c < len(plat))


def extraire(morceaux, a, b):
    """Liste des textes et éléments contenus entre les positions a et b."""
    items = []
    for d, f, objet in morceaux:
        if f <= a or d >= b:
            continue
        if isinstance(objet, str):
            items.append(objet[max(a, d) - d:min(b, f) - d])
        else:
            items.append(objet)
    return items


def ajouter(conteneur, item):
    """Ajoute du texte ou un élément à la fin d'un conteneur XML (en gérant text/tail)."""
    if isinstance(item, str):
        if not item:
            return
        if len(conteneur):
            dernier = conteneur[-1]
            dernier.tail = (dernier.tail or '') + item
        else:
            conteneur.text = (conteneur.text or '') + item
    else:
        item.tail = None
        conteneur.append(item)


def segmenter_paragraphe(paragraphe):
    # déjà segmenté : on ne touche à rien
    if any(nom_local(e) == 's' for e in paragraphe.iter()):
        return 0
    plat, morceaux = aplatir(paragraphe)
    if not regex.search(r'[\p{L}\p{N}]', plat):
        return 0

    # positions où l'on peut retirer des espaces (seulement dans le texte, pas dans les éléments)
    est_texte = [False] * len(plat)
    for d, f, objet in morceaux:
        if isinstance(objet, str):
            est_texte[d:f] = [True] * (f - d)

    bornes = [0] + trouver_coupures(plat, morceaux) + [len(plat)]
    phrases = []
    for a, b in zip(bornes, bornes[1:]):
        while a < b and plat[a] == ' ' and est_texte[a]:
            a += 1
        while b > a and plat[b - 1] == ' ' and est_texte[b - 1]:
            b -= 1
        if a < b:
            phrases.append((a, b))

    # reconstruire le paragraphe : <s> + espaces entre les phrases
    paragraphe.text = None
    for enfant in list(paragraphe):
        paragraphe.remove(enfant)
    qname = etree.QName(etree.QName(paragraphe).namespace, 's') if etree.QName(paragraphe).namespace else 's'
    precedent = 0
    for i, (a, b) in enumerate(phrases):
        entre = extraire(morceaux, precedent, a)
        if i > 0 and all(isinstance(x, str) and not x.strip() for x in entre):
            entre = ['\n']  # une phrase par ligne, comme avant
        for item in entre:
            ajouter(paragraphe, item)
        s = etree.Element(qname)
        for item in extraire(morceaux, a, b):
            ajouter(s, item)
        ajouter(paragraphe, s)
        precedent = b
    for item in extraire(morceaux, precedent, len(plat)):
        ajouter(paragraphe, item)
    return len(phrases)


def ajouter_feuille_de_style(tree):
    if not FEUILLE_DE_STYLE:
        return
    racine = tree.getroot()
    for frere in racine.itersiblings(preceding=True):
        if isinstance(frere, etree._ProcessingInstruction) and frere.target == 'xml-stylesheet':
            return  # déjà présente
    racine.addprevious(etree.ProcessingInstruction(
        'xml-stylesheet', f'type="text/xsl" href="{FEUILLE_DE_STYLE}"'))


def process_file(input_file_path, output_file_path):
    try:
        tree = etree.parse(input_file_path)
    except etree.XMLSyntaxError as e:
        print(f"Erreur de parsing dans {input_file_path}: {e}")
        return 0

    nb_phrases = 0
    for el in tree.getroot().iter():
        if nom_local(el) in ELEMENTS_A_SEGMENTER:
            nb_phrases += segmenter_paragraphe(el)

    ajouter_feuille_de_style(tree)
    tree.write(output_file_path, encoding='utf-8', xml_declaration=True)
    return nb_phrases


def segmenter_texte(texte):
    """Découpe un texte brut en phrases, avec exactement les mêmes règles que pour le XML."""
    plat = normaliser(texte).strip()
    if not regex.search(r'[\p{L}\p{N}]', plat):
        return []
    bornes = [0] + trouver_coupures(plat, [(0, len(plat), plat)]) + [len(plat)]
    return [plat[a:b].strip() for a, b in zip(bornes, bornes[1:]) if plat[a:b].strip()]


def process_txt_file(input_file_path, output_file_path):
    """Fichier texte en entrée -> fichier texte en sortie : une phrase par ligne, une ligne vide entre les paragraphes."""
    with open(input_file_path, 'r', encoding='utf-8') as f:
        contenu = f.read()
    if PARAGRAPHE_TXT == "bloc":
        paragraphes = regex.split(r'\n\s*\n', contenu)   # paragraphes séparés par une ligne vide
    else:
        paragraphes = contenu.splitlines()               # chaque ligne est un paragraphe
    blocs = [segmenter_texte(p) for p in paragraphes]
    blocs = [b for b in blocs if b]
    with open(output_file_path, 'w', encoding='utf-8') as f:
        f.write('\n\n'.join('\n'.join(phrases) for phrases in blocs) + '\n')
    return sum(len(b) for b in blocs)


def main():
    os.makedirs(output_folder, exist_ok=True)
    fichiers = []  # un dossier donne tous ses fichiers (sans les sous-dossiers), un fichier se donne lui-même
    for entree in entrees:
        if os.path.isdir(entree):
            fichiers += [os.path.join(entree, f) for f in sorted(os.listdir(entree))]
        else:
            fichiers.append(entree)
    # nouveau traitement : on vide ./output_segmented (sauf si on segmente des fichiers qui s'y trouvent)
    sortie = os.path.abspath(output_folder)
    if not any(os.path.abspath(f).startswith(sortie + os.sep) for f in fichiers):
        for ancien in os.listdir(sortie):
            if os.path.isfile(os.path.join(sortie, ancien)):
                os.remove(os.path.join(sortie, ancien))
    for chemin_entree in fichiers:
        filename = os.path.basename(chemin_entree)
        chemin_sortie = os.path.join(output_folder, filename)
        if filename.endswith(".xml"):
            nb = process_file(chemin_entree, chemin_sortie)
        elif filename.endswith(".txt"):
            nb = process_txt_file(chemin_entree, chemin_sortie)
        else:
            continue
        print(f"Traitement terminé pour {filename} ({nb} phrases)")


if __name__ == "__main__":
    main()