import os
import sys
import regex as re
#import Levenshtein  # pour une future recherche par similarité de Levenshtein

from tqdm import tqdm
from collections import defaultdict
import pandas as pd
from lxml import etree

# Recherche stricte ou par similarité de Levenshtein (pas encore implémenté)
similarity = False

# --- Négation ---
# True : chaque marqueur trouvé sous une négation sort avec le suffixe _NOT (ex. Ontologie.Neg_Accusation_NOT).
# False : comportement d'avant, la négation est ignorée.
# Ligne par ligne : 3e champ facultatif d'ontology.csv (colonne Negation du tableur) ; vide ou « oui » = négation cherchée, « non » = jamais.
NEGATION = True
SUFFIXE_NEG = "_NOT"
PORTEE_MOTS = 6            # nombre de mots regardés avant le marqueur (la recherche s'arrête aussi au premier coupe-portée)
PORTEE_INVERSEURS = 3      # nombre de mots regardés après le marqueur pour les inverseurs (« le bonheur disparaît »)
negation_folder = "./resources/"

# dossier à annoter : demandé au lancement (Entrée = ./output_segmented),
# sauf si des dossiers ou fichiers sont donnés en argument (ex. python annotateur.py ./input)
# On peut aussi donner des fichiers, où qu'ils soient (ex. python annotateur.py C:/Users/moi/Downloads/texte.txt)
if len(sys.argv) > 1:
    input_folder = None  # les fichiers et dossiers viennent de la ligne de commande
else:
    choix = input("Annoter quel dossier ? 1 = ./input   ou bien  2 = ./output_segmented : ").strip()
    input_folder = "./input" if choix == "1" else "./output_segmented"
    print(f"Dossier annoté : {input_folder}")
output_folder = "./results/"
output_annotated_folder = "./output_annotated/"

# Load ontology list
# Une ligne par marqueur : annotation;regex  ou  annotation;regex;non  (3e champ facultatif : colonne Negation)
ontology_file = "./resources/ontology.csv"  # nom du fichier à personnaliser selon le projet
ontology = []  # liste de (regex compilée, annotation, négation à chercher ou non)
with open(ontology_file, encoding="utf-8-sig") as f:
    for num, ligne in enumerate(f, 1):
        ligne = ligne.rstrip("\r\n")
        if not ligne.strip() or ";" not in ligne:
            continue
        annotation, motif = ligne.split(";", 1)
        chercher_negation = True
        drapeau = re.search(r";(oui|non|)\s*$", motif, re.IGNORECASE)
        if drapeau:
            chercher_negation = drapeau.group(1).lower() != "non"
            motif = motif[:drapeau.start()]
        if not motif.strip():
            continue  # ligne désactivée (regex vide) : ignorée
        try:
            ontology.append((re.compile(motif), annotation.strip(), chercher_negation))
        except re.error as e:
            print(f"Regex invalide ignorée, ligne {num} d'ontology.csv : {motif} ({e})")
base_labels = sorted(set(a for _, a, _ in ontology))
annotation_labels = sorted(base_labels + ([a + SUFFIXE_NEG for a in base_labels] if NEGATION else []))


def charger_liste(motif_fichier):
    """Lit les fichiers resources/negation_*.txt : une regex par ligne, puis TAB et la description ; # = commentaire."""
    import glob
    entrees = []
    for chemin in sorted(glob.glob(os.path.join(negation_folder, motif_fichier))):
        with open(chemin, encoding="utf-8") as f:
            for ligne in f:
                if not ligne.strip() or ligne.startswith("#"):
                    continue
                motif, _, description = ligne.rstrip("\n").partition("\t")
                if not motif:
                    continue
                entrees.append((motif, description.lower()))
    return entrees


def compiler(motif, debut_de_mot=True):
    """Le déclencheur doit commencer au début d'un mot (« ne » ne doit pas être trouvé dans « une »)."""
    return re.compile((r"(?<![\w’'-])(?:" if debut_de_mot else "(?:") + motif + ")", re.IGNORECASE)


