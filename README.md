# Fridge Manager

Intégration Home Assistant (custom) pour gérer le contenu de plusieurs congélateurs.

## État (v0.1.0)

- Fait : modèle de données, services, capteurs (`Produits`, `Bientôt périmés`, `Périmés`), options (seuil en jours).
- À faire : panneau (UI), base Open Food Facts locale (recherche), scan code-barres (reporté).

## Modèle

- Congélateurs, tiroirs (par congélateur), produits (`qty` entier >= 1, `expires_on` figée à l'ajout).
- Durée par catégorie (jours) : catégories fixes, seule la durée est modifiable. Modifier une durée ne recalcule pas les produits existants.
- Un premier congélateur « Congélateur » est créé si l'inventaire est vide.
- Stockage : `.storage/fridge_manager.inventory`.

## Services

Écriture uniquement par services (`fridge_manager.*`) ; `add_item`, `add_freezer`, `add_location`, `add_favorite` renvoient `{id}` (réponse de service).
`add_item`, `update_item`, `consume_item`, `remove_item`, `move_item`, `add/update/remove_freezer`, `add/update/remove_location`, `set_category_duration`, `add/remove_favorite`.
Suppression d'un congélateur ou d'un tiroir refusée s'il reste des produits ; le dernier congélateur est insuppressible.

## Capteurs

Comptent des produits (lignes), pas des quantités. `Bientôt périmés` exclut les périmés. L'attribut `freezers` de `Produits` donne les compteurs et les ids par congélateur. Rafraîchis à minuit (heure HA).

## Installation

Copier `custom_components/fridge_manager/` dans `/config/custom_components/`, redémarrer HA Core, puis Paramètres > Appareils et services > Ajouter.

## Développement

- Tests logique : `python3 -m unittest discover -s tests`
- HA de dev (jamais la prod) :
  `docker run -d --name fridge_manager_dev -p 8123:8123 -e TZ=Europe/Paris -v "$PWD/dev_config:/config" -v "$PWD/custom_components/fridge_manager:/config/custom_components/fridge_manager" ghcr.io/home-assistant/home-assistant:stable`
  (`dev_config/` est ignoré par git ; y mettre `default_config:` dans `configuration.yaml`). Changement Python : `docker restart fridge_manager_dev`.
