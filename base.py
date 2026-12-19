"""
Base des annotations, à lancer après annotateur.py : python base.py
Lit results/results.csv (toutes les phrases, dans l'ordre) et results/results.txt (marqueurs entre |barres|)
et écrit results/base.html : un tableau avec le numéro (phrase, puis annotation : 12.1), le fichier annoté (lien),
la phrase et son marqueur coloré, l'annotation,
l'évaluation (colonnes Correct et Incorrect, avec « tout » pour cocher en gris d'un coup) et les oublis (saisie auto-complétée avec les étiquettes de l'ontologie).
Les choix restent dans le navigateur pour cette base seulement (une nouvelle annotation repart à zéro) ;
le bouton « Exporter csv » les écrit dans un fichier.
Tout est dans ce script : la page HTML est le texte PAGE, en bas.
"""

import os
import csv
import json
import time
from collections import defaultdict, deque

dossier_resultats = "./results/"
page = os.path.join(dossier_resultats, "base.html")
csv.field_size_limit(10 ** 8)  # phrases très longues


def sans_barres(texte_barre):
    """« il a |abandonné| son » -> (« il a abandonné son », [[5, 14]]) ; positions en caractères."""
    texte, spans, debut = [], [], None
    for c in texte_barre:
        if c == "|":
            if debut is None:
                debut = len(texte)
            else:
                spans.append([debut, len(texte)])
                debut = None
        else:
            texte.append(c)
    return "".join(texte), spans


def construire():
    # marqueurs trouvés : (fichier, étiquette, phrase) -> positions, dans l'ordre (une phrase peut revenir)
    marqueurs = defaultdict(deque)
    with open(os.path.join(dossier_resultats, "results.txt"), encoding="utf-8") as f:
        for ligne in f:
            morceaux = ligne.rstrip("\n").split("\t", 2)
            if len(morceaux) == 3:
                fichier, etiquette, texte_barre = morceaux
                texte, spans = sans_barres(texte_barre)
                marqueurs[(fichier, etiquette, texte)].append(spans)

    # phrases et étiquettes : results.csv (une ligne par phrase, une colonne par étiquette)
    phrases = []
    with open(os.path.join(dossier_resultats, "results.csv"), encoding="utf-8", newline="") as f:
        lecteur = csv.reader(f, delimiter="\t")
        etiquettes = next(lecteur)[2:]
        for ligne in lecteur:
            fichier, texte = ligne[0], ligne[1]
            annotations = []
            for etiquette, nombre in zip(etiquettes, ligne[2:]):
                if nombre not in ("", "0"):
                    attente = marqueurs.get((fichier, etiquette, texte))
                    annotations.append({"l": etiquette, "m": attente.popleft() if attente else []})
            phrases.append({"f": fichier, "t": texte, "a": annotations})

    # « session » : identifiant propre à cette base ; une nouvelle base repart de choix vides
    donnees = json.dumps({"phrases": phrases, "etiquettes": etiquettes, "session": str(time.time())},
                         ensure_ascii=False)
    with open(page, "w", encoding="utf-8") as f:
        f.write(PAGE.replace("/*DONNEES*/null", donnees.replace("</", "<\\/")))
    print(f"Base des annotations : {page} ({len(phrases)} phrases, "
          f"{sum(len(p['a']) for p in phrases)} annotations)")


