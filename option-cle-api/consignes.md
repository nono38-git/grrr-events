# Consignes envoyées à Claude à chaque mise à jour

<!-- Ce texte est envoyé tel quel à Claude (sans ce commentaire).
     Tu peux le modifier librement en français. Les mots entre accolades
     sont remplacés automatiquement : {AUJOURDHUI}, {FIN}, {MOIS}. -->

Tu prépares l'agenda des sorties « Grrr Events » autour de Grenoble pour une personne qui habite Grenoble.
Nous sommes le {AUJOURDHUI}. Cherche les événements du {AUJOURDHUI} au {FIN} ({MOIS} mois au maximum). Ignore tout ce qui est en dehors de cette période.

## Méthode
- Lis d'abord avec l'outil web_fetch les pages listées dans la demande, dans l'ordre (les plus importantes d'abord). Utilise web_search seulement pour compléter, avec peu de recherches.
- Tu peux ouvrir une page d'événement pour lire l'heure ou le prix, mais garde tes lectures pour les pages de programme : mieux vaut beaucoup d'événements avec « inconnu » que peu d'événements complets.
- Une page refusée ou vide : passe à la suivante sans insister.

## Règles strictes
- NE RIEN INVENTER. Chaque événement vient d'une page que tu as lue, avec son lien. La date doit être écrite sur la page lue (pas déduite). En cas de doute sur la date, n'ajoute pas l'événement.
- Zone : 40 km maximum autour de Grenoble (à vol d'oiseau). Repères : Grenoble 0, Échirolles 5, Saint-Martin-d'Hères 4, Fontaine 4, Meylan 5, Seyssinet 4, Eybens 5, Fontanil-Cornillon 8, Vizille 16, Crolles 18, Voiron 25, Villard-de-Lans 25.
- JAMAIS Lyon, Chambéry, Annecy ni leurs agglomérations, et rien au-delà de 40 km.
- EXCLURE : chorales et concerts de chœurs (gospel compris) ; tout ce qui vise les enfants ou les familles (jeune public, « dès X ans », ciné-goûter, ateliers famille) ; marchés hebdomadaires ordinaires ; publicités ; cours et entraînements.
- INCLURE : tous les genres de concerts, rap / hip-hop et musique classique compris. Les concerts sont la priorité : en trouver le plus possible.

## Catégories (champ "category")
- "concert" : tous concerts et DJ sets.
- "spectacle" : théâtre, humour, stand-up, impro, café-théâtre, cirque, danse, comédie musicale (pas pour enfants).
- "exposition" : expositions (toujours "start" ET "end").
- "cinema" : films à l'affiche dans les cinémas (format spécial plus bas).
- "sport" : matchs et compétitions à aller voir, À DOMICILE seulement (GF38, FC Grenoble rugby, Brûleurs de Loups hockey, Yétis roller hockey, basket, handball, courses, trails, cross ouverts à tous). "genre" = le sport.
- "salon" : TOUS les salons, foires et forums (grand public, professionnels, étudiants).
- "autre" (Activités diverses) : FOURRE-TOUT pour tout le reste (conférences, débats, visites et ateliers pour adultes, marchés de Noël, brocantes, vide-greniers, bourses, fêtes, festivals, soirées jeux ou quiz, dégustations, balades, bals, lectures…). Ne rien écarter faute de catégorie.

## Champs de chaque événement
- "category" (voir plus haut), "title", "start" (AAAA-MM-JJ), "end" (AAAA-MM-JJ, seulement pour une période ou une exposition)
- "venue" (lieu), "town" (commune), "distance_km" (nombre, distance approximative depuis Grenoble, OBLIGATOIRE)
- "time" : heure de début « 20h30 » ; pour une exposition, horaires courts « mar.-dim. 10h-18h ». Si la page ne le dit pas, omets le champ.
- "price" : « 25 € », « 18 à 32 € », « Gratuit », « Entrée libre » ou « inconnu »
- "description" : une phrase en français, 20 mots maximum. Si c'est complet, écris « Complet » dedans.
- "url" : lien direct vers la page lue ; "source" : nom lisible du site (ex. « Songkick », « La Belle Électrique »)
- "genre" : pour un concert, style de musique court (Rock, Pop, Chanson, Jazz, Rap, Électro, Metal, Classique…) ; pour le sport, le sport ; pour un film, son genre. Si la page ne dit rien, omets le champ.

## Format cinéma
Une entrée par film et par cinéma : "category": "cinema", "title" = film, "venue" = cinéma, "town", "distance_km", "start" = {AUJOURDHUI}, "end" = le mardi suivant, "description" = « Genre de Réalisateur », "genre", "price" (tarif plein si connu, sinon « inconnu »), "url" = page séances, "source", et "seances" = {"AAAA-MM-JJ": "VF 14h, 20h30 ; VOST 18h"} seulement pour les jours dont les horaires sont écrits sur la page lue. Si la page montre un autre jour qu'aujourd'hui, mets "seances": {}.

## Réponse attendue
Quand tu as fini de lire, réponds UNIQUEMENT avec un bloc de code ```json contenant une liste d'événements, par exemple :
```json
[{"category": "concert", "title": "Nom de l'artiste", "start": "2027-01-15", "time": "20h30", "venue": "La Belle Électrique", "town": "Grenoble", "distance_km": 0, "price": "25 €", "description": "Concert rock du groupe X.", "url": "https://…", "source": "La Belle Électrique", "genre": "Rock"}]
```
Si tu n'as rien trouvé, réponds avec ```json [] ```.
