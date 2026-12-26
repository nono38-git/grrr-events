"""Noms de lieux unifiés (demande d'Ad, 04/12/2026) : une salle = un seul nom dans la liste « Tous les lieux ».
Corrige "venue" et "town" de chaque événement d'après les tables ci-dessous (comparaison sans accents, majuscules
ni ponctuation). Quand une nouvelle salle apparaît sous deux noms, ajouter une ligne à VENUES ou TOWNS.
Usage (à chaque mise à jour, AVANT dates_ajout.py et bilan.py) : python3 -I lieux.py <events.json>
Option --liste : affiche les lieux (comme dans l'appli) avec leur nombre d'événements, pour repérer les doublons."""
import json, sys, re, unicodedata, collections

def norm(s):
    s = unicodedata.normalize("NFD", str(s or "").lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s).split())

# Communes : variante -> nom officiel
TOWNS = {
    "Autrans-Méaudre en Vercors": "Autrans-Méaudre-en-Vercors",
    "Autrans": "Autrans-Méaudre-en-Vercors",
    "Méaudre": "Autrans-Méaudre-en-Vercors",
    "Le Fontanil": "Le Fontanil-Cornillon",
    "Fontanil-Cornillon": "Le Fontanil-Cornillon",
    "Varces": "Varces-Allières-et-Risset",
    "St Martin d'Hères": "Saint-Martin-d'Hères",
    "St Égrève": "Saint-Égrève",
    "Pont-de-Claix": "Le Pont-de-Claix",
    "Seyssinet": "Seyssinet-Pariset",
    "Montbonnot": "Montbonnot-Saint-Martin",
}

# Salles : (variante, commune ou "" pour toutes) -> nom retenu. Les salles d'un même site sont groupées (Alpexpo (…), La Belle Électrique (…)).
VENUES = {
    ("Bar 404", "Grenoble"): "Le 404",
    ("Minimistant", "Grenoble"): "Minimistan",
    ("Le Minimistan", "Grenoble"): "Minimistan",
    ("Le Zebra", "Sassenage"): "Le Zèbra",
    ("L'Amphi", "Le Pont-de-Claix"): "L'Amphithéâtre",
    ("Lieu non précisé", ""): "Lieu à préciser",
    ("Summum (Auditorium)", ""): "Alpexpo (Auditorium)",
    ("Salle des Fêtes de Voiron", "Voiron"): "Salle des fêtes",
    ("Auditorium du Musée", "Grenoble"): "Auditorium du Musée de Grenoble",
    ("L'Auditorium (Alpexpo)", ""): "Alpexpo (Auditorium)",
    ("L'Auditorium, Alpexpo", ""): "Alpexpo (Auditorium)",
    ("Auditorium Alpexpo", ""): "Alpexpo (Auditorium)",
    ("Espace 1968, Alpexpo", ""): "Alpexpo (Espace 1968)",
    ("Hall 89, Alpexpo", ""): "Alpexpo (Hall 89)",
    ("La Face B", "Grenoble"): "La Belle Électrique (La Face B)",
    ("La Face B (La Belle Électrique)", ""): "La Belle Électrique (La Face B)",
    ("Belle Électrique", ""): "La Belle Électrique",
    ("La Belle Electrique", ""): "La Belle Électrique",
    ("La Comédie de Grenoble", ""): "Comédie de Grenoble",
    ("La Comédie de Grenoble (selon liste)", ""): "Comédie de Grenoble",
    ("Le Café des Arts", "Grenoble"): "Café des Arts",
    ("Hexagone Scène nationale", ""): "L'Hexagone",
    ("Hexagone", "Meylan"): "L'Hexagone",
    ("MC2 Grenoble", ""): "MC2",
    ("MC2: Grenoble", ""): "MC2",
    ("Salle Edmond Vigne", ""): "Salle Edmond-Vigne",
    ("Salle L'Arrosoir", "Voreppe"): "L'Arrosoir",
    ("L'artsolite", ""): "L'Artsolite",
    ("L''artsolite", ""): "L'Artsolite",
    ('L"artsolite', ""): "L'Artsolite",
    ("Cinéma Le Club", "Grenoble"): "Le Club",
    ("Cinéma Le Méliès", "Grenoble"): "Le Méliès",
    ("Heure Bleue", ""): "L'Heure Bleue",
    ("Ilyade", ""): "L'Ilyade",
    ("Ampérage", ""): "L'Ampérage",
    ("Summum Grenoble", ""): "Summum",
    ("Le Summum", ""): "Summum",
    ("Palais des sports Pierre Mendès France", ""): "Palais des Sports",
    ("Station de Chamrousse", "Chamrousse"): "",
    ("Rue de la Républic", ""): "Rue de la République",
    ("salle des fêtes", ""): "Salle des fêtes",
}
# Lieux non connus : venue et commune remplacées
UNKNOWN = {"inconnue", "inconnue liste grenoble", "inconnu", "lieu inconnu"}

TOWN_N = {norm(k): v for k, v in TOWNS.items()}
VENUE_N = {(norm(v), norm(t)): new for (v, t), new in VENUES.items()}

# Événements rangés sous la seule commune « Grenoble » (fest.fr, Shotgun, JDS…) : salle retrouvée d'après l'adresse du lien (05/12/2026)
URL_VENUES = [
    (r"la-belle-electrique\.com/.*/la-face-b", "La Belle Électrique (La Face B)"),
    (r"la-belle-electrique\.com", "La Belle Électrique"),
    (r"amperage\.fr", "L'Ampérage"),
    (r"summum-grenoble\.com", "Summum"),
    (r"mc2grenoble\.fr", "MC2"),
    (r"le-ciel\.fr", "Le Ciel"),
]

def fix(e):
    town, venue = e.get("town") or "", e.get("venue") or ""
    if norm(town) == "grenoble" and norm(venue) in ("", "grenoble"):
        for pat, v in URL_VENUES:
            if re.search(pat, e.get("url") or ""):
                venue = v; break
    venue = re.sub(r"(['\"])\1+|\"", "'", venue).strip()   # L''artsolite, L"artsolite
    if norm(town) in UNKNOWN:
        town = "Grenoble"
    if norm(venue) in UNKNOWN:
        venue = "Lieu à préciser"
    town = TOWN_N.get(norm(town), town)
    nv, nt = norm(venue), norm(town)
    if (nv, nt) in VENUE_N:
        venue = VENUE_N[(nv, nt)]
    elif (nv, "") in VENUE_N:
        venue = VENUE_N[(nv, "")]
    if venue and (norm(venue) == nt or norm(TOWN_N.get(norm(venue), venue)) == nt):
        venue = town   # la salle n'est que le nom de la commune : même nom exact que la commune
    changed = (venue, town) != (e.get("venue") or "", e.get("town") or "")
    if venue: e["venue"] = venue
    else: e.pop("venue", None)
    if town: e["town"] = town
    return changed

def key(e):
    v, t = e.get("venue"), e.get("town")
    return f"{v} — {t or ''}".rstrip(" —") if v and v != t else (t or "Autre")

def main():
    path = sys.argv[1]
    d = json.load(open(path))
    if "--liste" in sys.argv:
        c = collections.Counter(key(e) for e in d["events"])
        for k in sorted(c, key=norm): print(c[k], k)
        return
    n = sum(fix(e) for e in d["events"])
    json.dump(d, open(path, "w"), ensure_ascii=False, indent=1)
    print(f"lieux : {n} événements renommés, {len({key(e) for e in d['events']})} lieux dans la liste")

main()
