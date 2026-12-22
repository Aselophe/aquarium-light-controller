# Aquarium Light Controller

Intégration personnalisée Home Assistant (domaine `aquarium_light`) qui pilote la lampe d'un aquarium selon des courbes de luminosité horaires, avec plusieurs profils au choix.

## Installation

1. Copier `custom_components/aquarium_light/` dans le dossier `config/custom_components/` de Home Assistant (ou ajouter ce dépôt comme dépôt personnalisé dans HACS).
2. Redémarrer Home Assistant.
3. **Paramètres → Appareils et services → Ajouter une intégration → Aquarium Light Controller**, puis choisir la lampe.

## Entités

| Entité | Rôle |
|---|---|
| `select` Profil de courbe | Profil actif (Normal, Entretien, Anti-algues…) |
| `switch` Cycle automatique | Active / désactive le pilotage de la lampe |
| `sensor` Luminosité calculée | Valeur 0-255 de la courbe à l'instant présent |

## Profils

Format : `{"Nom": {"HH:MM": luminosité 0-255, ...}}`. Ils se modifient dans les options de l'intégration (**Configurer**) : édition JSON complète, ajout ou suppression de points, changement de lampe.

Profils par défaut :

- **Normal** : `{"15:00": 1, "17:00": 153, "18:30": 190, "20:00": 153, "22:00": 0}`
- **Entretien** : `{"00:00": 255, "23:59": 255}`
- **Anti-algues** : `{"16:00": 1, "17:30": 100, "19:30": 100, "21:00": 0}`

## Fonctionnement

- Toutes les 30 s, la luminosité est interpolée linéairement, à la seconde près, entre le point précédent et le point suivant du profil actif.
- Entre le dernier point de la journée et le premier, la valeur du dernier point est maintenue (un profil qui finit à 0 reste éteint la nuit).
- Si le cycle automatique est actif : `light.turn_on` avec la luminosité si elle est > 0, sinon `light.turn_off`. Une commande n'est envoyée que si la valeur arrondie a changé, ou si le profil, la lampe ou les options viennent de changer.
- Le profil actif et l'état du cycle automatique sont conservés après un redémarrage.

## Tests

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements_test.txt
.venv/bin/pytest
```
