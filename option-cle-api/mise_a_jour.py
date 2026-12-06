"""Mise à jour automatique de events.json (Grrr Events) avec l'API Claude.

Lancé chaque semaine par GitHub Actions (.github/workflows/mise-a-jour.yml).
Pour chaque « thème » (concerts, sport, salons…), Claude lit les pages listées
plus bas (web fetch), fait quelques recherches (web search) et renvoie une liste
d'événements en JSON. Le script vérifie chaque événement, le fusionne avec
events.json (purge du passé, dédoublonnage) et réécrit le fichier.
Si tout échoue, events.json n'est pas touché.

Réglages (variables d'environnement, toutes facultatives) :
  ANTHROPIC_API_KEY   la clé API (obligatoire, sauf en mode --essai)
  MODELE              modèle Claude (défaut : claude-haiku-5-5)
  MOIS                période cherchée, en mois (défaut : 3)
  BUDGET_DOLLARS      plafond de dépense estimée par lancement (défaut : 3.0)
  THEMES              thèmes à lancer, séparés par des virgules (défaut : tous)
  EFFORT              low, medium ou high (défaut : medium)

Essai sans clé :  python3 mise_a_jour.py --essai reponses-essai.json
"""
import calendar
import datetime as dt
import json
import os
import re
import sys
import unicodedata
from pathlib import Path
from zoneinfo import ZoneInfo

ICI = Path(__file__).resolve().parent
RACINE = ICI.parent
FICHIER = Path(os.environ.get("FICHIER_EVENTS", RACINE / "events.json"))
RAPPORT = Path(os.environ.get("FICHIER_RAPPORT", ICI / "rapport.md"))

MODELE = os.environ.get("MODELE") or "claude-haiku-5-5"
MOIS = int(os.environ.get("MOIS") or 3)
BUDGET = float(os.environ.get("BUDGET_DOLLARS") or 3.0)
EFFORT = os.environ.get("EFFORT") or "medium"
THEMES_CHOISIS = [t.strip() for t in (os.environ.get("THEMES") or "").split(",") if t.strip()]