if NEGATION:
    # déclencheurs : seuls ceux qui inversent (pas les atténuateurs peu / mal / moins, ni l'hypothèse ou la question en arabe)
    declencheurs = [compiler(m) for m, d in charger_liste("negation_declencheurs_*.txt")
                    if "inverse" in d or d.strip() == "negation"]
    coupe_portee = [re.compile(m, re.IGNORECASE) for m, d in charger_liste("negation_coupe_portee_*.txt")]
    double_negation = [compiler(m) for m, d in charger_liste("negation_double_*.txt")]
    inverseurs = [compiler(m) for m, d in charger_liste("negation_inverseurs_*.txt") if "inverse" in d]
    print(f"Négation : {len(declencheurs)} déclencheurs, {len(coupe_portee)} coupe-portée, "
          f"{len(double_negation)} doubles négations, {len(inverseurs)} inverseurs")
    if not declencheurs:
        print("Attention : aucun déclencheur trouvé dans resources/negation_declencheurs_*.txt, la négation ne sera jamais détectée")


def est_niee(text, debut, fin):
    """Le marqueur text[debut:fin] est-il nié ?
    1. On prend le texte à gauche du marqueur et on le coupe au dernier coupe-portée (mais, virgule, pourtant...).
    2. On garde au plus PORTEE_MOTS mots.
    3. Un déclencheur dans cette zone = nié, sauf double négation (« pas sans »).
    4. Un inverseur juste après le marqueur (« disparaît », « diminue ») inverse le résultat.
    Un marqueur qui contient lui-même un déclencheur (« pas clair », « ne disait-il pas ») n'est jamais nié une seconde fois."""
    if any(d.search(text[debut:fin]) for d in declencheurs):
        return False
    gauche = text[:debut]
    coupure = 0
    for motif in coupe_portee:
        for m in motif.finditer(gauche):
            coupure = max(coupure, m.end())
    mots = gauche[coupure:].split()
    zone = " ".join(mots[-PORTEE_MOTS:]) + " " if mots else ""
    niee = any(d.search(zone) for d in declencheurs) and not any(d.search(zone) for d in double_negation)
    droite = " ".join(text[fin:].split()[:PORTEE_INVERSEURS])
    if droite and any(i.search(" " + droite) for i in inverseurs):
        niee = not niee
    return niee


os.makedirs(output_folder, exist_ok=True)
# Liste des phrases annotées, avec les correspondances encadrées par |...|
file_output_txt = open(os.path.join(output_folder, "results.txt"), "w", encoding="utf-8")


# --- Annotation TEI : @ana et taxonomie ---
# Les noms d'ontology.csv donnent le chemin complet, niveaux séparés par des points : Ontology.Evaluation.Appreciation
# xml:id = ce nom complet ; dans ana, le pointeur s'écrit #Ontology.Evaluation.Appreciation
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"
INDENTATION = "  "


def xml_id(nom):
    """Identifiant xml:id à partir du nom complet de l'ontologie, tel quel (points et accents permis).
    Seuls les caractères interdits dans un xml:id sont remplacés par _ ;
    si le premier caractère n'est ni une lettre ni _ (un chiffre par exemple), on ajoute _ devant."""
    ident = re.sub(r"[^\p{L}\p{Nd}\p{Mn}\p{Mc}._\-·]", "_", str(nom).strip())
    if not re.match(r"[\p{L}_]", ident):
        ident = "_" + ident
    return ident


# pointeur ana de chaque annotation
annotation_pointers = {a: "#" + xml_id(a) for a in annotation_labels}
for ident in {p for p in annotation_pointers.values() if list(annotation_pointers.values()).count(p) > 1}:
    print(f"Attention : plusieurs noms de l'ontologie donnent le même identifiant {ident}")

# Taxonomie reconstruite à partir d'ontology.csv (dans l'ordre du fichier), niveaux intermédiaires compris :
# liste de (chemin, chemin du parent, libellé du dernier niveau)
taxonomy_entries = {}
for label in dict.fromkeys([a for _, a, _ in ontology] + ([a + SUFFIXE_NEG for _, a, _ in ontology] if NEGATION else [])):
    niveaux = str(label).strip().split(".")
    for i in range(1, len(niveaux) + 1):
        chemin = ".".join(niveaux[:i])
        parent = ".".join(niveaux[:i - 1]) if i > 1 else None
        taxonomy_entries.setdefault(chemin, (parent, niveaux[i - 1]))


