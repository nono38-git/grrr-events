"""Bilan de la mise à jour, affiché dans l'appli Grrr Events (demande d'Ad du 04/12/2026 : une page qui s'ouvre
quand on touche la date et l'heure de mise à jour, en haut de l'appli ; pas de mail).
Compare la copie d'events.json gardée AVANT la mise à jour avec le fichier qui va être publié et écrit bilan.json :
ajouts, suppressions (passés / retirés des sources), doublons fusionnés, totaux par catégorie, remarques.
Usage : python3 -I bilan.py <ancien events.json> <nouveau events.json> <bilan.json à écrire> [--fusions journal.txt] [--note "remarque"]...
COÛT API (demande d'Ad du 05/12/2026, 20h15) : ajouter --pages-lues N (nombre de pages web réellement lues pendant
la mise à jour, pages vides et fiches événement comprises, refus non comptés) : le bilan estime alors le coût d'une clé
API Claude pour UNE synchronisation complète par semaine, le vendredi à 5h (≈ 4,33 par mois ; précision d'Ad du 06/12/2026), avec la même méthode que le test du 05/12/2026 14h56.
TEMPS DE SYNCHRO, DÉTAIL DES PAGES, DOUBLONS (demande d'Ad du 06/12/2026, à chaque mise à jour) :
--debut "AAAA-MM-JJTHH:MM:SS+01:00" (heure notée au tout début de la mise à jour, `date -Iseconds` en TZ Europe/Paris),
--fin (facultatif, par défaut maintenant), --pages-detail "salles=49;fest.fr=59;..." (pages lues par type),
--refus N (essais refusés, pas des pages manquantes), --refus-detail "limite de lecture=30;site bloqué ou en erreur=5" (causes, somme = --refus), --doublon "texte" (doublon retiré à la main, répétable).
QUOTA DE LECTURE (demande d'Ad du 10/12/2026 : « il faudra bien que tu me donnes le détail dans la mise à jour ») :
--quota non  (limite de 100 lectures/heure jamais atteinte)  ou  --quota "AAAA-MM-JJTHH:MM:SS+01:00" (heure où elle a été atteinte),
puis --publication-partielle "<heure>" (1re publication avec ce qui était lu), --reprise "<heure>" (reprise des lectures après attente),
--relues "source A;source B" (sources lues après la reprise), --non-lues "source X;..." (sources jamais lues : vide = mise à jour complète).
Les doublons POSSIBLES restant dans le fichier publié (même date, même commune, titre proche) sont détectés et listés.
Le journal des fusions est écrit par merge.py quand la variable MERGE_JOURNAL donne son chemin.
Une copie est gardée dans agenda-grenoble/bilans/bilan-AAAA-MM-JJ.json (historique)."""
import json, sys, os, re, unicodedata, datetime, shutil
try:
    from zoneinfo import ZoneInfo
    TODAY = datetime.datetime.now(ZoneInfo("Europe/Paris")).date()
except Exception:
    TODAY = (datetime.datetime.utcnow() + datetime.timedelta(hours=1)).date()

CATS = ["concert", "spectacle", "autre", "sport", "exposition", "salon", "cinema"]
ARCH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bilans")
KEEP = ("category", "title", "start", "end", "time", "venue", "town", "genre", "price", "url")

def norm(s):
    s = unicodedata.normalize("NFD", str(s or "").lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s).split())

def key(e):
    if e.get("category") == "cinema":  # même clé que dates_ajout.py : le cinéma est reconstruit chaque jour
        return "cinema|" + norm(e.get("title")) + "|" + norm(e.get("venue"))
    return "|".join([e.get("category", ""), norm(e.get("title")), norm(e.get("town")), e.get("start", "")])

def light(e):
    return {k: e[k] for k in KEEP if e.get(k) not in (None, "", "inconnu")}

# Coût par page lue, en euros, tiré du test complet du 05/12/2026 14h56 (263 pages lues) : kit API réglé
# (≈ 14 thèmes de 8 pages, cache), tarifs vérifiés le 05/12/2026 (Haiku 5.5 0,10/0,50 $ par M tokens,
# Sonnet 5.5 2/10, Opus 5.5 4/20, cache lu 10 %, 1 € = 1,09 $). Haiku 0,85 €, Sonnet 10,50 €, Opus 21 € pour 263 pages.
PAGES_TEST = 263
COUT_TEST = [("Haiku", 0.85, "conseillé"), ("Sonnet", 10.50, "plus fort"), ("Opus", 21.00, "le plus fort")]
MAJ_PAR_MOIS = 4.33  # 1 synchronisation par semaine, le vendredi à 5h (52/12 ; demande d'Ad du 06/12/2026)
KIT_TEL_QUEL_HAIKU = 10.0  # kit API livré le 28/11, non réglé, pour 263 pages (et il ne lit pas tout)

