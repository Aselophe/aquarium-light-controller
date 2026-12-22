# Programmateur d'éclairage d'aquarium : conception

Date : 2026-12-22. Statut : validé par le propriétaire le 2026-12-22.

## 1. Intention

L'intégration `aquarium_light` pilote aujourd'hui une seule lampe à un seul canal, selon des courbes horaires de points saisis à la main. On veut en faire un programmateur d'éclairage d'aquarium « haut de gamme », que tout aquariophile équipé de Home Assistant peut installer (via HACS), quel que soit son matériel.

Le niveau visé est celui des applications de lampes haut de gamme. L'application ReefLED a été citée comme référence de programme abouti : plusieurs canaux, lever et coucher progressifs, clair de lune, acclimatation, maintenance, nuages. Le propriétaire est en eau douce, mais l'outil doit aussi convenir à l'eau de mer.

## 2. Objectifs

- Plusieurs aquariums, chacun avec une ou plusieurs lampes.
- Chaque lampe suit le programme de son aquarium, ou a son propre réglage.
- Lampes à plusieurs canaux : l'utilisateur choisit et règle chaque canal (blanc, bleu, actinique, rouge, vert, UV, lune…).
- Lumière de nuit (clair de lune), qui peut être un canal d'une lampe ou une lampe dédiée. **Son intensité suit la phase réelle de la lune** (demande du propriétaire, dès l'étape 1).
- Deux façons de créer une courbe :
  - **simple** : heure de lever, heure de coucher, durée des transitions, intensité max, sieste en option ;
  - **avancée** : points saisis à la main.
- Transitions qui imitent le soleil : forme en S, pas une ligne droite.
- Bouton **maintenance** : lumière fixe pour l'entretien, avec retour automatique au programme.
- Choix **eau douce / eau de mer**, qui fournit des programmes de départ adaptés.
- Dans une étape ultérieure : acclimatation, nuages, synchronisation sur le vrai soleil, puis une carte graphique pour dessiner les courbes.

## 3. Non-objectifs

- Piloter directement le matériel d'une marque (API ReefLED, Bluetooth propriétaire…). L'intégration passe **uniquement** par les entités `light` de Home Assistant. Le matériel doit donc déjà être intégré à Home Assistant, via ESPHome, Tuya, WLED, Zigbee ou autre.
- Gérer autre chose que l'éclairage (pompes, chauffage, nourrisseur).
- Reproduire l'interface ou la marque ReefLED. Elle sert de référence de fonctionnalités, pas de modèle visuel.

## 4. Anti-objectifs (échec même si « ça marche »)

- Spammer la lampe de commandes : cela sature le Wi-Fi ou le Zigbee et use certains modules.
- Perdre l'état après un redémarrage de Home Assistant : programme actif, maintenance en cours, acclimatation en cours.
- Un réglage tellement compliqué qu'un débutant n'arrive pas à faire « allumer à 10 h, éteindre à 20 h ».
- Casser l'installation existante du propriétaire lors de la mise à jour.

## 5. Contraintes

- Home Assistant ≥ la première version qui permet de créer **et** reconfigurer des sous-entrées depuis l'interface. C'est à vérifier par le développeur : probablement 2025.3 ou 2025.4. Mettre à jour `hacs.json`. Les tests tournent sur la 2026.10.
- Python pur pour tout le calcul des courbes (`curve.py` et ses successeurs), sans dépendance à Home Assistant, pour qu'il soit testable seul.
- Aucune dépendance externe (`requirements: []`). Les phases de la lune et la position du soleil se calculent localement ou avec les outils fournis par Home Assistant (`sun`, `astral`, déjà présent dans Home Assistant).
- Interface et traductions en français et en anglais.

## 6. Approches envisagées

| | Approche | Pour | Contre |
|---|---|---|---|
| **A** | Une entrée par aquarium, une **sous-entrée** par lampe | Présentation native, chaque lampe a son bouton « Configurer », lisible même avec beaucoup de lampes | Exige une version récente de Home Assistant |
| B | Une entrée par aquarium, tout dans un seul menu d'options | Compatible avec les anciennes versions | Menus très longs et lourds avec plusieurs lampes et canaux |
| C | A ou B, plus une carte Lovelace pour dessiner les courbes | Le plus agréable à utiliser | Un deuxième programme (JavaScript) à écrire et à maintenir |

**Choix du propriétaire : A + C.** A est le socle, C est construite par-dessus, à l'étape 3.

## 7. Découpage

1. **Socle** : aquariums, lampes, canaux, courbes simple et avancée, lumière de nuit suivant la phase de la lune, maintenance, préréglages eau douce / eau de mer, migration de l'installation existante.
2. **Effets** : acclimatation, nuages, option heures de lever/coucher réelles de la lune, lever et coucher calés sur le vrai soleil.
3. **Carte graphique** Lovelace pour visualiser et éditer les courbes.

