"""Tests sans clé API (aucun appel réseau) : python3 mise-a-jour/tester.py"""
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI))
import mise_a_jour as m  # noqa: E402

AUJ = dt.date(2026, 11, 28)
FIN = m.ajouter_mois(AUJ, 3)

def ev(**k):
    base = {"category": "concert", "title": "Groupe Test", "start": "2026-12-10", "venue": "La Belle Électrique",
            "town": "Grenoble", "distance_km": 0, "url": "https://exemple.fr/a", "source": "Songkick"}
    base.update(k)
    return base


class Verification(unittest.TestCase):
    def test_bon(self):
        e, r = m.verifier(ev(), AUJ, FIN)
        self.assertIsNone(r); self.assertEqual(e["price"], "inconnu")

    def test_rejets(self):
        cas = {
            "passé": ev(start="2026-11-20"),
            "au-delà de la période": ev(start="2027-03-01"),
            "trop loin (55 km)": ev(distance_km=55),
            "ville exclue (Lyon)": ev(town="Lyon", distance_km=10),
            "chorale ou jeune public": ev(title="Concert de la chorale"),
            "distance manquante": {k: v for k, v in ev().items() if k != "distance_km"},
            "lien invalide": ev(url="exemple.fr"),
            "catégorie inconnue 'film'": ev(category="film"),
            "exposition sans date de fin": ev(category="exposition"),
            "date de début invalide": ev(start="10/12/2026"),
        }
        for raison, e in cas.items():
            self.assertEqual(m.verifier(e, AUJ, FIN)[1], raison, raison)

    def test_jeune_public_et_choeur(self):
        self.assertIsNotNone(m.verifier(ev(description="Spectacle jeune public"), AUJ, FIN)[1])
        self.assertIsNotNone(m.verifier(ev(title="Chœur de Radio France"), AUJ, FIN)[1])
        self.assertIsNone(m.verifier(ev(title="Les 20 ans du Ciel"), AUJ, FIN)[1])

    def test_periode_en_cours_gardee(self):
        e, r = m.verifier(ev(category="exposition", start="2026-10-01", end="2027-01-10"), AUJ, FIN)
        self.assertIsNone(r)

    def test_cinema(self):
        e, r = m.verifier(ev(category="cinema", start="2026-11-28", end="2026-12-01", time="x",
                             seances={"2026-11-27": "VF 14h", "2026-11-28": "VF 20h"}), AUJ, FIN)
        self.assertIsNone(r); self.assertEqual(e["seances"], {"2026-11-28": "VF 20h"}); self.assertNotIn("time", e)

    def test_champs_inconnus_retires(self):
        e, _ = m.verifier(ev(bidule=1), AUJ, FIN)
        self.assertNotIn("bidule", e)


class Fusion(unittest.TestCase):
    def test_purge(self):
        l = m.purger([ev(start="2026-11-01"), ev(start="2026-11-01", end="2026-12-31"), ev(),
                      ev(category="cinema", start="2026-11-25", end="2026-12-01", seances={"2026-11-26": "a", "2026-11-29": "b"})], AUJ)
        self.assertEqual(len(l), 3); self.assertEqual(l[2]["seances"], {"2026-11-29": "b"})

    def test_doublon_complete(self):
        ancien = [ev(price="inconnu")]
        neuf = [ev(title="GROUPE TEST + invités", price="22 €", time="20h", source="La Belle Électrique", url="https://salle")]
        liste, a, f = m.fusionner(ancien, neuf)
        self.assertEqual((len(liste), a, f), (1, 0, 1))
        self.assertEqual(liste[0]["price"], "22 €"); self.assertEqual(liste[0]["url"], "https://salle")

    def test_deux_marches_differents(self):
        liste, a, f = m.fusionner([ev(category="autre", title="Marché de Noël", town="Voiron")],
                                  [ev(category="autre", title="Marché de Noël", town="Meylan")])
        self.assertEqual((a, f), (1, 0))

    def test_cinema_remplace_seulement_si_nouveaux(self):
        vieux = [ev(category="cinema", title="Vieux film")]
        self.assertEqual(len(m.fusionner(vieux, [])[0]), 1)
        liste, _, _ = m.fusionner(vieux, [ev(category="cinema", title="Nouveau")])
        self.assertEqual([e["title"] for e in liste], ["Nouveau"])