PAGE = r"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<title>Base des annotations</title>
<style>
  body { margin:0; font:15px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif; color:#1f2328; background:#f7f7f5; }
  header { position:sticky; top:0; z-index:2; display:flex; align-items:center; gap:16px; background:#fff;
           border-bottom:1px solid #e5e7eb; padding:10px 18px; }
  h1 { font-size:17px; margin:0; }
  button { font:inherit; font-size:13px; padding:4px 10px; border:1px solid #cbd5e1; border-radius:5px; background:#fff; cursor:pointer; }
  button:hover { background:#f1f5f9; }
  main { padding:12px 18px 60px; }
  table { border-collapse:collapse; width:100%; background:#fff; }
  th { position:sticky; top:49px; background:#f1f5f9; text-align:left; font-size:13px; padding:6px 10px;
       border:1px solid #e5e7eb; box-shadow:0 1px 0 #e5e7eb; }
  td { padding:6px 10px; border:1px solid #e5e7eb; vertical-align:top; }
  td.num { width:52px; text-align:right; color:#6b7280; font-size:12.5px; white-space:nowrap; }
  td.annotation { width:160px; }
  td.fichier { font-size:12.5px; width:110px; word-break:break-all; }
  td.fichier a { color:#2563eb; }
  td.eval { width:92px; text-align:center; }
  th .tout { margin-left:6px; font-size:11.5px; padding:1px 6px; font-weight:normal; }
  th { white-space:nowrap; }
  td.oubli { width:220px; }
  .vide { color:#6b7280; }
  mark { border-radius:3px; padding:0 2px; border-bottom:2px solid; }
  .pos { background:#d1fae5; border-color:#059669; }
  .neg { background:#fee2e2; border-color:#dc2626; }
  .ntr { background:#e0e7ff; border-color:#4f46e5; }
  mark.niee { border-bottom-style:dashed; }
  .etiq { display:inline-block; font:12px ui-monospace, Consolas, monospace; padding:1px 6px; border-radius:4px; word-break:break-all; }
  .eval button { font-size:12.5px; padding:3px 8px; min-width:72px; }
  .eval button.ok.actif { background:#059669; color:#fff; border-color:#059669; }
  .eval button.ko.actif { background:#dc2626; color:#fff; border-color:#dc2626; }
  .eval button.gris { background:#9ca3af; color:#fff; border-color:#9ca3af; }  /* coché par « tout », à confirmer */
  .oubli input { width:100%; box-sizing:border-box; font:inherit; font-size:13px; padding:3px 6px; border:1px solid #cbd5e1; border-radius:5px; }
  .puce { display:inline-block; margin:0 4px 4px 0; background:#fef3c7; border:1px solid #f59e0b; border-radius:12px;
          padding:0 3px 0 8px; font:12px ui-monospace, Consolas, monospace; }
  .puce button { border:none; background:none; padding:0 3px; font-size:13px; }
  /* fenêtre des résultats */
  #fond { display:none; position:fixed; inset:0; z-index:10; background:rgba(15,23,42,.45); }
  #modale { position:fixed; top:4vh; left:50%; transform:translateX(-50%); width:min(900px, 94vw); max-height:92vh; overflow:auto;
            background:#fff; border-radius:10px; padding:18px 22px; box-shadow:0 10px 40px rgba(0,0,0,.25); }
  #modale h2 { font-size:17px; margin:0 0 12px; }
  #modale h3 { font-size:14px; margin:20px 0 8px; }
  #fermer { position:absolute; top:10px; right:12px; border:none; font-size:20px; padding:0 8px; }
  .chiffres { display:flex; gap:14px; }
  .chiffre { flex:1; border:1px solid #e5e7eb; border-radius:8px; padding:10px 14px; }
  .chiffre b { display:block; font-size:28px; }
  .chiffre span { font-size:13px; color:#6b7280; }
  .note { font-size:12.5px; color:#6b7280; margin-top:8px; }
  #modale table { font-size:13px; }
  #modale td, #modale th { position:static; padding:3px 8px; text-align:right; }
  #modale td:first-child, #modale th:first-child { text-align:left; font-family:ui-monospace, Consolas, monospace; }
  .graphe { font-size:12.5px; }
  .barres { display:grid; grid-template-columns:170px 1fr; gap:2px 10px; align-items:center; margin-bottom:6px; }
  .barres .nom { font-family:ui-monospace, Consolas, monospace; word-break:break-all; }
  .barre { height:11px; border-radius:2px; min-width:1px; }
  .barre.p { background:#2563eb; } .barre.r { background:#f59e0b; }
  .valeur { width:56px; flex:none; font-size:11.5px; color:#6b7280; margin-left:6px; white-space:nowrap; }
  .ligne-barre { display:flex; align-items:center; }
  .piste { flex:1; }
  .legende span { display:inline-block; width:12px; height:10px; margin:0 4px 0 12px; border-radius:2px; }
</style>
</head>
<body>
<header>
  <h1>Base des annotations</h1>
  <button id="exporter">Exporter csv</button>
  <button id="calculer">Précision et rappel</button>
</header>
<div id="fond"><div id="modale"><button id="fermer" title="Fermer">×</button><div id="contenu"></div></div></div>
<main><table>
  <thead><tr><th>N°</th><th>Fichier <span id="nbFichiers"></span></th><th>Phrase <span id="nbPhrases"></span></th><th>Annotation <span id="nbAnnotations"></span></th><th>Correct<button class="tout" id="toutOk" title="Cocher en gris toutes les annotations pas encore évaluées (second clic : annule)">tout</button></th><th>Incorrect<button class="tout" id="toutKo" title="Cocher en gris toutes les annotations pas encore évaluées (second clic : annule)">tout</button></th><th>Oubli</th></tr></thead>
  <tbody id="corps"></tbody>
</table></main>
<datalist id="etiquettes"></datalist>
<script>
const DONNEES = /*DONNEES*/null;
// les choix restent dans le navigateur tant que la base est la même ; une nouvelle annotation (nouvelle base) repart à zéro
const CLE = "textolab-base-" + DONNEES.session;
try {  // on efface les choix des bases précédentes
  for (const k of Object.keys(localStorage)) if (k.startsWith("textolab-base") && k !== CLE) localStorage.removeItem(k);
} catch (e) {}
// verdicts : choix confirmés (vert / rouge) ; provisoires : cochés par « tout » (gris), à confirmer ligne par ligne
let etat = { verdicts: {}, provisoires: {}, oublis: {} };
try { Object.assign(etat, JSON.parse(localStorage.getItem(CLE)) || {}); } catch (e) {}
const sauver = () => { try { localStorage.setItem(CLE, JSON.stringify(etat)); } catch (e) {} };
// valeur comptée : le choix confirmé, sinon le choix gris
const valeur = cle => etat.verdicts[cle] || etat.provisoires[cle];
const majs = [];  // fonctions qui redessinent les boutons de chaque ligne

const etiquettes = DONNEES.etiquettes;
// préfixe commun (ex. « Ontologie. ») masqué à l'affichage
let prefixe = etiquettes.length ? etiquettes[0].slice(0, etiquettes[0].indexOf(".") + 1) : "";
if (!etiquettes.every(e => e.startsWith(prefixe))) prefixe = "";
const court = e => e.slice(prefixe.length);
const couleur = e => /(^|\.)Pos_/.test(e) ? "pos" : /(^|\.)Neg_/.test(e) ? "neg" : "ntr";
const echapper = s => s.replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

function surligner(texte, spans, classe) {
  const car = Array.from(texte);  // positions en caractères, comme en Python
  let html = "", pos = 0;
  for (const [d, f] of spans) {
    html += echapper(car.slice(pos, d).join("")) + `<mark class="${classe}">${echapper(car.slice(d, f).join(""))}</mark>`;
    pos = f;
  }
  return html + echapper(car.slice(pos).join(""));
}

// identifiant d'une phrase : fichier + texte + rang (une phrase peut revenir dans un fichier)
const rangs = new Map();
const phrases = DONNEES.phrases.map(p => {
  const base = p.f + "\u0001" + p.t, n = (rangs.get(base) || 0) + 1;
  rangs.set(base, n);
  return Object.assign(p, { id: base + "\u0001" + n });
});

function celluleOubli(p) {
  const td = document.createElement("td");
  td.className = "oubli";
  const dessiner = () => {
    td.innerHTML = "";
    for (const e of etat.oublis[p.id] || []) {
      const puce = document.createElement("span");
      puce.className = "puce"; puce.title = e;
      puce.innerHTML = echapper(court(e)) + "<button title='retirer'>×</button>";
      puce.querySelector("button").onclick = () => {
        etat.oublis[p.id] = etat.oublis[p.id].filter(x => x !== e);
        if (!etat.oublis[p.id].length) delete etat.oublis[p.id];
        sauver(); dessiner();
      };
      td.appendChild(puce);
    }
    const champ = document.createElement("input");
    champ.setAttribute("list", "etiquettes");
    champ.placeholder = "étiquette manquante";
    const ajouter = () => {
      let e = champ.value.trim();
      if (!etiquettes.includes(e)) e = prefixe + e;
      if (!etiquettes.includes(e)) { champ.style.borderColor = "#dc2626"; return; }
      etat.oublis[p.id] = (etat.oublis[p.id] || []).filter(x => x !== e).concat(e);
      champ.onchange = null;
      sauver(); dessiner();
    };
    champ.onkeydown = ev => { if (ev.key === "Enter") ajouter(); };
    champ.onchange = () => { if (champ.value.trim()) ajouter(); };
    td.appendChild(champ);
  };
  dessiner();
  return td;
}

function cellulesEvaluation(p, e) {
  // deux cellules : Correct et Incorrect
  const cellules = ["ok", "ko"].map(v => {
    const td = document.createElement("td");
    td.className = "eval";
    if (e) td.innerHTML = `<button class="${v}">${v === "ok" ? "correct" : "incorrect"}</button>`;
    return td;
  });
  if (!e) return cellules;
  const cle = p.id + "\u0002" + e;
  const boutons = cellules.map(td => td.querySelector("button"));
  const maj = () => boutons.forEach((b, i) => {
    const v = i ? "ko" : "ok";
    b.classList.toggle("actif", etat.verdicts[cle] === v);
    b.classList.toggle("gris", !etat.verdicts[cle] && etat.provisoires[cle] === v);
  });
  boutons.forEach((b, i) => b.onclick = () => {
    const v = i ? "ko" : "ok";
    // clic : confirme (vert ou rouge) ; clic sur un choix déjà confirmé : l'annule
    if (etat.verdicts[cle] === v) delete etat.verdicts[cle]; else etat.verdicts[cle] = v;
    delete etat.provisoires[cle];
    sauver(); maj();
  });
  majs.push(maj);
  maj();
  return cellules;
}

function toutCocher(v) {
  // en gris, seulement les annotations sans choix confirmé ; un second clic retire ces gris
  const cles = phrases.flatMap(p => p.a.map(a => p.id + "\u0002" + a.l)).filter(c => !etat.verdicts[c]);
  const dejaFait = cles.length && cles.every(c => etat.provisoires[c] === v);
  for (const c of cles) { if (dejaFait) delete etat.provisoires[c]; else etat.provisoires[c] = v; }
  sauver(); majs.forEach(m => m());
}

function afficher() {
  document.getElementById("etiquettes").innerHTML =
    etiquettes.map(e => `<option value="${echapper(e)}">${echapper(court(e))}</option>`).join("");
  const corps = document.getElementById("corps"), frag = document.createDocumentFragment();
  // numéro : la phrase (même rang que dans results.csv), puis l'annotation : 12, ou 12.1, 12.2...
  phrases.forEach((p, rang) => {
    const lignes = p.a.length ? p.a : [null];  // une ligne par annotation ; une seule si la phrase n'en a pas
    lignes.forEach((a, i) => {
      const tr = document.createElement("tr");
      const num = document.createElement("td");
      num.className = "num"; num.textContent = a ? `${rang + 1}.${i + 1}` : rang + 1;
      tr.appendChild(num);
      if (i === 0) {
        const td = document.createElement("td");
        td.className = "fichier"; td.rowSpan = lignes.length;
        td.innerHTML = `<a href="../output_annotated/${encodeURIComponent(p.f)}" target="_blank">${echapper(p.f)}</a>`;
        tr.appendChild(td);
      }
      const phrase = document.createElement("td"), annotation = document.createElement("td");
      annotation.className = "annotation";
      if (a) {
        const c = couleur(a.l) + (/_NOT$/.test(a.l) ? " niee" : "");
        phrase.innerHTML = surligner(p.t, a.m, c);
        annotation.innerHTML = `<span class="etiq ${couleur(a.l)}" title="${echapper(a.l)}">${echapper(court(a.l))}</span>`;
      } else {
        phrase.className = "vide"; phrase.textContent = p.t;
      }
      tr.appendChild(phrase);
      tr.appendChild(annotation);
      for (const td of cellulesEvaluation(p, a && a.l)) tr.appendChild(td);
      if (i === 0) { const o = celluleOubli(p); o.rowSpan = lignes.length; tr.appendChild(o); }
      frag.appendChild(tr);
    });
  });
  corps.appendChild(frag);
  // totaux dans l'en-tête
  document.getElementById("nbFichiers").textContent = `(${new Set(phrases.map(p => p.f)).size})`;
  document.getElementById("nbPhrases").textContent = `(${phrases.length})`;
  document.getElementById("nbAnnotations").textContent = `(${phrases.reduce((n, p) => n + p.a.length, 0)})`;
}

function exporter() {
  const champ = s => '"' + String(s).replace(/"/g, '""') + '"';
  const lignes = ["numero;fichier;phrase;etiquette;evaluation;confirmee"];
  phrases.forEach((p, rang) => {
    p.a.forEach((a, i) => {
      const cle = p.id + "\u0002" + a.l, v = valeur(cle);
      lignes.push([`${rang + 1}.${i + 1}`, p.f, p.t, a.l, v === "ok" ? "correct" : v === "ko" ? "incorrect" : "",
                   v ? (etat.verdicts[cle] ? "oui" : "non") : ""].map(champ).join(";"));
    });
    for (const e of etat.oublis[p.id] || []) lignes.push([rang + 1, p.f, p.t, e, "oubli", "oui"].map(champ).join(";"));
    if (!p.a.length && !(etat.oublis[p.id] || []).length) lignes.push([rang + 1, p.f, p.t, "", "", ""].map(champ).join(";"));
  });
  const lien = document.createElement("a");
  lien.href = URL.createObjectURL(new Blob(["\ufeff" + lignes.join("\r\n")], { type: "text/csv;charset=utf-8" }));
  lien.download = "base_annotations.csv";
  document.body.appendChild(lien); lien.click(); lien.remove();
}

// ---------- précision et rappel ----------
// précision = correct / (correct + incorrect) ; rappel = correct / (correct + oublis) ; F = moyenne harmonique
// les annotations non évaluées ne comptent pas ; une phrase sans oubli saisi compte comme « rien d'oublié »
// une case grise (cochée par « tout », pas encore confirmée) compte comme cochée
function calculer() {
  const parE = new Map(), total = { ok: 0, ko: 0, oubli: 0, n: 0, gris: 0 };
  const e = l => { if (!parE.has(l)) parE.set(l, { ok: 0, ko: 0, oubli: 0, n: 0 }); return parE.get(l); };
  for (const p of phrases) {
    for (const a of p.a) {
      const cle = p.id + "\u0002" + a.l, x = e(a.l), v = valeur(cle);
      x.n++; total.n++;
      if (v && !etat.verdicts[cle]) total.gris++;
      if (v) { x[v]++; total[v]++; }
    }
    for (const l of etat.oublis[p.id] || []) { e(l).oubli++; total.oubli++; }
  }
  return { parE, total };
}
const ratio = (a, b) => b ? a / b : null;
const mesures = x => {
  const p = ratio(x.ok, x.ok + x.ko), r = ratio(x.ok, x.ok + x.oubli);
  return { p, r, f: p !== null && r !== null && p + r ? 2 * p * r / (p + r) : null };
};
const pct = v => v === null ? "–" : (100 * v).toFixed(1) + " %";

function resultats() {
  const { parE, total } = calculer();
  const nonEvaluees = total.n - total.ok - total.ko;

  const g = mesures(total);
  const lignes = [...parE.entries()].map(([l, x]) => [l, x, mesures(x)]);
  lignes.sort((a, b) => b[1].n - a[1].n || a[0].localeCompare(b[0]));
  // graphique : seulement les étiquettes évaluées (ou avec oubli), de la pire à la meilleure (F-mesure)
  const evaluees = lignes.filter(([, x]) => x.ok + x.ko + x.oubli > 0)
    .sort((a, b) => (a[2].f ?? -1) - (b[2].f ?? -1) || a[0].localeCompare(b[0]));
  const barre = (v, c) => `<div class="ligne-barre"><div class="piste"><div class="barre ${c}" style="width:${v === null ? 0 : 100 * v}%"></div></div>` +
    `<span class="valeur">${pct(v)}</span></div>`;

  document.getElementById("contenu").innerHTML =
    `<h2>Résultats de l'évaluation</h2>` +
    `<div class="chiffres">` +
      `<div class="chiffre"><span>Précision</span><b>${pct(g.p)}</b><span>${total.ok} correctes sur ${total.ok + total.ko} évaluées</span></div>` +
      `<div class="chiffre"><span>Rappel</span><b>${pct(g.r)}</b><span>${total.oubli} oubli(s)</span></div>` +
      `<div class="chiffre"><span>F-mesure</span><b>${pct(g.f)}</b><span>${nonEvaluees} non évaluée(s) sur ${total.n}</span></div>` +
    `</div>` +
    `<h3>Par étiquette</h3>` +
    `<table><tr><th>étiquette</th><th>annotations</th><th>correct</th><th>incorrect</th><th>non évaluées</th><th>oublis</th>` +
    `<th>précision</th><th>rappel</th><th>F-mesure</th></tr>` +
    lignes.map(([l, x, m]) => `<tr><td title="${echapper(l)}">${echapper(court(l))}</td><td>${x.n}</td><td>${x.ok}</td><td>${x.ko}</td>` +
      `<td>${x.n - x.ok - x.ko}</td><td>${x.oubli}</td><td>${pct(m.p)}</td><td>${pct(m.r)}</td><td>${pct(m.f)}</td></tr>`).join("") +
    `</table>` +
    `<h3>Précision et rappel par étiquette <span class="legende"><span style="background:#2563eb"></span>précision` +
    `<span style="background:#f59e0b"></span>rappel</span></h3>` +
    (evaluees.length ? `<div class="graphe">` + evaluees.map(([l, , m]) =>
      `<div class="barres"><div class="nom" title="${echapper(l)}">${echapper(court(l))}</div><div>${barre(m.p, "p")}${barre(m.r, "r")}</div></div>`).join("") +
      `</div><div class="note">Étiquettes évaluées seulement, de la plus faible à la meilleure F-mesure.</div>`
      : `<div class="note">Aucune étiquette évaluée pour l'instant.</div>`);
  document.getElementById("fond").style.display = "block";
}
const fermer = () => { document.getElementById("fond").style.display = "none"; };
document.getElementById("fermer").onclick = fermer;
document.getElementById("fond").onclick = ev => { if (ev.target.id === "fond") fermer(); };
document.addEventListener("keydown", ev => { if (ev.key === "Escape") fermer(); });

document.getElementById("exporter").onclick = exporter;
document.getElementById("calculer").onclick = resultats;
document.getElementById("toutOk").onclick = () => toutCocher("ok");
document.getElementById("toutKo").onclick = () => toutCocher("ko");
afficher();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    construire()
