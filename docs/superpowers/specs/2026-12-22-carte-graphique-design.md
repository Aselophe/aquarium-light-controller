# Carte graphique des courbes : conception

Date : 2026-12-22. Statut : validé par le propriétaire le 2026-12-22.

C'est l'étape 3 du [programmateur](2026-12-22-programmateur-aquarium-design.md) (§16), avancée avant l'étape 2 à la demande du propriétaire.

## 1. Intention

Après installation de la v2.0.0, le propriétaire résume ainsi le problème : « on ne voit rien, pas de courbe, pas d'heure ». Tous les réglages sont dans des formulaires d'options. On veut une **carte de tableau de bord** qui :
- montre la journée d'un coup d'œil (courbe de chaque canal, heure actuelle, phase, lune) ;
- permet de **régler en faisant glisser la courbe**, comme dans l'application ReefLED.

## 2. Objectifs

- Une carte Lovelace `custom:aquarium-light-card` qui affiche, pour un aquarium :
  - une courbe par rôle du programme affiché, sur 24 h, chacune dans sa couleur ;
  - la lumière de nuit (lune) en zone grisée ;
  - un trait vertical à l'heure actuelle.
- **En-tête** : nom de l'aquarium, sélecteur de programme (change le programme actif), phase, éclairement de la lune, bouton Maintenance (marche/arrêt).
- **Édition directe** :
  - un appui sur une légende de rôle le sélectionne ;
  - on fait glisser ses poignées ;
  - un bouton **Enregistrer** et un bouton **Annuler** ;
  - les valeurs exactes s'affichent pendant le glissement.
