"""Corrections durables issues de la recette du 26/12/2026 (accord d'Ad).
À lancer à CHAQUE mise à jour après la fusion, AVANT lieux.py et dates_ajout.py : python3 -I corrections.py <events.json>
1. FICHES : catégorie / salle / heure corrigées une fois pour toutes, même si une source les redonne fausses.
   L'ancienne clé de coup de cœur est gardée dans "anciennes" : le cœur d'Ad n'est pas perdu.
2. dates : un spectacle joué certains soirs porte "dates": {"AAAA-MM-JJ": "20h", …} (dates réelles lues sur sa fiche).
   Les fiches en double de ces mêmes dates (même titre, même commune) sont retirées, "end" suit la dernière date.
3. Contrôle : liste les spectacles étalés sur plus de 10 jours sans "dates" (à compléter en lisant leur fiche)."""
import json, sys, re, unicodedata, datetime

ALPEXPO = "Alpexpo (Auditorium)"
FICHES = [  # (test sur le titre, commune, champs à imposer)
    (r"^Thomas Marty$", "Grenoble", {"category": "spectacle", "genre": "Humour", "venue": ALPEXPO}),
    (r"^Edgar-Yves( Jr\.?)?$", "Grenoble", {"category": "spectacle", "genre": "Humour", "venue": ALPEXPO}),
    (r"^Coalition$", "Grenoble", {"category": "concert"}),
    (r"^FC Grenoble Amazones - ", "Grenoble", {"venue": "Stade Lesdiguières"}),
    (r"^Tronche Meylan - ", "Meylan", {"venue": "Gymnase du Charlaix"}),
    (r"^À la conquête de l'eau aux 19e et 20e siècles", "Saint-Martin-d'Hères", {"venue": "Archives départementales de l'Isère"}),
    (r"^Festival nomade « Les voyageuses", "Saint-Martin-d'Hères", {"venue": "Domaine universitaire"}),
    (r"^Marché aux livres et vinyles$", "Grenoble", {"venue": "Jardin de Ville"}),
]

EXCLUS = [  # (test sur le titre, date de début, raison) : à ne jamais remettre
    (r"^Science infuse : les stations de montagne", "2027-01-12", "doublon de la conférence du même jour à la BU Joseph-Fourier"),
    (r"^Trans Cover Express", "2027-05-27", "doublon de « Vivaldi AC/DC Rock » (même concert)"),
    (r"^Frida, la puissante", "2027-03-18", "jeune public et familles d'après L'Ilyade"),
]

def norm(s):
    s = unicodedata.normalize("NFD", str(s or "").lower())
    return " ".join(re.sub(r"[^a-z0-9]+", " ", "".join(c for c in s if unicodedata.category(c) != "Mn")).split())

def cle(e):  # même clé que favKey dans index.html
    return "|".join([e["category"], "" if e["category"] == "cinema" else e["start"], e["title"], e.get("venue") or e.get("town") or ""])

def main():
    path = sys.argv[1]
    d = json.load(open(path, encoding="utf-8"))
    for e in list(d["events"]):
        for rx, start, raison in EXCLUS:
            if e["start"] == start and re.search(rx, e["title"]):
                d["events"].remove(e); print("retiré :", e["title"], "-", raison); break
    n = 0
    for e in d["events"]:
        if e["category"] == "cinema":
            continue
        for rx, town, champs in FICHES:
            if re.search(rx, e["title"]) and e.get("town") == town:
                if rx.startswith("^Marché aux livres") and e["start"][5:7] == "07":
                    champs = {"venue": "Square du Docteur-Martin"}   # déplacé en juillet
                avant = cle(e)
                e.update(champs)
                if cle(e) != avant:
                    e["anciennes"] = sorted(set(e.get("anciennes", [])) | {avant}); n += 1
    series = [e for e in d["events"] if e.get("dates")]
    for e in series:
        e["end"] = max(e["dates"])
    garde = []; doublons = 0
    for e in d["events"]:
        if not e.get("dates") and e["category"] != "cinema" and any(
                norm(s["title"]) == norm(e["title"]) and s.get("town") == e.get("town") and e["start"] in s["dates"] for s in series):
            doublons += 1; continue
        garde.append(e)
    d["events"] = garde
    json.dump(d, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"corrections : {n} fiches corrigées, {doublons} doublons de dates retirés, {len(series)} spectacles à dates réelles")
    day = datetime.date.fromisoformat
    for e in garde:
        if e["category"] in ("spectacle", "concert") and e.get("end") and not e.get("dates") and (day(e["end"]) - day(e["start"])).days > 10:
            print("ATTENTION, dates réelles à lire :", e["title"], e["start"], "->", e["end"], e.get("url"))

main()
