# Carte simple : tout régler sur une page, sans connaissances

## Pourquoi

La première carte (v2.1.0) ne se comprend pas. Il faut deviner qu'on doit toucher une couleur, les ronds n'ont pas d'étiquette et aucune valeur ne se tape. Une partie des réglages (maintenance, programmes, puissance) n'est que dans le menu « Configurer » de Home Assistant. L'utilisateur s'y perd. Il veut voir la courbe de lumière de la journée et la régler, le tout sur une seule page, avec des mots que tout le monde comprend : pas de « mode », « simple », « interpolation » ni « JSON ».

## Ce qui existe déjà

L'application ReefLED (Reefbeat) est la référence citée par les utilisateurs : on touche une couleur, « + » demande une heure et un pourcentage, et on touche un point du graphe pour le modifier. Les autres applications du marché (AI Prime, Chihiros, Week Aqua) sont critiquées pour trois raisons :
- pas d'explications ;
- un réglage alambiqué ;
- l'impossibilité d'allumer à la main.

Dans Home Assistant, aucune carte existante ne dessine une courbe d'aquarium.

## Décisions

### Une seule façon de régler : les moments de la journée

Une courbe est une liste de moments « heure → % ». Chaque moment est un rond numéroté sur le graphe et une ligne numérotée dessous. C'est la façon de faire de ReefLED et celle de l'ancienne automatisation de l'utilisateur. Il n'y a plus de choix de mode.

Une courbe « lever / coucher » (mode `simple`) déjà enregistrée s'affiche en moments. La conversion est faite en Python (`curve.to_points`) :
- elle est **exacte**, avec des points à transition douce, sans aucun changement de la lumière ;
- la courbe est enregistrée en points à la première sauvegarde depuis la carte ;
- une courbe déjà en points garde sa transition (droite ou douce) ;
- les nouvelles courbes créées dans la carte ont une transition douce.

### Contenu de la page, de haut en bas

1. **En-tête.** Nom de l'aquarium, puis « Maintenant : 60 % · Jour » : l'intensité actuelle la plus haute hors lune, et la phase en clair.
2. **Allumage automatique.** Interrupteur oui / non.
3. **Programme.**
   - Une liste pour choisir le programme ; changer de programme agit tout de suite.
   - Les boutons Nouveau (copie du programme affiché), Renommer et Supprimer ouvrent un petit formulaire dans la carte, sans fenêtre surgissante.
   - Le dernier programme ne peut pas être supprimé.
4. **Courbe de la journée.**
   - Des onglets de couleur s'affichent seulement si la lampe a plusieurs couleurs (rôles utilisés hors lune).
   - Le graphe dessine toutes les couleurs utilisées. Celle qu'on règle est en gras, avec ses ronds numérotés ; on voit aussi la lune et un trait pour l'heure actuelle.
   - Sous le graphe, une ligne par moment : n°, heure avec − et + (pas de 5 min, et saisie directe), pourcentage avec − et + (pas de 5 %, et saisie directe), et une corbeille.
   - Toucher une ligne ou un rond les met en surbrillance tous les deux. Les ronds se déplacent aussi au doigt, sans que ce soit obligatoire.
   - « + Ajouter un moment » ajoute un moment au milieu du plus grand trou, à l'intensité de la courbe à cet endroit.
   - Deux moments ne peuvent pas avoir la même heure : le changement est refusé avec « Il y a déjà un moment à 17:00 ». Le dernier moment ne peut pas être supprimé.
   - Si une couleur utilisée n'a pas de courbe dans le programme, on affiche « Pas encore de courbe pour cette couleur » et un bouton « Créer » qui copie celle de la couleur principale.
5. **La nuit.**
   - Si une lampe a un canal Lune : « Lumière de lune » oui / non et « maximum » en %. Désactiver retire la courbe lune du programme ; l'activer ajoute une courbe de nuit à 5 %.
   - Sans canal Lune : une phrase explique qu'il faut un canal réglé sur « Lune » dans la lampe.
6. **Puissance générale.** Un curseur de 0 à 100 % (`max_intensity`).
7. **Plusieurs lampes** (seulement s'il y en a plus d'une) : « Cette lampe suit : [le programme de l'aquarium | <programme>] », appliqué tout de suite.
8. **Nettoyage.**
   - « Lumière à [100] % pendant [60] min » et un bouton [Allumer] qui devient [Arrêter], avec « jusqu'à 15:42 ».
   - Le bouton agit tout de suite. Le niveau et la durée sont des réglages, enregistrés comme les autres.
9. **Barre d'enregistrement.** Elle n'apparaît que s'il y a des changements : « Modifications non enregistrées · [Annuler] [Enregistrer] ».

### Ce qui est enregistré, et quand

- **Avec Enregistrer :** la courbe, la lune, la puissance générale, l'allumage automatique, le niveau et la durée du nettoyage.
- **Tout de suite :** le choix du programme, la gestion des programmes, le programme de chaque lampe, et les boutons Allumer / Arrêter le nettoyage.

### Autres règles de la carte

- **Utilisateur non administrateur :** il voit tout, sans boutons de réglage, avec la phrase « Seul un administrateur peut modifier les réglages. »
- **Ce qui reste dans Home Assistant :** ajouter une lampe ou un aquarium, et choisir les canaux et le type d'eau.
- **Menu « Configurer » :** ses textes sont réécrits avec des mots simples, et une phrase en haut indique que le plus simple est la carte.

## Côté Home Assistant

- **`aquarium_light/get`** renvoie en plus :
  - `programs` converti en moments (hors nuit) ;
  - `lamps` : `[{lamp_id, name, program|null}]` ;
  - `max_intensity` ;
  - `maintenance_level` et `maintenance_duration` ;
  - `level_now`.
- **Nouvelles commandes**, toutes réservées aux administrateurs et renvoyant des codes d'erreur :
  - `aquarium_light/settings` : `auto_enabled`, `max_intensity`, `maintenance_level`, `maintenance_duration`, chacun facultatif ;
  - `aquarium_light/program_create` : `name`, `copy_from` facultatif ;
  - `aquarium_light/program_rename` : `old`, `new` ;
  - `aquarium_light/program_delete` : `name` ;
  - `aquarium_light/lamp_program` : `lamp_id`, `program|null`.
- **Codes d'erreur :** `invalid_name`, `unknown_program`, `last_program`, `unknown_lamp`, `not_loaded`.
- **Version 2.2.0**, pour que les navigateurs rechargent la carte.

## Non-objectifs

- Programme différent selon le jour de la semaine.
- Ajout de lampes depuis la carte.
- Nuages et acclimatation : c'est l'étape 2, plus tard.