- Utilisable **au doigt (téléphone) comme à la souris (PC)** : poignées d'au moins 24 px de zone de prise, la carte s'adapte à la largeur. *(Le propriétaire n'a pas précisé ; choix : les deux.)*
- Thème clair et sombre (variables CSS de Home Assistant).
- **Rien à installer en plus** : la carte est livrée et enregistrée par l'intégration elle-même.

## 3. Non-objectifs

- Créer, renommer ou supprimer des programmes depuis la carte : les formulaires d'options suffisent.
- Ajouter ou retirer un rôle d'un programme depuis la carte : la carte n'édite que les courbes existantes.
- Éditer les canaux ou les lampes.
- Les effets de l'étape 2 (nuages, acclimatation…).

## 4. Anti-objectifs

- Une courbe affichée qui ne correspond pas à ce que l'intégration envoie vraiment aux lampes. Le calcul doit avoir **une seule source de vérité**.
- Enregistrer une courbe invalide.
- Une carte qui se recharge ou saute pendant qu'on fait glisser.
- Une dépendance externe, ou une étape de compilation obligatoire pour l'utilisateur.

## 5. Approches envisagées

| | Approche | Pour | Contre |
|---|---|---|---|
| A | Recalculer les courbes en JavaScript dans la carte | Aperçu instantané, aucun aller-retour | Deux implémentations du calcul (Python et JS) qui peuvent diverger, ce qui viole l'anti-objectif « une seule source de vérité » |
| **B** | **La carte demande à l'intégration (websocket) les courbes échantillonnées, y compris pour l'aperçu pendant le glissement** | Une seule source de vérité ; les erreurs de validation remontent en direct ; peu de JS | Un aller-retour réseau par aperçu (quelques ms en local), à limiter en fréquence |
| C | Carte « vue seule », réglages toujours par les formulaires | Très simple | Ne répond pas à la demande (« régler en touchant la courbe ») |

**Choix : B.** La carte ne contient que l'affichage et la manipulation des poignées. Tout calcul et toute validation restent en Python (`curve.py`, `program.py`).

## 6. Liaison carte ↔ intégration (websocket)

Commandes enregistrées dans `async_setup` :

- **`aquarium_light/list`** → `{aquariums: [{entry_id, title}]}`, pour les aquariums chargés. Sert à l'éditeur de la carte.
- **`aquarium_light/get` `{entry_id}`** → l'état d'un aquarium :
  - `title`, `programs` (format JSON stable), `active_program`, `roles_in_use` (rôles des canaux de ses lampes) ;
  - `phase`, `moon` `{phase, illumination}`, `maintenance` `{active, until}`, `auto_enabled`, `now_minute` (minute locale) ;
  - `samples` : courbes échantillonnées du programme actif (format ci-dessous).
- **`aquarium_light/preview` `{entry_id, program: {rôle: courbe}}`** → `{samples}` ou une erreur `{code}`. Elle valide le programme modifié avec `validate_programs` et ne sauvegarde rien.
- **`aquarium_light/save` `{entry_id, name, program}`** → elle valide, remplace le programme `name` dans les options, ce qui recharge l'entrée comme le font les formulaires, puis renvoie `{ok: true}` ou une erreur `{code}`.

Format `samples` : `{rôle: [[minute, valeur %], ...]}`, avec une valeur toutes les 5 minutes de 0 à 1440 (289 valeurs).
- Pour les rôles de jour : la valeur de la courbe.
- Pour le rôle `moon` : la valeur réellement envoyée, à `scale` et `max_intensity` près. C'est l'enveloppe × le niveau, modulé par la phase actuelle si `follow_phase`.
- La carte affiche aussi, pour chaque rôle, ses **poignées**, dérivées de la courbe brute selon son mode (§7).

Les erreurs ont les mêmes codes que les formulaires (`invalid_ramp`, `invalid_siesta`…). La carte les traduit avec son propre petit dictionnaire fr/en.

Pour changer de programme et pour la maintenance, la carte appelle les services existants (`aquarium_light.set_program`, `start_maintenance`, `stop_maintenance`). Pas de nouvelle commande.

**Mise à jour** : la carte rafraîchit `get` toutes les 60 s et après chaque action. Pendant une édition non enregistrée, elle ne remplace pas la courbe en cours d'édition.

## 7. Poignées par mode de courbe

- **simple** :
  - **lever** (x = sunrise, y = 0, glissement horizontal) ;
  - **fin de montée** (x = sunrise + ramp, y = peak) : le glissement horizontal change `ramp_min`, le vertical change `peak` ;
  - **début de descente** (x = sunset − ramp, y = peak), symétrique, change la même rampe et le même pic ;
  - **coucher** (x = sunset) ;
  - si sieste : **début** et **fin** de sieste (horizontal), et **niveau** de sieste (vertical, au milieu de la sieste).
- **points** :
  - chaque point se fait glisser (heure et %) ;
  - un appui sur une zone vide du graphe ajoute un point pour ce rôle ;
  - un appui long (500 ms) ou un double-clic sur un point le supprime (sauf s'il est le dernier).
- **night** : une poignée verticale qui règle `level` (valeur à pleine lune).

**Pas de magnétisme** : heures arrondies à 5 minutes, intensités à 1 %.

Pendant le glissement, l'aperçu (`preview`) est demandé au plus toutes les 150 ms. La dernière réponse remplace l'affichage. Si l'aperçu renvoie une erreur, la courbe reste dessinée en pointillés avec le message, et Enregistrer est désactivé.

## 8. Livraison

- Le fichier `custom_components/aquarium_light/frontend/aquarium-light-card.js` est un module ES autonome (Web Component, sans bibliothèque ni compilation) qui dessine en SVG.
- Dans `async_setup`, l'intégration sert ce fichier à l'URL `/aquarium_light/aquarium-light-card.js?v=<version>` via `hass.http.async_register_static_paths`, puis l'ajoute avec `frontend.add_extra_js_url`. Ceci n'est fait que si `http` et `frontend` sont chargés. Dans `manifest.json`, on ajoute `"after_dependencies": ["http", "frontend"]`, sans dépendance stricte : les tests n'ont pas l'interface web.
- La carte s'inscrit dans `window.customCards` pour apparaître dans « Ajouter une carte ». Configuration : `type: custom:aquarium-light-card` et `aquarium: <entry_id>` (facultatif, sinon le premier aquarium). Un éditeur visuel simple permet de choisir l'aquarium.
- `manifest.json` passe en version **2.1.0**.

## 9. Tests

- **Python** (pytest) :
  - commandes websocket `list`, `get`, `preview`, `save` (succès, erreurs, entrée inconnue) ;
  - `save` recharge l'entrée et l'intégration envoie la nouvelle valeur à la lampe ;
  - enregistrement du fichier statique quand `frontend` est présent.
- **JavaScript** (`node --test`, Node 20, sans dépendance) : la logique pure (conversions coordonnées ↔ heure/%, arrondi, poignées d'une courbe, application d'un glissement à une courbe) est dans un module séparé `frontend/card-logic.js`, importé par la carte.
- **Vérification manuelle** chez le propriétaire : affichage, glissement, enregistrement.

## 10. Laissé au développeur

Couleurs exactes par rôle, mise en page fine, libellés, structure interne du JS.
