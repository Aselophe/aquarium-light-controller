# Aquarium Light Controller

Programmateur d'éclairage d'aquarium pour Home Assistant. Il gère plusieurs aquariums, plusieurs lampes par aquarium et plusieurs canaux par lampe. Les transitions imitent le soleil, la lumière de nuit suit la phase réelle de la lune, et un bouton maintenance donne une lumière fixe pour l'entretien. Il convient à l'eau douce comme à l'eau de mer.

L'intégration pilote les entités `light` que Home Assistant connaît déjà (ESPHome, Tuya, WLED, Zigbee, Hue…). Elle ne parle à aucun matériel directement.

## Installation

**Avec HACS** : HACS → menu ⋮ → *Dépôts personnalisés* → ajouter `https://github.com/Aselophe/aquarium-light-controller` (catégorie *Intégration*), installer **Aquarium Light Controller**, puis redémarrer Home Assistant.

**À la main** : copier `custom_components/aquarium_light/` dans `config/custom_components/`, puis redémarrer.

Il faut Home Assistant **2025.7** ou plus récent.

## Démarrage

1. **Paramètres → Appareils et services → Ajouter une intégration → Aquarium Light Controller**.
2. Donner un nom à l'aquarium (« Bac salon ») et choisir le type d'eau. Ce choix fournit des programmes de départ adaptés, que vous pourrez modifier ensuite.
3. Choisir la ou les entités lumière de la première lampe, puis le **rôle** de chaque canal.

Pour ajouter d'autres lampes, utilisez **Ajouter une lampe** sur la carte de l'aquarium. Pour ajouter un autre aquarium, utilisez **Ajouter une entrée**.

## Carte graphique

L'intégration fournit une carte de tableau de bord qui affiche les courbes de la journée (0 h → 24 h) et permet de les régler au doigt ou à la souris. Rien à installer en plus : la carte est livrée avec l'intégration. Après une mise à jour, rechargez la page du navigateur.

**Ajouter la carte :** *Modifier le tableau de bord → Ajouter une carte → Aquarium Light*. Avec plusieurs aquariums, choisissez celui à afficher dans l'éditeur de la carte. En YAML :

```yaml
type: custom:aquarium-light-card
aquarium: 0123456789abcdef   # facultatif : identifiant de l'entrée, sinon le premier aquarium
```

**Ce qu'elle montre :** une courbe par couleur, la lune en zone grisée, un trait vertical pour l'heure actuelle, la phase en cours, l'éclairement de la lune, le programme actif (modifiable dans la liste) et un bouton **Maintenance**.

**Régler une courbe :**
- touchez une couleur sous le graphe pour la sélectionner : ses poignées apparaissent ;
- **courbe simple** : faites glisser le lever, la fin de montée (heure et maximum), le début de descente, le coucher et, s'il y a une sieste, son début, sa fin et son niveau ;
- **courbe par points** : faites glisser un point ; touchez une zone vide pour en ajouter un ; appui long ou double-clic sur un point pour le supprimer (le dernier point ne peut pas être supprimé) ;
- **lune** : faites glisser la poignée pour régler le niveau à la pleine lune ;
- les heures sont arrondies à 5 minutes, les intensités à 1 %. L'aperçu se met à jour pendant le glissement ;
- **Enregistrer** sauvegarde le programme actif ; **Annuler** revient à la version enregistrée. Si le réglage est invalide (par exemple une montée plus longue que la journée), la courbe s'affiche en pointillés avec un message, et **Enregistrer** reste grisé.

Modifier les courbes depuis la carte nécessite un compte administrateur.

## Lampes, canaux et rôles

Un **canal** est une composante d'une entité lumière. Chaque canal suit la courbe d'un **rôle** dans le programme actif : `white`, `blue`, `actinic`, `red`, `green`, `uv`, `moon`, ou un rôle libre de votre choix.

| Votre lampe | Ce qu'il faut faire |
|---|---|
| Lampe simple (luminosité seule) | 1 entité → 1 canal, par exemple `white` |
| Lampe RGB / RGBW / RGBWW | 1 entité → un canal par composante (r, g, b, w…) ; « Non utilisé » ignore une composante |
| Une entité par canal (fréquent avec ESPHome) | plusieurs entités dans la même lampe, une par canal |

Chaque canal a aussi :

- un **coefficient** : par exemple 80 % pour une rampe plus puissante ;
- un **décalage horaire** : par exemple +30 min pour que la lumière traverse le bac.

Une entité ne peut appartenir qu'à une seule lampe, et donc qu'à un seul aquarium.