def nom_local(element):
    return etree.QName(element).localname if isinstance(element.tag, str) else None


def premier_enfant(parent, nom):
    for enfant in parent:
        if nom_local(enfant) == nom:
            return enfant
    return None


def profondeur(element):
    return sum(1 for _ in element.iterancestors())


def ajouter_taxonomie(tree):
    """Écrit la taxonomie de l'ontologie dans teiHeader/encodingDesc/classDecl/taxonomy.
    Ajoute seulement les catégories manquantes : celles déjà présentes ne sont jamais supprimées."""
    root = tree.getroot()
    ns = etree.QName(root).namespace
    tag = (lambda nom: f"{{{ns}}}{nom}") if ns else (lambda nom: nom)
    nouveaux = []  # éléments créés directement sous un élément existant (pour l'indentation)

    def inserer(parent, element, apres=None, position=None):
        """Insère un nouvel élément en gardant l'indentation des frères."""
        if position is not None:
            parent.insert(position, element)
            element.tail = parent.text
        elif apres is not None:
            apres.addnext(element)
            element.tail = apres.tail
        elif len(parent):
            dernier = parent[-1]
            dernier.addnext(element)
            element.tail = dernier.tail
            if parent.text and not parent.text.strip():
                dernier.tail = parent.text
        else:
            parent.append(element)
        nouveaux.append(element)
        return element

    header = premier_enfant(root, "teiHeader")
    if header is None:
        print("Attention : pas de teiHeader, il est créé (sans fileDesc)")
        header = inserer(root, etree.Element(tag("teiHeader")), position=0)

    taxonomy = None  # créée seulement si nécessaire

    def trouver_taxonomie():
        nonlocal taxonomy
        if taxonomy is not None:
            return taxonomy
        encoding = premier_enfant(header, "encodingDesc")
        if encoding is None:  # encodingDesc créé juste après fileDesc
            file_desc = premier_enfant(header, "fileDesc")
            encoding = etree.Element(tag("encodingDesc"))
            if file_desc is not None:
                inserer(header, encoding, apres=file_desc)
            else:
                inserer(header, encoding, position=0)
        class_decl = premier_enfant(encoding, "classDecl")
        if class_decl is None:
            class_decl = inserer(encoding, etree.Element(tag("classDecl")))
        taxonomy = premier_enfant(class_decl, "taxonomy")
        if taxonomy is None:
            taxonomy = inserer(class_decl, etree.Element(tag("taxonomy")))
        return taxonomy

    # catégories déjà déclarées dans le fichier (quelle que soit leur taxonomie)
    existantes = {e.get(XML_ID): e for e in root.iter() if nom_local(e) == "category" and e.get(XML_ID)}
    for chemin, (parent_chemin, libelle) in taxonomy_entries.items():
        ident = xml_id(chemin)
        if ident in existantes:
            continue
        parent = existantes[xml_id(parent_chemin)] if parent_chemin else trouver_taxonomie()
        category = etree.Element(tag("category"))
        category.set(XML_ID, ident)
        etree.SubElement(category, tag("catDesc")).text = libelle
        if parent in nouveaux or any(a in nouveaux for a in parent.iterancestors()):
            parent.append(category)  # parent créé dans ce même passage : indenté avec lui
        else:
            inserer(parent, category)
        existantes[ident] = category

    # indentation des seuls éléments ajoutés (le reste du fichier n'est pas touché)
    for element in nouveaux:
        if not any(a in nouveaux for a in element.iterancestors()):
            etree.indent(element, space=INDENTATION, level=profondeur(element))