class LectureReponse(unittest.TestCase):
    def test_bloc_json(self):
        self.assertEqual(m.extraire_json('Voilà :\n```json\n[{"a": 1}]\n```'), [{"a": 1}])

    def test_sans_bloc(self):
        self.assertEqual(m.extraire_json('Résultat [{"a": 1}] fin'), [{"a": 1}])

    def test_vide(self):
        self.assertEqual(m.extraire_json("```json []```"), [])

    def test_illisible(self):
        with self.assertRaises(ValueError):
            m.extraire_json("rien du tout")


class FauxFlux:
    def __init__(self, rep): self.rep = rep
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def get_final_message(self): return self.rep

class FauxClient:
    """Imite client.messages.stream : une pause (pause_turn) puis la réponse finale."""
    def __init__(self, reponses):
        self.reponses, self.appels = list(reponses), []
        self.messages = self
    def stream(self, **k):
        self.appels.append(k)
        return FauxFlux(self.reponses.pop(0))

def rep(stop, texte, entree=50000, sortie=2000, recherches=1):
    return NS(stop_reason=stop, content=[NS(type="text", text=texte)],
              usage=NS(input_tokens=entree, output_tokens=sortie, cache_creation_input_tokens=None,
                       cache_read_input_tokens=0, server_tool_use=NS(web_search_requests=recherches, web_fetch_requests=5)))


class AppelAPI(unittest.TestCase):
    def test_pause_puis_fin(self):
        c = FauxClient([rep("pause_turn", "je lis…"), rep("end_turn", '```json\n[{"x": 1}]\n```')])
        brut, cout, r = m.demander(c, "système", m.THEMES[0])
        self.assertEqual(brut, [{"x": 1}]); self.assertEqual(r, 2)
        self.assertAlmostEqual(cout, 2 * (50000 * 0.5 / 1e6 + 2000 * 2.5 / 1e6 + 0.01))
        second = c.appels[1]["messages"]
        self.assertEqual([x["role"] for x in second], ["user", "assistant"])
        outils = {o["name"]: o for o in c.appels[0]["tools"]}
        self.assertEqual(outils["web_fetch"]["type"], "web_fetch_20250910")  # Haiku : outils simples
        self.assertEqual(outils["web_search"]["max_uses"], m.THEMES[0]["recherches"])

    def test_refus(self):
        with self.assertRaises(RuntimeError):
            m.demander(FauxClient([rep("refusal", "")]), "s", m.THEMES[0])

    def test_cle_refusee(self):
        import anthropic
        try:
            import httpx2 as httpx  # SDK anthropic 2.x
        except ImportError:
            import httpx
        r = httpx.Response(401, request=httpx.Request("POST", "https://api.anthropic.com/v1/messages"))
        class Client(FauxClient):
            def stream(self, **k): raise anthropic.AuthenticationError("invalid x-api-key", response=r, body=None)
        with self.assertRaises(m.ErreurFatale):
            m.demander(Client([]), "s", m.THEMES[0])


class BoutEnBout(unittest.TestCase):
    """Lance le vrai script en mode --essai sur une copie de events.json."""
    def lancer(self, reponses, env=None):
        d = Path(tempfile.mkdtemp())
        shutil.copy(ICI.parent / "events.json", d / "events.json")
        (d / "rep.json").write_text(json.dumps(reponses), encoding="utf-8")
        e = dict(os.environ, FICHIER_EVENTS=str(d / "events.json"), FICHIER_RAPPORT=str(d / "rapport.md"), **(env or {}))
        p = subprocess.run([sys.executable, str(ICI / "mise_a_jour.py"), "--essai", str(d / "rep.json")],
                           capture_output=True, text=True, env=e)
        return p, d

    def test_essai(self):
        aujourdhui = dt.date.today()
        demain = (aujourdhui + dt.timedelta(days=1)).isoformat()
        avant = json.loads((ICI.parent / "events.json").read_text(encoding="utf-8"))["events"]
        p, d = self.lancer({"concerts-salles": [ev(title="Tout Nouveau Groupe Zyx", start=demain),
                                                ev(title="Trop loin", start=demain, distance_km=80)]})
        self.assertEqual(p.returncode, 0, p.stderr + p.stdout)
        apres = json.loads((d / "events.json").read_text(encoding="utf-8"))["events"]
        self.assertIn("Tout Nouveau Groupe Zyx", [e["title"] for e in apres])
        self.assertNotIn("Trop loin", [e["title"] for e in apres])
        self.assertTrue(all((e.get("end") or e["start"]) >= aujourdhui.isoformat() for e in apres))
        self.assertGreater(len(apres), len(avant) * 0.3)
        print("\n" + p.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