def cout_api(pages):
    mods = []
    for nom, eur, note in COUT_TEST:
        maj = eur * pages / PAGES_TEST
        mods.append({"modele": nom, "note": note, "par_maj": round(maj, 2), "par_mois": round(maj * MAJ_PAR_MOIS, 2)})
    return {"pages_lues": pages, "maj_par_mois": MAJ_PAR_MOIS, "modeles": mods,
            "prudence_haiku_mois": round(mods[0]["par_mois"] * 2, 2),
            "kit_tel_quel_haiku_maj": round(KIT_TEL_QUEL_HAIKU * pages / PAGES_TEST, 2),
            "base": f"règle de trois sur le test complet du 05/12/2026 14h56 ({PAGES_TEST} pages lues), estimation sans vraie clé"}

GENERIC = {"marche","marches","de","du","des","d","l","la","le","les","noel","visite","soiree","concert","festival","salon","rencontre","a","au","aux","et"}

def doublons_possibles(evs):
    """Paires d'événements (hors cinéma) du fichier publié : même date, même commune, titre proche (même règle que merge.py)."""
    par_jour, out = {}, []
    for e in evs:
        if e.get("category") != "cinema":
            par_jour.setdefault(e.get("start", ""), []).append(e)
    for jour, l in sorted(par_jour.items()):
        for i in range(len(l)):
            for j in range(i + 1, len(l)):
                a, b = l[i], l[j]
                if norm(a.get("town")) != norm(b.get("town")):
                    continue
                ta, tb = norm(a.get("title")), norm(b.get("title"))
                ka = [w for w in ta.split() if w not in GENERIC]; kb = [w for w in tb.split() if w not in GENERIC]
                if (ka and ka[:2] == kb[:2]) or (ta and tb and (ta in tb or tb in ta)):
                    out.append(f"{jour} · « {a.get('title')} » ({a.get('venue', '')}) et « {b.get('title')} » ({b.get('venue', '')})")
    return out

def heure(s):
    d = datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))
    if d.tzinfo is None:
        try: d = d.replace(tzinfo=ZoneInfo("Europe/Paris"))
        except Exception: d = d.replace(tzinfo=datetime.timezone(datetime.timedelta(hours=1)))
    return d

