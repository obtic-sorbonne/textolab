"""
Interface graphique minimale de textolab : un ruban de quatre boutons.
  Open       : choisir un ou plusieurs fichiers .txt ou .xml, où qu'ils soient (pour tout un dossier : l'ouvrir,
               puis Ctrl+A) ; rien n'est copié, les fichiers choisis sont traités sur place et ne sont pas modifiés
  Segment?   : facultatif ; lance segmenteur.py sur les fichiers choisis (sortie dans ./output_segmented/)
  Annotate   : lance annotateur.py sur les fichiers segmentés si Segment? a réussi depuis le dernier Open,
               sinon sur les fichiers choisis
  Sans Open, Segment? et Annotate travaillent comme avant sur ./input/ et ./output_segmented/.
  Results    : ouvre la base des annotations results/base.html, faite par base.py
               (elle est refaite à la fin de chaque annotation, mais ne s'ouvre qu'avec ce bouton)
Sous les boutons : une barre de progression (fichiers traités, temps restant estimé).
Ce fichier est indépendant : segmenteur.py et annotateur.py restent utilisables seuls.
À placer dans le même dossier que les deux scripts. Lancement : python interface.py
"""

import os
import sys
import platform
import subprocess
import threading
import time
import re
import codecs
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

DOSSIER = os.path.dirname(os.path.abspath(__file__))
INPUT = os.path.join(DOSSIER, "input")
SEGMENTE = os.path.join(DOSSIER, "output_segmented")
RESULTATS = os.path.join(DOSSIER, "results")


def contient_corpus(dossier):
    return os.path.isdir(dossier) and any(f.endswith((".txt", ".xml")) for f in os.listdir(dossier))


def lancer_script(script, arguments, suivi=None):
    """Lance un script Python dans le dossier du projet et renvoie (code de retour, messages).
    Les messages sont lus au fur et à mesure : chaque ligne (ou mise à jour de tqdm) est passée à suivi()."""
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")  # messages envoyés tout de suite
    options = {"creationflags": subprocess.CREATE_NO_WINDOW} if platform.system() == "Windows" else {}
    processus = subprocess.Popen([sys.executable, script, *arguments], cwd=DOSSIER, env=env,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **options)
    decodeur = codecs.getincrementaldecoder("utf-8")("replace")
    messages, reste = [], ""
    while True:
        octets = processus.stdout.read1(4096)
        if not octets:
            break
        texte = decodeur.decode(octets)
        messages.append(texte)
        *lignes, reste = re.split(r"[\r\n]", reste + texte)  # tqdm réécrit sa ligne avec \r
        if suivi:
            for ligne in lignes:
                suivi(ligne)
    processus.wait()
    return processus.returncode, "".join(messages).strip()


# tqdm : « Processing files:  33%|███   | 1/3 [00:02<00:04, ...] » -> fichiers faits, total, temps restant
TQDM = re.compile(r"(\d+)/(\d+) \[[^<\]]*<([^,\]]*)")


def ouvrir_fichier(chemin):
    """Ouvre un fichier avec le programme par défaut (le navigateur pour un .html)."""
    if platform.system() == "Windows":
        os.startfile(chemin)
    elif platform.system() == "Darwin":
        subprocess.Popen(["open", chemin])
    else:
        subprocess.Popen(["xdg-open", chemin])


