# Option pour plus tard : mise à jour avec une clé API Claude

**Non activée.** Tant que rien n'est fait ici, aucune mise à jour ne passe par ce dossier et rien n'est facturé.
Aujourd'hui, c'est Claude (abonnement) qui met l'agenda à jour chaque matin et envoie les données sur ce dépôt.

À utiliser seulement si l'abonnement Claude s'arrête. Coût estimé : environ 7 € par mois avec le modèle Haiku
pour 2 mises à jour par semaine (beaucoup plus avec Sonnet ou Opus). Le mieux est de demander à Claude de
vérifier et régler ce kit au moment de l'activer.

## Activer (le jour venu)
1. Créer une clé sur https://console.anthropic.com (Settings > API keys), ajouter un peu de crédit et fixer une
   limite de dépense mensuelle (Settings > Limits).
2. Sur GitHub, dans le dépôt : Settings > Secrets and variables > Actions > New repository secret.
   Nom : `ANTHROPIC_API_KEY`, valeur : la clé. Add secret.
3. Dans le dépôt : Add file > Create new file. Nom du fichier : `.github/workflows/mise-a-jour.yml`
   (taper exactement ce nom, avec les barres). Coller tout le contenu de `option-cle-api/mise-a-jour.yml`.
   Commit changes.
4. Onglet Actions > « Mise à jour Grrr Events » > Run workflow, avec le thème `salons` pour un premier essai pas cher.
   Le résultat est dans `option-cle-api/rapport.md`, et le site se met à jour tout seul 1 à 2 minutes après.
5. Arrêter la mise à jour par Claude (tâche de 4h37) pour ne pas avoir les deux.

Réglages (en haut du fichier .yml) : `MODELE`, `BUDGET_DOLLARS` (plafond par lancement), jours et heure (`cron`).
Les règles envoyées à Claude sont dans `consignes.md` ; les pages lues sont dans `mise_a_jour.py` (liste THEMES).