def annotate(text, filename, counts_dict):
    """Applique toutes les regex de l'ontologie à un texte.
    Renvoie le nombre d'occurrences par annotation pour ce texte (annotation_NOT pour les occurrences niées)."""
    annotation_counts = defaultdict(int)
    for regex, annotation, chercher_negation in ontology:
        try:
            # finditer donne toutes les correspondances (findall renvoie des tuples si la regex a des groupes)
            par_etiquette = defaultdict(list)
            for m in regex.finditer(text):
                niee = NEGATION and chercher_negation and est_niee(text, m.start(), m.end())
                par_etiquette[annotation + SUFFIXE_NEG if niee else annotation].append(m.span())
            for etiquette, spans in par_etiquette.items():
                n = len(spans)
                annotation_counts[etiquette] += n
                counts_dict[filename][etiquette] += n
                # passages trouvés entre |barres| (seulement ceux de cette étiquette)
                morceaux, pos = [], 0
                for d, f in spans:
                    morceaux += [text[pos:d], "|", text[d:f], "|"]
                    pos = f
                modified_text = "".join(morceaux) + text[pos:]
                file_output_txt.write(f"{filename}\t{etiquette}\t{modified_text}\n")
        except re.error as e:
            print(f"Regex Error: {e}")
            print(f"Regex: {regex.pattern}")
            print(f"Sentence: {text}")
    return annotation_counts


def pointeurs_ana(annotation_counts):
    """Un pointeur par occurrence : une catégorie trouvée trois fois apparaît trois fois."""
    return " ".join(" ".join([annotation_pointers[a]] * n) for a, n in annotation_counts.items())


# Annotations déjà présentes à la fin d'une ligne de .txt : <TAB>#Cat1 #Cat2...
ANNOTATIONS_TXT = re.compile(r"\t(#\S+(?: #\S+)*)\s*$")


# Traiter du texte:
def process_txt(file_path, filename, counts_dict, output_rows, output_rows_average):
    lignes_annotees = []
    with open(file_path, "r", encoding="utf-8") as file:
        # ici je choisis la ligne comme espace de recherche, mais on pourrait plus tard prendre paragraphe ou texte:
        for line in file:
            ligne = line.rstrip("\n")
            # séparer la phrase des annotations déjà présentes (réannotation)
            deja = ANNOTATIONS_TXT.search(ligne)
            phrase = ligne[:deja.start()] if deja else ligne
            text = phrase.strip()
            if text:
                annotation_counts = annotate(text, filename, counts_dict)
                output_rows.append({'File': filename, 'Sentence': text,
                                    **{a: annotation_counts.get(a, 0) for a in annotation_labels}})
                if annotation_counts:  # les nouvelles annotations s'ajoutent à la suite des anciennes
                    anciennes = deja.group(1) + " " if deja else ""
                    ligne = f"{phrase.rstrip()}\t{anciennes}{pointeurs_ana(annotation_counts)}"
            lignes_annotees.append(ligne)  # phrase sans annotation et ligne vide : inchangées
    output_rows_average.append({'File': filename,
                                **{a: counts_dict[filename][a] for a in annotation_labels}})

    # Fichier .txt annoté : phrase<TAB>#Ontology.Evaluation.Appreciation ...
    os.makedirs(output_annotated_folder, exist_ok=True)
    with open(os.path.join(output_annotated_folder, filename), "w", encoding="utf-8") as sortie:
        sortie.write("\n".join(lignes_annotees) + "\n")