def main():
    a = sys.argv[1:]
    fusions, notes = [], []
    while "--fusions" in a:
        i = a.index("--fusions"); p = a[i + 1]; del a[i:i + 2]
        if os.path.exists(p):
            fusions += [l.strip() for l in open(p, encoding="utf-8") if l.strip()]
    while "--note" in a:
        i = a.index("--note"); notes.append(a[i + 1]); del a[i:i + 2]
    def opt(nom):
        if nom in a:
            i = a.index(nom); v = a[i + 1]; del a[i:i + 2]; return v
    doublons_main = []
    while "--doublon" in a:
        i = a.index("--doublon"); doublons_main.append(a[i + 1]); del a[i:i + 2]
    debut, fin, detail, refus, refus_detail = opt("--debut"), opt("--fin"), opt("--pages-detail"), opt("--refus"), opt("--refus-detail")
    quota, pub1, reprise, relues, non_lues = opt("--quota"), opt("--publication-partielle"), opt("--reprise"), opt("--relues"), opt("--non-lues")
    pages_lues = None
    if "--pages-lues" in a:
        i = a.index("--pages-lues"); pages_lues = int(a[i + 1]); del a[i:i + 2]
    old_path, new_path, out = a[0], a[1], a[2]
    old = json.load(open(old_path))["events"] if os.path.exists(old_path) else []
    newd = json.load(open(new_path)); new = newd["events"]
    ko = {key(e): e for e in old}
    kn = {key(e): e for e in new}
    ajouts = [e for k, e in kn.items() if k not in ko]
    partis = [e for k, e in ko.items() if k not in kn]
    passes = [e for e in partis if (e.get("end") or e.get("start") or "9999") < TODAY.isoformat()]
    retires = [e for e in partis if e not in passes]
    # ALERTE (demande d'Ad, 04/12/2026) : événements retirés (annulés ou disparus des sources) qui devaient avoir lieu
    # dans les 7 prochains jours, affichés en tête du bilan. Le cinéma n'y figure pas (programme refait chaque jour).
    lim = (TODAY + datetime.timedelta(days=7)).isoformat()
    alerte = [e for e in retires if e.get("category") != "cinema" and e.get("start", "9999") <= lim]
    order = lambda e: (CATS.index(e.get("category")) if e.get("category") in CATS else 99, e.get("start", ""), e.get("title", ""))
    cnt = lambda l, c: sum(1 for e in l if e.get("category") == c)
    bilan = {
        "updated": newd.get("updated"),
        "jour": TODAY.isoformat(),
        "avant": len(old), "apres": len(new),
        "categories": [{"cat": c, "avant": cnt(old, c), "apres": cnt(new, c), "plus": cnt(ajouts, c), "moins": cnt(partis, c)} for c in CATS],
        "alerte": [light(e) for e in sorted(alerte, key=lambda e: (e.get("start", ""), e.get("title", "")))],
        "ajouts": [light(e) for e in sorted(ajouts, key=order)],
        "retires": [light(e) for e in sorted(retires, key=order)],
        "passes": [light(e) for e in sorted(passes, key=order)],
        "fusions": fusions,
        "notes": notes,
    }
    bilan["doublons_main"] = doublons_main
    bilan["doublons_possibles"] = doublons_possibles(new)
    if debut:
        d0 = heure(debut)
        d1 = heure(fin) if fin else datetime.datetime.now(datetime.timezone.utc)
        mn = max(0, round((d1 - d0).total_seconds() / 60))
        synchro = {"debut": d0.isoformat(), "fin": d1.isoformat(), "duree_min": mn}
        if pages_lues: synchro["pages_lues"] = pages_lues
        if refus: synchro["refus"] = int(refus)
        if refus_detail:
            synchro["refus_par_cause"] = [{"cause": k.strip(), "essais": int(v)} for k, v in
                                          (x.split("=") for x in refus_detail.split(";") if "=" in x) if int(v)]
            if sum(r["essais"] for r in synchro["refus_par_cause"]) != synchro.get("refus", 0):
                print("ATTENTION : la somme de --refus-detail ne correspond pas à --refus")
        elif synchro.get("refus"):
            print("ATTENTION : pas de --refus-detail, la cause des essais refusés n'est pas dans le bilan (règle BILAN CLAIR dans MISE-A-JOUR.md)")
        if detail:
            synchro["pages_par_type"] = [{"type": k.strip(), "pages": int(v)} for k, v in
                                         (x.split("=") for x in detail.split(";") if "=" in x)]
        bilan["synchro"] = synchro
    if quota:
        liste = lambda v: [x.strip() for x in (v or "").split(";") if x.strip()]
        q = {"atteint": quota.strip().lower() not in ("non", "no", "0")}
        if q["atteint"]:
            q["heure"] = heure(quota).isoformat()
            if pub1: q["publication_partielle"] = heure(pub1).isoformat()
            if reprise:
                q["reprise"] = heure(reprise).isoformat()
                q["attente_min"] = max(0, round((heure(reprise) - heure(quota)).total_seconds() / 60))
            q["relues"] = liste(relues)
        q["non_lues"] = liste(non_lues)
        q["complete"] = not q["non_lues"]
        bilan.setdefault("synchro", {})["quota"] = q
    if pages_lues:
        bilan["cout_api"] = cout_api(pages_lues)
    json.dump(bilan, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    os.makedirs(ARCH, exist_ok=True)
    shutil.copyfile(out, os.path.join(ARCH, f"bilan-{TODAY.isoformat()}.json"))
    eu = lambda x: f"{x:.2f}".replace(".", ",") + " €"
    if pages_lues:
        c = bilan["cout_api"]
        print(f"Coût avec une clé API Claude, 1 synchronisation par semaine le vendredi à 5h (≈ 4,33 par mois), pour {pages_lues} pages lues :")
        for m in c["modeles"]:
            print(f"- {m['modele']} ({m['note']}) : ≈ {eu(m['par_maj'])} par mise à jour, ≈ {eu(m['par_mois'])} par mois")
        print(f"Prudence Haiku (x2) : ≈ {eu(c['prudence_haiku_mois'])} par mois au maximum. Kit tel quel (non réglé), Haiku : ≈ {eu(c['kit_tel_quel_haiku_maj'])} par mise à jour.")
    else:
        print("ATTENTION : pas de --pages-lues, le coût API n'est pas dans le bilan (règle COÛT API dans MISE-A-JOUR.md)")
    if debut:
        sy = bilan["synchro"]
        print(f"Synchro : {heure(sy['debut']).strftime('%Hh%M')} -> {heure(sy['fin']).astimezone(heure(sy['debut']).tzinfo).strftime('%Hh%M')}, durée {sy['duree_min']} min")
    else:
        print("ATTENTION : pas de --debut, le temps de synchro n'est pas dans le bilan (règle BILAN COMPLET dans MISE-A-JOUR.md)")
    q = bilan.get("synchro", {}).get("quota")
    if not q:
        print("ATTENTION : pas de --quota (non, ou heure où la limite a été atteinte) : règle QUOTA ATTEINT dans MISE-A-JOUR.md")
    elif q["atteint"]:
        print(f"Quota atteint à {heure(q['heure']).strftime('%Hh%M')}, attente {q.get('attente_min', '?')} min, {len(q['relues'])} source(s) relue(s) après la reprise" + ("" if q.get("reprise") else " ; ATTENTION : pas de --reprise"))
    if q and not q["complete"]:
        print("ATTENTION : mise à jour INCOMPLÈTE, sources non lues : " + " ; ".join(q["non_lues"]))
    if bilan["doublons_possibles"]:
        print(f"ATTENTION : {len(bilan['doublons_possibles'])} doublon(s) possible(s) dans le fichier publié, à vérifier :")
        for x in bilan["doublons_possibles"]: print("  - " + x)
    print(f"bilan : {len(old)} -> {len(new)} événements ; ajoutés {len(ajouts)}, supprimés {len(partis)} (passés {len(passes)}, retirés {len(retires)}), doublons fusionnés {len(fusions)}, retirés à la main {len(doublons_main)}, possibles {len(bilan['doublons_possibles'])}, remarques {len(notes)}, alerte annulations 7 jours {len(alerte)}")

main()
