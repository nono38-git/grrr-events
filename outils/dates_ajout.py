"""Date d'ajout des événements (demande d'Ad, 02/12/2026).
Donne à chaque événement de events.json un champ "added" (AAAA-MM-JJ, date de Paris) = jour de la mise à jour où il est apparu.
La date est conservée d'une mise à jour à l'autre grâce au registre ajouts.json (dans ce dossier outils/), même si
l'événement a été reconstruit (cinéma reconstruit chaque jour par merge.py --cinema, fusion, réécriture à la main).
L'appli affiche « Ajouté le … » et un badge NEW si la date a moins de 7 jours par rapport à la dernière mise à jour.
Usage (DERNIÈRE étape de la mise à jour, juste avant de publier) : python3 dates_ajout.py <events.json> [AAAA-MM-JJ]"""
import json, sys, os, re, unicodedata, datetime
try:
    from zoneinfo import ZoneInfo
    TODAY = datetime.datetime.now(ZoneInfo("Europe/Paris")).date().isoformat()
except Exception:
    TODAY = (datetime.datetime.utcnow() + datetime.timedelta(hours=1)).date().isoformat()
REG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ajouts.json")

def norm(s):
    s = unicodedata.normalize("NFD", str(s or "").lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s).split())

def key(e):
    if e.get("category") == "cinema":  # un film garde sa date d'ajout tant qu'il reste à l'affiche de cette salle
        return "cinema|" + norm(e.get("title")) + "|" + norm(e.get("venue"))
    return "|".join([e.get("category", ""), norm(e.get("title")), norm(e.get("town")), e.get("start", "")])

def main():
    path = sys.argv[1]
    today = sys.argv[2] if len(sys.argv) > 2 else TODAY
    reg = json.load(open(REG)) if os.path.exists(REG) else {}
    d = json.load(open(path))
    new = kept = 0
    for e in d["events"]:
        k = key(e)
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(e.get("added", ""))):
            e["added"] = reg.get(k) or today
            new += e["added"] == today and k not in reg
        if k not in reg or e["added"] < reg[k]:
            reg[k] = e["added"]
        else:
            e["added"] = reg[k]
        kept += 1
    json.dump(d, open(path, "w"), ensure_ascii=False, indent=1)
    json.dump(dict(sorted(reg.items())), open(REG, "w"), ensure_ascii=False, indent=0)
    print(f"dates d'ajout : {new} nouveaux aujourd'hui ({today}), {kept} événements datés, registre {len(reg)} entrées")

main()