# Traiter du xml
# c'est mieux de convertir les fichiers au format voulu, comme tei ariane, avant de les traiter ici
# Ou sinon: adapter le xpath ci-après (et la sortie aussi en cas d'indexation sur ariane).
def process_xml(file_path, filename, counts_dict, output_rows, output_rows_average):
    tree = etree.parse(file_path)
    root = tree.getroot()
    try:
        #elements = root.xpath("/*[local-name()='TEI' and namespace-uri()='http://www.tei-c.org/ns/1.0']//*[local-name()='div']/*/*")
        #elements = root.xpath("//body//p")  # pour le corpus Chapitres

        # pour n'annoter que les phrases (utile pex pour ignorer salute, l, signed, note, bibl, )
        elements = root.xpath("//*[local-name()='body']//*[local-name()='s']")
    except etree.XPathEvalError as xpath_error:
        print(f"XPath Error in {file_path}: {xpath_error}")
        return  # Skip processing this file due to XPath error

    for element in elements:
        # itertext() récupère tout le texte de la phrase, y compris celui des éléments enfants
        # (ex. <s>Il a vu <persName>Marie</persName> hier.</s>) ; les espaces multiples sont normalisés.
        text = " ".join("".join(element.itertext()).split())
        if not text:
            continue

        annotation_counts = annotate(text, filename, counts_dict)

        # Ajouter les annotations à l'élément : @ana TEI, un pointeur par occurrence, sans score ni cert.
        # Réannotation : les nouveaux pointeurs s'ajoutent à la suite des anciens ; les autres attributs ne sont pas touchés.
        if annotation_counts:
            anciens = element.get("ana")
            nouveaux = pointeurs_ana(annotation_counts)
            element.set("ana", f"{anciens} {nouveaux}" if anciens and anciens.strip() else nouveaux)

        output_rows.append({'File': filename, 'Sentence': text,
                            **{a: annotation_counts.get(a, 0) for a in annotation_labels}})

    # Taxonomie recopiée dans le teiHeader, pour que chaque fichier annoté reste autonome
    ajouter_taxonomie(tree)

    # Write the modified XML to the output folder
    modified_xml_path = os.path.join(output_annotated_folder, filename)
    os.makedirs(output_annotated_folder, exist_ok=True)  # s'il n'existe pas, le créer
    tree.write(modified_xml_path, encoding="utf-8", xml_declaration=True)

    output_rows_average.append({'File': filename,
                                **{a: counts_dict[filename][a] for a in annotation_labels}})


# Traverse the Corpus directory
counts_dict = defaultdict(lambda: defaultdict(int))
output_rows = []
output_rows_average = []
# liste des fichiers à annoter : un dossier donne tous ses fichiers (sans les sous-dossiers), un fichier se donne lui-même
file_list = []
for entree in (sys.argv[1:] if input_folder is None else [input_folder]):
    if os.path.isdir(entree):
        file_list += [os.path.join(entree, f) for f in sorted(os.listdir(entree))]
    else:
        file_list.append(entree)
# nouveau traitement : on vide ./output_annotated (sauf si on réannote des fichiers qui s'y trouvent) ;
# results.csv, results.txt et output_average.csv sont de toute façon réécrits
sortie = os.path.abspath(output_annotated_folder)
if os.path.isdir(sortie) and not any(os.path.abspath(f).startswith(sortie + os.sep) for f in file_list):
    for ancien in os.listdir(sortie):
        if os.path.isfile(os.path.join(sortie, ancien)):
            os.remove(os.path.join(sortie, ancien))
with tqdm(total=len(file_list), desc="Processing files", dynamic_ncols=True) as pbar:
    for file_path in file_list:
        filename = os.path.basename(file_path)
        if filename.endswith(".txt"):
            process_txt(file_path, filename, counts_dict, output_rows, output_rows_average)
        elif filename.endswith(".xml"):
            process_xml(file_path, filename, counts_dict, output_rows, output_rows_average)
        pbar.set_postfix({"File": filename[:30]})
        pbar.update(1)

file_output_txt.close()


# Une ligne par phrase, avec le nombre d'occurrences par annotation
output_file = os.path.join(output_folder, "results.csv")
pd.DataFrame(output_rows).to_csv(output_file, sep="\t", index=False, encoding='utf-8')

# Totaux par fichier (le nom "average" est conservé pour compatibilité, mais ce sont des sommes)
output_file_average = os.path.join(output_folder, "output_average.csv")
output_average_df = pd.DataFrame(output_rows_average)
output_average_df.to_csv(output_file_average, sep="\t", index=False, encoding='utf-8')  # csv normal, non transposé
#Same results but transposed:
#transposed_output_average_df = output_average_df.T.reset_index()
#transposed_output_average_file = os.path.join(output_folder, "output_average_transposed.csv")
#transposed_output_average_df.to_csv(transposed_output_average_file, sep="\t", index=False, header=None, encoding='utf-8')

print("\nDone!")