Chaque étape est livrée testée et utilisable. Ce document détaille l'étape 1. Pour les étapes 2 et 3, il fixe ce que l'étape 1 doit prévoir afin de ne pas avoir à tout refaire.

## 8. Modèle

### 8.1 Aquarium (entrée de configuration)

- `name` : par exemple « Bac salon ».
- `water_type` : `freshwater` | `saltwater`. Sert seulement à choisir les programmes de départ ; on peut le changer sans rien perdre.
- `programs` : dictionnaire `{nom_programme: Programme}`.
- `active_program` : conservé dans le stockage, pas dans les options, comme aujourd'hui.
- `max_intensity` : 0-100 %, coefficient global appliqué à tous les canaux (« baisser tout le bac de 20 % »).
- `maintenance` : `{level: %, duration_min: int}`. `duration_min = 0` veut dire pas de retour automatique.
- `update_interval` : en secondes, 30 par défaut, de 5 à 60.

### 8.2 Programme

Un programme contient **une courbe par rôle de canal** : `{rôle: Courbe}`.

Rôles prédéfinis : `white`, `blue`, `actinic`, `red`, `green`, `uv`, `moon`. On peut aussi en créer d'autres (texte libre).

Un canal dont le rôle n'a pas de courbe dans le programme actif reste éteint (0 %).

### 8.3 Courbe

Toutes les intensités sont en **pourcentage de 0 à 100, avec une décimale**. Les calculs internes sont en flottant, et la conversion vers 0-255 ne se fait qu'à l'envoi.

- **Simple** : `{mode: simple, sunrise: "HH:MM", sunset: "HH:MM", ramp_min: int, peak: %, siesta: null | {start, end, level: %}}`
  - La montée commence à `sunrise` et atteint `peak` au bout de `ramp_min` minutes.
  - La descente se termine à `sunset`, à 0 %.
  - La sieste descend jusqu'à `level`, puis remonte, avec la même forme et des transitions de `ramp_min / 2`.
  - Forme des transitions : sinusoïde, `0.5 − 0.5·cos(π·t)`, plus naturelle qu'une droite.
  - Un coucher qui passe minuit est autorisé (par exemple 14:00 → 01:00).
- **Avancée** : `{mode: points, points: {"HH:MM": %}, interpolation: linear | smooth}`
  - Même logique que l'actuel `compute` : interpolation entre le point précédent et le suivant, et la valeur du dernier point maintenue la nuit.
  - `smooth` applique la même forme en S entre chaque paire de points.

- **Nuit** (pour le rôle `moon`) : `{mode: night, level: %, min_level: %, follow_phase: bool, ramp_min: int}`. Allumé entre le coucher et le lever de la courbe principale du même programme (`white`, ou à défaut le premier rôle), avec des transitions de `ramp_min`. Le canal suit donc automatiquement quand on change les horaires du jour. *(Choix du développeur.)*

En interne, une courbe simple se **convertit en liste de points + forme**. Un seul moteur d'interpolation sert donc pour les deux modes, et la carte de l'étape 3 pourra afficher n'importe quelle courbe.

### 8.4 Lampe (sous-entrée de l'aquarium)

- `name`.
- `kind` :
  - `single` : une entité `light`, luminosité seule, un canal.
  - `color` : une entité `light` avec un mode couleur (`rgb`, `rgbw`, `rgbww`). Chaque composante de couleur est un canal (r, g, b, w, ww).
  - `multi` : plusieurs entités `light`, une par canal. Chacune peut être `single` ou `color`.
- `channels` : liste de `{target, role, scale: %, offset_min: int}`
  - `target` : l'entité, ou l'entité + composante pour `color`.
  - `role` : quelle courbe du programme ce canal suit.
  - `scale` : coefficient propre à ce canal. Exemple : la lampe du fond est plus puissante, on la met à 80 %.
  - `offset_min` : décalage horaire. Exemple : « s'allume 30 min après les autres », pour un effet de soleil qui traverse le bac.