class Interface(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Textolab")
        self.resizable(False, False)  # taille de la fenêtre fixe

        # le ruban : des boutons côte à côte
        ruban = tk.Frame(self, padx=6, pady=6)
        ruban.pack(side=tk.TOP, fill=tk.X)
        self.boutons = []
        for texte, action in [("Open", self.ouvrir), ("Segment?", self.segmenter),
                              ("Annotate", self.annoter), ("Results", self.resultats)]:
            bouton = tk.Button(ruban, text=texte, width=12, command=action)
            bouton.pack(side=tk.LEFT, padx=3)
            self.boutons.append(bouton)

        # une ligne d'état sous le ruban
        self.etat = tk.StringVar(value="Ready.")
        self.segmente = False  # True quand Segment a réussi depuis le dernier Open
        self.fichiers = []   # fichiers choisis avec Open (vide : ./input/)
        self.segmentes = []  # leurs versions segmentées, dans ./output_segmented/
        tk.Label(self, textvariable=self.etat, anchor="w", padx=8, pady=4).pack(side=tk.TOP, fill=tk.X)
        # barre de progression, visible seulement pendant un traitement (sa place est réservée dans la fenêtre)
        zone = tk.Frame(self, height=26)
        zone.pack(side=tk.TOP, fill=tk.X, padx=8, pady=(0, 6))
        zone.pack_propagate(False)
        self.barre = ttk.Progressbar(zone, mode="determinate", maximum=1.0)

        self.centrer()

    def centrer(self):
        """Place la fenêtre exactement au centre de l'écran."""
        self.update_idletasks()  # calcule la taille réelle de la fenêtre
        largeur, hauteur = self.winfo_width(), self.winfo_height()
        x = (self.winfo_screenwidth() - largeur) // 2
        y = (self.winfo_screenheight() - hauteur) // 2
        self.geometry(f"{largeur}x{hauteur}+{x}+{y}")
        self.minsize(largeur, hauteur)

    def ouvrir(self):
        fichiers = filedialog.askopenfilenames(title="Choose files",
                                               filetypes=[("Text and XML-TEI files", "*.txt *.xml")])
        self.selectionner(fichiers)

    def selectionner(self, fichiers):
        """La sélection remplace la précédente."""
        if not fichiers:
            return
        self.fichiers = list(fichiers)  # seuls ces fichiers seront traités, là où ils sont
        self.segmente = False  # nouveaux textes : pas encore segmentés
        noms = ", ".join(os.path.basename(f) for f in fichiers)
        self.etat.set(f"{len(fichiers)} file(s) selected: {noms[:150] + '…' if len(noms) > 150 else noms}")

    def segmenter(self):
        if not self.fichiers and not contient_corpus(INPUT):
            messagebox.showinfo("Segment", "No files to segment: use Open first.")
            return
        self.debut = time.time()
        self.total = len(self.fichiers) or len([f for f in os.listdir(INPUT) if f.endswith((".txt", ".xml"))])
        self.faits = 0
        self.executer("segmenteur.py", self.fichiers, "Segmentation", "Segmentation done (output_segmented).")

    def annoter(self):
        # on annote la segmentation qui vient d'être faite, sinon les fichiers choisis (ou ./input/ sans Open)
        if self.segmente:
            cibles = self.segmentes or [SEGMENTE]
        else:
            cibles = self.fichiers or [INPUT]
        if cibles == [INPUT] and not contient_corpus(INPUT):
            messagebox.showinfo("Annotate", "No files to annotate: use Open first.")
            return
        quoi = "segmented files" if self.segmente else ("selected files" if self.fichiers else "input")
        self.executer("annotateur.py", cibles, "Annotation",
                      f"Annotation of {quoi} done (results and output_annotated).")

    def resultats(self):
        """Ouvre results/base.html ; si elle n'existe pas encore, base.py la fabrique d'abord."""
        base = os.path.join(RESULTATS, "base.html")
        if os.path.exists(base):
            ouvrir_fichier(base)
        elif os.path.exists(os.path.join(RESULTATS, "results.csv")):
            self.executer("base.py", [], "Results", "Base des annotations ready (results/base.html).")
        else:
            messagebox.showinfo("Results", "No results yet: use Annotate first.")

    def executer(self, script, arguments, nom, message_fin):
        """Lance le script sans bloquer la fenêtre ; les boutons sont désactivés pendant le traitement."""
        for bouton in self.boutons:
            bouton.config(state=tk.DISABLED)
        self.etat.set(f"{nom} in progress...")
        self.barre.pack(fill=tk.X, expand=True)
        self.progression(nom, None, None)

        def suivi(ligne):  # appelé depuis le fil de travail : l'affichage est confié à la fenêtre
            if nom == "Annotation":
                m = TQDM.search(ligne)
                if m:
                    faits, total, reste = int(m.group(1)), int(m.group(2)), m.group(3).strip()
                    self.after(0, lambda: self.progression(nom, (faits, total), reste))
            elif nom == "Segmentation" and ligne.startswith("Traitement terminé"):
                self.faits += 1
                faits, total = self.faits, self.total
                passe = time.time() - self.debut
                reste = time.strftime("%M:%S", time.gmtime(passe / faits * (total - faits))) if faits < total else ""
                self.after(0, lambda: self.progression(nom, (faits, total), reste))

        def travail():
            code, messages = lancer_script(script, arguments, suivi)
            self.after(0, lambda: self.terminer(code, messages, nom, message_fin))

        threading.Thread(target=travail, daemon=True).start()

    def progression(self, nom, compte, reste):
        """Barre et ligne d'état. Un seul fichier (ou nombre inconnu) : barre animée sans pourcentage."""
        if not compte or compte[1] <= 1:
            if str(self.barre["mode"]) != "indeterminate":
                self.barre.config(mode="indeterminate")
                self.barre.start(15)
            return
        faits, total = compte
        if str(self.barre["mode"]) != "determinate":
            self.barre.stop()
            self.barre.config(mode="determinate")
        self.barre["value"] = faits / total
        temps = f", about {reste} left" if reste and reste != "?" and faits < total else ""
        self.etat.set(f"{nom}: {faits}/{total} files{temps}")

    def terminer(self, code, messages, nom, message_fin):
        self.barre.stop()
        self.barre.pack_forget()
        for bouton in self.boutons:
            bouton.config(state=tk.NORMAL)
        if code == 0:
            if nom == "Segmentation":
                self.segmentes = [os.path.join(SEGMENTE, os.path.basename(f)) for f in self.fichiers]
                if not all(os.path.exists(f) and os.path.getmtime(f) >= self.debut - 2 for f in self.segmentes):
                    # l'ancien segmenteur.py ignore les fichiers donnés et ne segmente que ./input/
                    self.etat.set("Segmentation: no output.")
                    messagebox.showerror(nom, "The selected files were not segmented.\n"
                                              "Is segmenteur.py the new version (files given as arguments)?")
                    return
                self.segmente = True
            self.etat.set(message_fin)
            if nom == "Annotation":
                # après l'annotation : base.py refait la base des annotations, sans l'ouvrir (bouton Results)
                self.executer("base.py", [], "Base", "Annotation done. Click Results to see the base des annotations.")
            elif nom == "Results":
                self.resultats()  # base faite à la demande du bouton Results : on l'ouvre
        else:
            self.etat.set(f"{nom}: error.")
            messagebox.showerror(nom, messages[-1500:] or "Unknown error.")


if __name__ == "__main__":
    Interface().mainloop()