# Prix en dollars par million de tokens (entrée, sortie). Pour Haiku 5.5 on prend
# le tarif haut (au-delà de 100 000 tokens par requête) : l'estimation est un plafond.
PRIX = {
    "claude-haiku-5-5": (0.50, 2.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-sonnet-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
}
PRIX_RECHERCHE = 0.01  # 10 $ les 1 000 recherches web ; les lectures web ne coûtent que des tokens
PAGE_MAX_TOKENS = 10000  # taille maximale d'une page lue (limite le coût)

# ---------------------------------------------------------------- thèmes
# recherches = nombre maximal de web_search ; lectures = nombre maximal de web_fetch.
# L'ordre compte : si le budget est atteint, les derniers thèmes sont sautés.
THEMES = [
    {"id": "concerts-salles", "recherches": 2, "lectures": 14,
     "consigne": "Concerts dans les grandes salles de l'agglomération. Pour La Belle Électrique, avance "
                 "les pages ?from=AAAA-MM tant qu'il reste des dates dans la période. Titre « COMPLET • X » : "
                 "titre X et « Complet » dans la description. Exclure les ateliers famille et jeune public.",
     "urls": ["https://www.la-belle-electrique.com/fr/programmation",
              "https://songkick.com/venues/50142-summum/calendar",
              "https://www.titi-twister.fr/agenda/",
              "https://culture.saintmartindheres.fr/sortir/programmation-heure-bleue/",
              "https://culture.saintmartindheres.fr/sortir/programmation-heure-bleue/page/2/",
              "https://songkick.com/venues/4597206-lauditorium-alpexpo/calendar",
              "https://songkick.com/venues/72939-palais-des-sports",
              "https://labs.songkick.com/venues/921106-la-source/calendar",
              "https://www.lilyade.fr/programmation/",
              "https://songkick.com/venues/2781778-la-belle-electrique/calendar",
              "https://www.summum-grenoble.com/programmation/"]},
    {"id": "concerts-bars", "recherches": 1, "lectures": 10,
     "consigne": "Bars-concerts et petites salles : lis chaque programme en entier. Jazz Club de Grenoble : "
                 "concerts salle Stendhal. Le Ciel, L'Ampérage, Le Prunier Sauvage, La Bobine, Rockypop.",
     "urls": ["https://le-ciel.fr/concerts/",
              "https://www.amperage.fr/la-programmation/",
              "https://www.lepruniersauvage.com/agenda",
              "https://www.songkick.com/venues/121830-la-bobine",
              "https://www.songkick.com/venues/4632147-rockypop-grenoble",
              "http://www.jazzclubdegrenoble.fr/",
              "https://www.jazz-rhone-alpes.com/event-type-2/concert"]},
    {"id": "voironnais", "recherches": 1, "lectures": 8,
     "consigne": "Pays voironnais (Voiron 25 km et alentours) : concerts, spectacles, activités, toutes catégories. "
                 "Le Grand Angle : salle de spectacle de Voiron.",
     "urls": ["https://www.le-grand-angle.fr/",
              "https://songkick.com/venues/2179844-le-grand-angle/calendar",
              "https://en.tourisme.paysvoironnais.com/agenda/tous-les-evenements/",
              "https://www.fest.fr/agenda/isere/voiron",
              "https://www.fnacspectacles.com/city/voiron-3718/"]},
    {"id": "concerts-agendas", "recherches": 3, "lectures": 14,
     "consigne": "Concerts de tous genres (rock, pop, chanson, jazz, électro, metal, reggae, rap, classique…) "
                 "dans les salles, bars et petites salles à 40 km. Lis toutes les pages de liste.",
     "urls": ["https://www.songkick.com/metro-areas/28876-france-grenoble",
              "https://www.songkick.com/metro-areas/28876-france-grenoble?page=2",
              "https://shotgun.live/en/concerts/grenoble",
              "https://shotgun.live/en/concerts/grenoble/-/-/2",
              "https://www.fest.fr/agenda/isere/grenoble/concerts-et-musique",
              "https://www.jds.fr/grenoble/agenda/musique-et-concerts-96_B",
              "https://www.jds.fr/grenoble/agenda/hip-hop-rap-190_B",
              "https://www.fnacspectacles.com/city/grenoble-2044/concerts-festivals-93/",
              "https://www.fnacspectacles.com/city/grenoble-2044/classique-danse-195/musique-classique-2105/"]},
    {"id": "spectacles", "recherches": 2, "lectures": 10,
     "consigne": "Spectacles pour adultes : théâtre, humour, stand-up, impro, danse, cirque, comédie musicale. "
                 "À la MC2, avance les pages tant qu'il y a des dates ; exclure les « dès X ans ».",
     "urls": ["https://www.mc2grenoble.fr/agenda/liste/?hide_subsequent_recurrences=1",
              "https://www.mc2grenoble.fr/agenda/liste/page/2/?hide_subsequent_recurrences=1",
              "https://www.jds.fr/grenoble/agenda/humour-comedie-22_B",
              "https://www.jds.fr/grenoble/agenda/theatre-23_B",
              "https://www.jds.fr/grenoble/agenda/danse-35_B",
              "https://www.fest.fr/agenda/isere/grenoble/spectacles-et-theatre"]},
    {"id": "sport", "recherches": 2, "lectures": 10,
     "consigne": "Matchs à domicile et compétitions ouvertes au public. Pour le hockey, « Grenoble » cité en "
                 "premier = domicile. Heure de rugby sur RugbyPass en CST : ajouter 7 h pour Paris. "
                 "Date provisoire : « (à confirmer) » après l'heure. Courses enfants seules : non.",
     "urls": ["https://bruleursdeloups.fr/calendrier/",
              "https://www.jds.fr/artistes/grenoble-foot-38-12321_N",
              "https://www.the-sports.org/rugby-fc-grenoble-rugby-results-identity-equ688.html",
              "https://yetis.fr/equipe/grenoble/",
              "https://trainetic.io/calendrier-courses/isere/",
              "https://www.jds.fr/grenoble/agenda/course-a-pied-167_B",
              "https://allevents.in/grenoble/sports"]},
    {"id": "salons", "recherches": 1, "lectures": 7,
     "consigne": "Tous les salons, foires et forums, y compris professionnels et étudiants "
                 "(catégorie salon). Les marchés de Noël vont en catégorie autre.",
     "urls": ["https://alpexpo.com/tous-les-evenements/",
              "https://www.evous.fr/grenoble/salons/",
              "https://www.jds.fr/isere/agenda/foires-et-salons-140_B",
              "https://www.letudiant.fr/etudes/salons/ville-grenoble.html"]},
    {"id": "activites", "recherches": 2, "lectures": 10,
     "consigne": "Activités diverses (catégorie autre) : conférences, visites guidées pour adultes, "
                 "marchés de Noël, brocantes, vide-greniers, fêtes, festivals, soirées, dégustations, balades.",
     "urls": ["https://www.fest.fr/agenda/isere/grenoble/conferences-forums-et-debats",
              "https://www.fest.fr/agenda/isere/grenoble/fetes-et-animations",
              "https://brocabrac.fr/38/grenoble",
              "https://www.echosciences-grenoble.fr/evenements",
              "https://www.jds.fr/grenoble/agenda/visite-guidee-143_B",
              "https://www.jds.fr/grenoble/agenda/manifestations-fetes-festivals-137_B",
              "https://allevents.in/grenoble/education"]},
    {"id": "expositions", "recherches": 1, "lectures": 6,
     "consigne": "Expositions en cours ou à venir (toujours start et end, horaires d'ouverture dans time).",
     "urls": ["https://www.alpes-isere.com/patrimoine-culturel/musee-de-grenoble",
              "https://www.alpes-isere.com/patrimoine-culturel/musee-dauphinois",
              "https://www.fest.fr/agenda/isere/grenoble/expositions-visites-et-decouvertes"]},
    {"id": "cinema", "recherches": 0, "lectures": 10,
     "consigne": "Films à l'affiche dans ces cinémas (format cinéma). Ne recopie jamais d'anciens horaires.",
     "urls": ["https://www.allocine.fr/seance/salle_gen_csalle=P0070.html  (Le Méliès, Grenoble, 0 km)",
              "https://www.allocine.fr/seance/salle_gen_csalle=P1032.html  (Pathé Grenoble, 0 km)",
              "https://www.allocine.fr/seance/salle_gen_csalle=P0657.html  (Pathé Échirolles, 5 km)",
              "https://www.allocine.fr/seance/salle_gen_csalle=P7915.html  (Espace Aragon, Villard-Bonnot, 15 km)",
              "https://www.allocine.fr/seance/salle_gen_csalle=P0068.html  (La Nef, Grenoble, 0 km)",
              "https://www.allocine.fr/seance/salle_gen_csalle=P0069.html  (Le Club, Grenoble, 0 km)",
              "https://www.allocine.fr/seance/salle_gen_csalle=P0540.html  (PASSr'L Les Écrans, Voiron, 22 km)",
              "https://www.allocine.fr/seance/salle_gen_csalle=P3850.html  (PASSr'L Le Mail, Voiron, 22 km)",
              "https://www.allocine.fr/seance/salle_gen_csalle=G0GW6.html  (Mégarama Neyrpic, Saint-Martin-d'Hères, 3 km ; ouverture prévue en février 2027 : rien si aucune séance)"]},
]

CATEGORIES = {"concert", "spectacle", "exposition", "cinema", "sport", "salon", "autre"}
VILLES_EXCLUES = {"lyon", "villeurbanne", "venissieux", "decines", "bron", "chambery", "aix les bains",
                  "la motte servolex", "annecy", "cran gevrier", "seynod", "annecy le vieux"}
MOTS_EXCLUS = re.compile(r"jeune public|en famille|pour enfants|a partir de \d+ ans|"
                         r"chorale|\bchoeurs?\b|gospel|cine gouter")
CHAMPS = ["category", "start", "end", "title", "venue", "town", "description", "url", "time",
          "distance_km", "price", "source", "genre", "seances", "added"]


# ---------------------------------------------------------------- outils
def sans_accents(s):
    s = unicodedata.normalize("NFD", str(s).lower().replace("œ", "oe"))
    return "".join(c for c in s if unicodedata.category(c) != "Mn")

def mots(s):
    return re.sub(r"[^a-z0-9 ]", " ", sans_accents(s)).split()

def date_ok(s):
    try:
        return dt.date.fromisoformat(s) if isinstance(s, str) and len(s) == 10 else None
    except ValueError:
        return None

def ajouter_mois(d, n):
    m = d.month - 1 + n
    a, m = d.year + m // 12, m % 12 + 1
    return d.replace(year=a, month=m, day=min(d.day, calendar.monthrange(a, m)[1]))


# ---------------------------------------------------------------- vérification
def verifier(e, aujourdhui, fin):
    """Renvoie (événement nettoyé, None) ou (None, raison du rejet)."""
    if not isinstance(e, dict):
        return None, "pas un objet"
    e = {k: e[k] for k in CHAMPS if k in e and e[k] not in (None, "")}
    if e.get("category") not in CATEGORIES:
        return None, f"catégorie inconnue {e.get('category')!r}"
    for k in ("title", "venue", "town", "url"):
        if not isinstance(e.get(k), str) or not e[k].strip():
            return None, f"champ {k} manquant"
        e[k] = e[k].strip()[:300]
    if not e["url"].startswith(("http://", "https://")):
        return None, "lien invalide"
    debut = date_ok(e.get("start"))
    if not debut:
        return None, "date de début invalide"
    fin_ev = date_ok(e["end"]) if "end" in e else None
    if "end" in e and (not fin_ev or fin_ev < debut):
        e.pop("end"); fin_ev = None
    if (fin_ev or debut) < aujourdhui:
        return None, "passé"
    if debut > fin:
        return None, "au-delà de la période"
    if e["category"] == "exposition" and not fin_ev:
        return None, "exposition sans date de fin"
    try:
        e["distance_km"] = round(float(e["distance_km"]))
    except (KeyError, TypeError, ValueError):
        return None, "distance manquante"
    if not 0 <= e["distance_km"] <= 40:
        return None, f"trop loin ({e['distance_km']} km)"
    if " ".join(mots(e["town"])) in VILLES_EXCLUES:
        return None, f"ville exclue ({e['town']})"
    if e["category"] != "cinema" and MOTS_EXCLUS.search(" ".join(mots(e["title"] + " " + e.get("description", "")))):
        return None, "chorale ou jeune public"
    for k in ("description", "time", "price", "source", "genre"):
        if k in e:
            e[k] = str(e[k]).strip()[:250]
    e.setdefault("price", "inconnu")
    e.setdefault("description", "")
    if e["category"] == "cinema":
        s = e.get("seances")
        e["seances"] = {j: str(h) for j, h in s.items() if date_ok(j) and date_ok(j) >= aujourdhui} if isinstance(s, dict) else {}
        e.pop("time", None)
    else:
        e.pop("seances", None)
    return e, None


# ---------------------------------------------------------------- fusion (reprend outils/merge.py)
GENERIQUES = {"marche", "marches", "de", "du", "des", "d", "l", "la", "le", "les", "noel", "visite", "soiree",
              "concert", "festival", "salon", "rencontre", "a", "au", "aux", "et"}
UN_PAR_SOIR = {"summum", "titi twister", "l amperage", "le ciel", "le prunier sauvage"}
AGREGATEURS = {"fest.fr", "jds", "songkick", "shotgun", "allevents", "eventbrite", "brocabrac", "alti-mag",
               "echosciences", "fnac spectacles", "consequence"}

def meme(a, b):
    if a["start"] != b["start"]:
        return False
    va, vb = " ".join(mots(a.get("town", ""))), " ".join(mots(b.get("town", "")))
    if va and vb and va != vb:
        return False
    ta, tb = mots(a["title"]), mots(b["title"])
    ka, kb = [w for w in ta if w not in GENERIQUES], [w for w in tb if w not in GENERIQUES]
    if (ka and ka[:2] == kb[:2]) or " ".join(ta) in " ".join(tb) or " ".join(tb) in " ".join(ta):
        return True
    la = " ".join(mots(a.get("venue", "")))
    return la in UN_PAR_SOIR and la == " ".join(mots(b.get("venue", "")))

def purger(evenements, aujourdhui):
    """Retire le passé ; pour le cinéma, retire les jours de séances passés."""
    garde = []
    for e in evenements:
        fin_ev = date_ok(e.get("end")) or date_ok(e.get("start"))
        if not fin_ev or fin_ev < aujourdhui:
            continue
        if e.get("category") == "cinema" and isinstance(e.get("seances"), dict):
            e["seances"] = {j: h for j, h in e["seances"].items() if (date_ok(j) or aujourdhui) >= aujourdhui}
        garde.append(e)
    return garde

def fusionner(anciens, nouveaux):
    """Garde l'existant, complète prix / heure / genre, ajoute les nouveaux. Le cinéma est remplacé en bloc
    si de nouveaux films sont arrivés."""
    nouveaux_films = [e for e in nouveaux if e["category"] == "cinema"]
    liste = [e for e in anciens if not (nouveaux_films and e.get("category") == "cinema")] + nouveaux_films
    ajoutes, fusionnes = len(nouveaux_films), 0
    for e in nouveaux:
        if e["category"] == "cinema":
            continue
        double = next((x for x in liste if x.get("category") != "cinema" and meme(x, e)), None)
        if double is None:
            liste.append(e); ajoutes += 1
            continue
        fusionnes += 1
        if double.get("price", "inconnu") == "inconnu" and e.get("price", "inconnu") != "inconnu":
            double["price"] = e["price"]
        for k in ("time", "genre", "end"):
            if e.get(k) and not double.get(k):
                double[k] = e[k]
        if e.get("source", "").lower() not in AGREGATEURS and double.get("source", "").lower() in AGREGATEURS:
            double["url"], double["source"] = e["url"], e["source"]  # la page de la salle est la meilleure source
    liste.sort(key=lambda x: (x.get("start", ""), x.get("time", ""), x.get("title", "")))
    return liste, ajoutes, fusionnes


# ---------------------------------------------------------------- lecture de la réponse de Claude
def extraire_json(texte):
    """Trouve la liste d'événements dans le texte final (bloc ```json, sinon premier [ … dernier ])."""
    blocs = re.findall(r"```(?:json)?\s*(.*?)```", texte, re.S)
    for essai in reversed(blocs) if blocs else [texte[texte.find("["): texte.rfind("]") + 1]]:
        try:
            d = json.loads(essai)
        except (json.JSONDecodeError, ValueError):
            continue
        if isinstance(d, dict):
            d = d.get("events", [])
        if isinstance(d, list):
            return d
    raise ValueError("pas de liste JSON lisible dans la réponse")


# ---------------------------------------------------------------- appel de l'API
class ErreurFatale(Exception):
    """Clé refusée, crédit épuisé… : inutile de continuer."""

def outils(theme, basiques):
    rech, lect = ("web_search_20250305", "web_fetch_20250910") if basiques else ("web_search_20260209", "web_fetch_20260209")
    t = [{"type": lect, "name": "web_fetch", "max_uses": theme["lectures"], "max_content_tokens": PAGE_MAX_TOKENS,
          "blocked_domains": ["facebook.com", "instagram.com", "bandsintown.com"]}]
    if theme["recherches"]:
        t.append({"type": rech, "name": "web_search", "max_uses": theme["recherches"],
                  "user_location": {"type": "approximate", "city": "Grenoble", "country": "FR",
                                    "timezone": "Europe/Paris"}})
    return t

def cout(usage):
    pe, ps = PRIX.get(MODELE, (5.0, 25.0))
    entree = (usage.input_tokens + (usage.cache_creation_input_tokens or 0) * 1.25
              + (usage.cache_read_input_tokens or 0) * 0.1)
    recherches = usage.server_tool_use.web_search_requests if usage.server_tool_use else 0
    return entree * pe / 1e6 + usage.output_tokens * ps / 1e6 + recherches * PRIX_RECHERCHE, recherches

def demander(client, systeme, theme):
    """Lance un thème ; renvoie (liste brute, coût estimé, nombre de recherches)."""
    import anthropic
    question = (f"Thème : {theme['id']}. {theme['consigne']}\n\nPages à lire en priorité :\n"
                + "\n".join(f"- {u}" for u in theme["urls"]))
    basiques = MODELE.startswith("claude-haiku")  # Haiku n'a que les versions simples des outils web
    total, nb_rech, contenu = 0.0, 0, []
    for tour in range(4):  # 1 appel + 3 reprises au plus (pause_turn)
        messages = [{"role": "user", "content": question}]
        if contenu:
            messages.append({"role": "assistant", "content": contenu})
        try:
            with client.messages.stream(model=MODELE, max_tokens=32000, system=systeme, messages=messages,
                                        tools=outils(theme, basiques),
                                        output_config={"effort": EFFORT}) as flux:
                rep = flux.get_final_message()
        except anthropic.BadRequestError as err:
            if not basiques and "web_" in str(err):  # version d'outil refusée par ce modèle : on réessaie
                basiques = True
                continue
            raise
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as err:
            raise ErreurFatale(f"clé API refusée ({err.status_code})") from err
        except anthropic.APIStatusError as err:
            if err.status_code == 402 or "credit" in str(err).lower() or "spend" in str(err).lower():
                raise ErreurFatale("crédit épuisé ou limite de dépense atteinte") from err
            raise
        c, r = cout(rep.usage)
        total, nb_rech = total + c, nb_rech + r
        contenu = contenu + list(rep.content)
        if rep.stop_reason == "pause_turn":
            continue
        if rep.stop_reason == "refusal":
            raise RuntimeError("Claude a refusé la demande")
        texte = "\n".join(b.text for b in contenu if getattr(b, "type", "") == "text")
        return extraire_json(texte), total, nb_rech
    raise RuntimeError("trop de reprises, thème abandonné")


# ---------------------------------------------------------------- programme principal
def main():
    paris = dt.datetime.now(ZoneInfo("Europe/Paris"))
    aujourdhui = paris.date()
    fin = ajouter_mois(aujourdhui, MOIS)
    essai = None
    if "--essai" in sys.argv:  # réponses factices, aucun appel à l'API
        essai = json.loads(Path(sys.argv[sys.argv.index("--essai") + 1]).read_text(encoding="utf-8"))

    donnees = json.loads(FICHIER.read_text(encoding="utf-8"))
    anciens = donnees["events"]
    systeme = re.sub(r"<!--.*?-->", "", (ICI / "consignes.md").read_text(encoding="utf-8"), flags=re.S)
    systeme = (systeme.replace("{AUJOURDHUI}", aujourdhui.isoformat()).replace("{FIN}", fin.isoformat())
               .replace("{MOIS}", str(MOIS)))

    client = None
    if essai is None:
        import anthropic
        if not os.environ.get("ANTHROPIC_API_KEY"):
            sys.exit("ERREUR : le secret ANTHROPIC_API_KEY est absent (Settings > Secrets and variables > Actions).")
        client = anthropic.Anthropic(max_retries=4, timeout=900)

    themes = [t for t in THEMES if not THEMES_CHOISIS or t["id"] in THEMES_CHOISIS]
    lignes, nouveaux, depense, reussis, motif_arret = [], [], 0.0, 0, ""
    for theme in themes:
        if depense >= BUDGET:
            lignes.append(f"| {theme['id']} | sauté (budget de {BUDGET:.2f} $ atteint) | | |")
            continue
        try:
            if essai is not None:
                brut, c, r = essai.get(theme["id"], []), 0.0, 0
            else:
                brut, c, r = demander(client, systeme, theme)
        except ErreurFatale as err:
            motif_arret = str(err)
            lignes.append(f"| {theme['id']} | ARRÊT : {err} | | |")
            break
        except Exception as err:  # un thème raté n'empêche pas les autres
            lignes.append(f"| {theme['id']} | échec : {str(err)[:150]} | | |")
            continue
        depense += c
        reussis += 1
        bons, rejets = [], {}
        for e in brut:
            ok, raison = verifier(e, aujourdhui, fin)
            if ok:
                bons.append(ok)
            else:
                rejets[raison] = rejets.get(raison, 0) + 1
        nouveaux += bons
        detail = ", ".join(f"{n} {k}" for k, n in rejets.items()) or "aucun"
        lignes.append(f"| {theme['id']} | {len(bons)} gardés sur {len(brut)} (rejetés : {detail}) | {r} | {c:.3f} $ |")
        print(lignes[-1], flush=True)

    entete = (f"# Rapport de mise à jour du {paris:%d/%m/%Y à %Hh%M}\n\nModèle : {MODELE} · période : {MOIS} mois "
              f"(jusqu'au {fin:%d/%m/%Y}) · budget : {BUDGET:.2f} $\n\n| Thème | Résultat | Recherches | Coût estimé |\n|---|---|---|---|\n")
    if reussis == 0:
        RAPPORT.write_text(entete + "\n".join(lignes) + "\n\n**Aucun thème n'a abouti : events.json n'a pas été modifié.**\n", encoding="utf-8")
        print("\n".join(lignes))
        sys.exit(f"ERREUR : aucun thème n'a abouti{' (' + motif_arret + ')' if motif_arret else ''}. events.json est inchangé.")

    purges = purger(anciens, aujourdhui)
    liste, ajoutes, fusionnes = fusionner(purges, nouveaux)
    resultat = {"updated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "events": liste}

    # Écriture sûre : fichier temporaire, relecture, puis remplacement.
    tmp = FICHIER.with_suffix(".tmp")
    tmp.write_text(json.dumps(resultat, ensure_ascii=False, indent=1), encoding="utf-8")
    relu = json.loads(tmp.read_text(encoding="utf-8"))
    hors_cinema = sum(1 for e in purges if e.get("category") != "cinema")
    if not isinstance(relu.get("events"), list) or len(relu["events"]) < hors_cinema:
        tmp.unlink()
        sys.exit("ERREUR : le nouveau fichier est incohérent. events.json est inchangé.")
    os.replace(tmp, FICHIER)

    bilan = (f"\n\n**Total : {len(anciens)} avant, {len(anciens) - len(purges)} passés retirés, {ajoutes} ajoutés, "
             f"{fusionnes} déjà connus, {len(liste)} maintenant. Coût estimé de ce lancement : {depense:.2f} $ "
             f"(estimation haute).**\n")
    if motif_arret:
        bilan += f"\n**Arrêt avant la fin : {motif_arret}.**\n"
    RAPPORT.write_text(entete + "\n".join(lignes) + bilan, encoding="utf-8")
    print(bilan.strip())
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(RAPPORT.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