- `program_override` : `null` (suit le programme actif de l'aquarium) ou un nom de programme de l'aquarium. C'est la réponse au besoin « même réglage ou autre réglage ».

**Intensité finale d'un canal** = `courbe(rôle, heure + offset) × scale × max_intensity`, bornée entre 0 et 100.

### 8.5 Lumière de nuit

Ce n'est pas un objet à part : c'est **un canal de rôle `moon`**.

- Il peut être une composante (le bleu d'une lampe RGB), une entité séparée, ou une lampe dédiée.
- Les programmes de départ incluent une courbe `moon` en mode nuit, entre le coucher et le lever.
- **Phase de la lune** (`follow_phase: true`, par défaut) : l'intensité vaut `min_level + (level − min_level) × éclairement`, où l'éclairement (0 à 1) est la fraction éclairée du disque lunaire à l'instant présent : `(1 − cos(2π·âge/29,530589)) / 2`, avec l'âge en jours depuis une nouvelle lune de référence (2000-01-06 18:14 UTC). Calcul en Python pur dans le module de courbes, précision d'environ une demi-journée, suffisante ici. Pleine lune → `level` (3 % par défaut), nouvelle lune → `min_level` (0 % par défaut, nuit noire comme en nature). Avec `follow_phase: false`, niveau fixe `level`.
- Le `sensor` de chaque canal `moon` expose en attributs la phase (nom : nouvelle lune, premier croissant…) et l'éclairement en %.

**Conflit possible** : sur une lampe RGB, le canal `moon` peut être la même composante que `blue`. Règle : quand deux rôles visent la même cible, on prend le **maximum**.

## 9. Envoi aux lampes

Un coordinateur par aquarium calcule et envoie pour toutes ses lampes. Les sous-entrées lampes n'ont pas de coordinateur propre.

- Toutes les `update_interval` secondes, on calcule l'intensité de chaque canal, puis on regroupe par entité `light` cible.
  - `single` : `light.turn_on` avec `brightness` (0-255), ou `turn_off` à 0.
  - `color` : `light.turn_on` avec `rgb_color` / `rgbw_color` / `rgbww_color` (composantes 0-255) et `brightness: 255`, ou `turn_off` si toutes les composantes sont à 0.
  - Le mode couleur est lu dans `supported_color_modes` de l'entité au moment de la configuration de la lampe.
  - Lampes `color_temp` seules : traitées comme `single`, la température est laissée telle quelle. (Choix du développeur, possible extension plus tard.)
- **Anti-spam** (conservé de l'existant) : on n'envoie que si la valeur 0-255 envoyée change pour au moins une composante, ou si un changement vient d'avoir lieu (programme, options, maintenance, retour d'indisponibilité).
- Une lampe `unavailable` est ignorée et réessayée au cycle suivant. Une erreur d'envoi est journalisée sans bloquer les autres lampes.
- Si l'entité accepte `transition`, on envoie `transition = update_interval` pour lisser les paliers. (Choix du développeur, à désactiver si une lampe réagit mal.)

## 10. Entités

**Par aquarium** (appareil « Bac salon ») :

| Entité | Rôle |
|---|---|
| `select` Programme | programme actif |
| `switch` Cycle automatique | pilote ou non les lampes (existant) |
| `switch` Maintenance | voir §11 |
| `number` Intensité max | 0-100 % |
| `sensor` Phase | `night`, `sunrise`, `day`, `siesta`, `sunset`, `maintenance`, `off` (cycle coupé). Calculée sur le rôle principal du programme, `white` ou à défaut le premier rôle. |
| `sensor` Fin de maintenance | horodatage ou indisponible |

**Par lampe** (appareil enfant, relié à l'aquarium) :

| Entité | Rôle |
|---|---|
| `sensor` Intensité par canal | %, avec en attributs l'intensité brute de la courbe, le point précédent et le suivant |
| `select` Programme de la lampe | « Suivre l'aquarium » ou un programme particulier |

**Services** :
- `aquarium_light.start_maintenance` (aquarium, `duration_min` en option, `level` en option)
- `aquarium_light.stop_maintenance`
- `aquarium_light.set_program`

Prévus pour l'étape 3, dans l'étape 1 seulement si c'est simple :
- commande websocket `aquarium_light/get_programs`
- service `aquarium_light.save_program`

## 11. Maintenance

- Activer le switch : tous les canaux de l'aquarium **hors `moon`** passent à `maintenance.level` (100 % par défaut), sans `max_intensity`. Le canal `moon` est éteint.
- Retour automatique au bout de `duration_min` (60 par défaut). On peut aussi couper le switch à la main.
- La maintenance fonctionne **même si le cycle automatique est coupé**. En sortant, on revient à l'état précédent : courbe si le cycle est actif ; sinon on laisse la lampe allumée et on arrête de la piloter. (Choix du développeur.)
- L'heure de fin est conservée dans le stockage. Après un redémarrage, la maintenance reprend avec le temps restant, ou s'arrête si l'heure est dépassée.

## 12. Configuration (interface)

- **Ajouter l'intégration** : nom de l'aquarium, type d'eau, puis directement l'assistant « Ajouter une lampe », pour qu'un débutant finisse en une seule fois.
- **Configurer (aquarium)**, sous forme de menu :
  - Programmes : créer, renommer, dupliquer, supprimer. Pour chaque rôle, éditer la courbe en mode simple (formulaire heures et curseurs) ou avancé (ajout ou suppression de points, ou JSON comme aujourd'hui).
  - Maintenance (niveau, durée).
  - Fréquence de mise à jour.
  - Type d'eau.
- **Ajouter une lampe / Configurer (lampe)** :
  1. Nom et type (`single`, `color`, `multi`).
  2. Choix de l'entité ou des entités. Pour `color`, les composantes sont proposées selon le mode couleur détecté.
  3. Pour chaque canal : rôle, coefficient, décalage.
  4. Programme : suivre l'aquarium ou un programme particulier.
- Validation avec messages traduits : heures invalides, sieste hors de la journée, rampe plus longue que la demi-journée, même entité dans deux lampes du même aquarium…
- Une même entité `light` ne peut appartenir qu'à **un seul aquarium**, pour éviter deux pilotes sur une même lampe.

## 13. Programmes de départ

Ce sont des valeurs indicatives, que le développeur peut ajuster. Elles doivent être raisonnables pour un bac moyen.

- **Eau douce** :
  - « Normal » : `white` simple 10:00 → 20:00, rampe 60 min, pic 80 % ; `red` (si présent) identique à 40 % ; `blue` 20 % ; `moon` 3 % la nuit.
  - « Anti-algues » : même forme, 6 h de lumière, pic 60 %, sieste 13:00-15:00 à 20 %.
- **Eau de mer** :
  - « Récif » : `blue`/`actinic` simple 09:00 → 21:00, pic 90 % ; `white` 11:00 → 19:00, pic 60 % ; `uv` 11:00 → 19:00, 30 % ; `moon` 3 %.
  - « Acclimatation douce » : même chose à 50 %, en attendant l'étape 2.
- Le profil « Entretien » actuel disparaît : il est remplacé par le switch Maintenance.

## 14. Migration de l'installation existante

L'entrée version 1 (une lampe, profils 0-255) devient la version 2 :
- un aquarium nommé d'après le titre actuel, de type eau douce ;
- une sous-entrée lampe `single` sur l'entité actuelle, avec un canal de rôle `white` ;
- chaque profil existant (sauf « Entretien ») devient un programme avec une courbe `white` avancée, linéaire, dont les valeurs sont converties de 0-255 en %, en gardant une décimale ;
- le programme actif et l'état du cycle automatique sont conservés ;
- les identifiants (`unique_id`) des entités actuelles sont conservés quand l'entité existe encore (select, switch, sensor), pour ne pas casser les tableaux de bord.

Un test reproduit l'installation actuelle du propriétaire et vérifie qu'après la migration, la courbe donne les mêmes valeurs à ±0,5 % près.

## 15. Prévu pour l'étape 2 (dès maintenant dans le modèle)

- **Acclimatation**, par aquarium : `{start_date, days, start_level: %}`. Coefficient qui monte linéairement de `start_level` à 100 % sur `days` jours. Il s'applique comme `max_intensity`.
- **Lune, option** : allumer le canal `moon` seulement quand la lune est réellement levée (heures de lever/coucher de la lune pour la position de la maison, via `astral`), en plus de la phase déjà gérée à l'étape 1.
- **Nuages** : en journée, baisses aléatoires de `blue` et `white` (profondeur, fréquence, durée). Elles sont reproductibles pour une même graine, pour pouvoir les tester.
- **Vrai soleil** : en mode simple, `sunrise` et `sunset` peuvent valoir `sun` ± un décalage, calculés pour la position de la maison dans Home Assistant.
- Le calcul de l'intensité d'un canal est donc organisé comme **une chaîne de coefficients** : courbe (dont phase de la lune) → nuages → acclimatation → scale → max. Chaque effet de l'étape 2 s'y ajoute sans toucher au reste.

## 16. Prévu pour l'étape 3 (carte graphique)

- Carte Lovelace en JavaScript, publiée avec l'intégration ou dans un dépôt séparé (choix à faire à l'étape 3).
- Elle lit les programmes via websocket, affiche une courbe par rôle sur 24 h avec un curseur sur l'heure actuelle, permet de déplacer des points et d'enregistrer via `save_program`.
- L'étape 1 doit donc garder les programmes dans un format JSON stable et documenté.

## 17. Tests

- `curve` : forme en S, sieste, passage de minuit, mode points linéaire et lissé, conversion simple → points, validations.
- Combinaison des coefficients, maximum en cas de conflit de rôles.
- Envoi : `single`, `rgb`, `rgbw`, `multi`, anti-spam, lampe indisponible, erreur d'envoi.
- Maintenance : activation, retour automatique, redémarrage pendant la maintenance.
- Configuration : création d'un aquarium + lampe, ajout et modification de sous-entrées, erreurs.
- Migration depuis la version 1.

## 18. Laissé au développeur

- Structure exacte des fichiers et des classes.
- Valeurs précises des programmes de départ.
- Ordre et libellés des écrans de configuration, dans le respect du §12.
- Version minimale exacte de Home Assistant.