Pour les lampes couleur, la couleur est envoyée normalisée et l'intensité passe par `brightness`. Une lampe qui prend en charge `transition` reçoit des transitions douces.

## Programmes et courbes

Un **programme** est une courbe par rôle. On choisit le programme actif avec le select **Programme** de l'aquarium. Chaque lampe peut aussi **suivre l'aquarium** ou avoir **son propre programme** (select *Programme de la lampe*).

Toutes les intensités sont en %. Les courbes se modifient dans **Configurer** sur l'aquarium. Il en existe trois types :

**Simple** : un lever et un coucher en forme de S, et une sieste en option.

```json
{"mode": "simple", "sunrise": "10:00", "sunset": "20:00", "ramp_min": 60, "peak": 80,
 "siesta": {"start": "13:00", "end": "15:00", "level": 20}}
```

**Points** : points saisis à la main. Entre le dernier et le premier point, la valeur du dernier point est maintenue. La transition entre points peut être `linear` ou `smooth`.

```json
{"mode": "points", "points": {"15:00": 0.4, "17:00": 60, "18:30": 74.5, "20:00": 60, "22:00": 0}, "interpolation": "linear"}
```

**Nuit** : la lumière de nuit, voir la section suivante.

```json
{"mode": "night", "level": 3, "min_level": 0, "follow_phase": true, "ramp_min": 30}
```

L'**édition avancée (JSON)** permet de modifier tous les programmes d'un coup, au format `{"programme": {"rôle": courbe}}`.

## Lumière de nuit et lune

Un canal de rôle `moon` s'allume entre le coucher et le lever de la courbe principale du programme : `white`, ou à défaut le premier rôle de jour. Avec `follow_phase`, son intensité suit la **phase réelle de la lune**. Elle vaut `min_level` à la nouvelle lune et `level` à la pleine lune. Le capteur du canal indique la phase et l'éclairement de la lune.

Le canal lune peut être une composante d'une lampe (par exemple le bleu d'une RGB), une entité séparée ou une lampe dédiée. Si deux rôles visent la même composante, c'est la valeur la plus forte qui est envoyée.

## Maintenance

Le switch **Maintenance** allume tous les canaux (sauf la lune) à une intensité fixe : 100 % par défaut. Il revient seul au programme après la durée réglée (60 min par défaut, 0 = jusqu'à l'arrêt manuel). La minuterie continue même si Home Assistant redémarre. Le niveau et la durée se règlent dans **Configurer → Maintenance**.

Des services permettent aussi de piloter l'aquarium depuis une automatisation :

- `aquarium_light.start_maintenance` (`aquarium`, `duration_min`, `level`) ;
- `aquarium_light.stop_maintenance` (`aquarium`) ;
- `aquarium_light.set_program` (`aquarium`, `program`).

## Entités

| Entité | Rôle |
|---|---|
| `select` Programme | programme actif de l'aquarium |
| `switch` Cycle automatique | pilotage automatique des lampes |
| `switch` Maintenance | lumière fixe d'entretien |
| `number` Intensité max | coefficient global de l'aquarium (0-100 %) |
| `sensor` Phase | nuit, lever, jour, sieste, coucher, maintenance, cycle arrêté |
| `sensor` Fin de maintenance | heure de retour automatique |
| `sensor` Intensité *rôle* (par canal) | intensité envoyée en %, avec le point précédent et le suivant |
| `select` Programme de la lampe | suivre l'aquarium ou un programme particulier |

Les lampes apparaissent comme des appareils rattachés à leur aquarium.

## Données (format stable)

- Une lampe : `{"modes": {"light.x": "rgbw"}, "channels": [{"entity_id": "light.x", "component": "r", "role": "red", "scale": 100, "offset_min": 0}]}`.
- Les modes possibles sont `brightness`, `rgb`, `rgbw` et `rgbww`.
- Les composantes possibles sont `brightness`, `r`, `g`, `b`, `w`, `cw` et `ww`.

## Mise à jour depuis la version 1

L'ancienne installation (une lampe, profils de 0 à 255) est convertie automatiquement :

- l'aquarium garde son nom et devient de type eau douce ;
- la lampe devient une lampe à un canal `white` ;
- les profils deviennent des programmes en points, convertis en % ;
- le profil « Entretien » est remplacé par le switch Maintenance ;
- le programme actif et le cycle automatique sont conservés.

Pensez à désactiver toute ancienne automatisation qui pilotait la même lampe.

## Tests

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements_test.txt
.venv/bin/pytest
node --test tests/js/   # logique de la carte (Node 20 ou plus)
```
