# Fridge Manager

Intégration Home Assistant (custom) pour gérer le contenu de plusieurs congélateurs. Licence MIT (`LICENSE`) ; les données Open Food Facts restent sous ODbL et la table Ciqual sous CC BY 4.0 (voir plus bas).

- Version 0.1.0. HA 2024.12 minimum (`hacs.json`).
- À faire : scan code-barres (reporté), test du panneau dans l'app Companion.

## Installation

- HACS (dépôt personnalisé) ou copie de `custom_components/fridge_manager/` dans `/config/custom_components/`.
- Redémarrer HA Core, puis Paramètres > Appareils et services > Ajouter.
- Option : seuil « bientôt périmé » en jours (relu à chaque calcul, sans rechargement de l'intégration).

## Modèle

- Congélateurs, tiroirs (par congélateur), produits : `qty` entier, `unit` texte libre (« unité » par défaut : paquet, portion…), `expires_on` figée à l'ajout.
- Durée par catégorie (jours) : catégories fixes, seule la durée est modifiable. Modifier une durée ne recalcule pas les produits existants.
- Un premier congélateur « Congélateur » est créé si l'inventaire est vide.
- Stockage : `.storage/fridge_manager.inventory`. Si le fichier est corrompu, HA le renomme en `.corrupt.<date>` (récupérable à la main) et l'intégration repart d'un inventaire vide : prévoir des sauvegardes HA.

## Services

Écriture uniquement par services (`fridge_manager.*`).

- Produits : `add_item`, `update_item`, `consume_item`, `undo_consume`, `remove_item`, `move_item`.
- Congélateurs et tiroirs : `add/update/remove_freezer`, `add/update/remove_location`, `reorder_freezers(ids)`, `reorder_locations(freezer_id, ids)` (liste complète exigée).
- Réglages : `set_category_duration`, `add/remove_favorite`, `refresh_off_db`.
- Réponses de service : `add_item`, `add_freezer`, `add_location`, `add_favorite` renvoient `{id}` ; `consume_item` renvoie `{remaining, event_id}`.
- `add_favorite` ne crée pas de doublon (même nom et même marque, casse ignorée) : il renvoie l'id du favori existant.
- `remove_freezer` est refusé s'il reste des produits sans `move_to_freezer_id` (`move_to_location_id` optionnel). `remove_location` accepte les mêmes champs ; sans eux, ses produits passent « sans tiroir ». Le dernier congélateur est insuppressible.

## WebSocket

- `fridge_manager/list` : état complet.
- `fridge_manager/subscribe` : état complet poussé à chaque changement et à minuit (heure HA, pour les statuts de péremption).
- `fridge_manager/search` : aliments frais Ciqual (5 max, en premier) puis produits OFF ; `ciqual_only: true` exclut OFF (autocomplétion du champ Nom).
- `fridge_manager/history` : `limit` (200 par défaut, 2000 max), non inclus dans `subscribe`.

## Aliments frais (Ciqual)

- `custom_components/fridge_manager/ciqual.json` : 182 fruits et légumes frais (libellés « cru ») extraits de la table Ciqual 2025 de l'Anses, livrés avec l'intégration (aucun téléchargement, disponibles sans la base OFF).
- Catégorie (`fruits` ou `legumes`) tirée du sous-groupe Ciqual ; une variante par nom (« Pomme, chair et peau, crue » → « Pomme »). Les aliments cuits, surgelés, en conserve, séchés ou transformés sont écartés. Pas de marque. Image : emoji (pour la plupart des aliments) rendu en SVG `data:` par la police du système, donc aucun fichier tiers embarqué et un rendu variable selon l'appareil ; les autres gardent l'icône de la catégorie. Le champ `emoji` est posé par `tools/build_ciqual.py` (table de motifs, emoji Unicode <= 13).
- Recherche : sans accents ni casse, chaque mot de la requête doit préfixer un mot du nom ; nom commençant par la requête d'abord, puis le plus court.
- Régénération : `python3 tools/build_ciqual.py [alim.xml]` (version épinglée : Zenodo 17550133, 2025-11-03).
- Données © Anses, Table Ciqual 2025, licence CC BY 4.0 (citation obligatoire).

## Base Open Food Facts (locale)

- Base SQLite FTS5 construite depuis l'export CSV d'Open Food Facts : `<dossier média>/fridge_manager/fridge_manager_off.db` (`/media` sur HA OS).
- Contenu : produits vendus en France avec nom et code. Fiches incomplètes (marque, photo ou quantité manquante) écartées sauf si ≥ 20 scans : ~360 000 produits retenus sur ~1,18 M.
- Recherche : sans accents ni casse, préfixes acceptés, requêtes d'un seul caractère ignorées.
  - Sélection par popularité (`unique_scans_n`), puis fiches complètes ; pas de tri par pertinence (trop lent sur disque lent) ; affichage alphabétique.
  - Produits de même nom et même marque regroupés (quantités listées). Le nom générique est indexé.
  - Chaque ligne : marque, quantités, nom générique, catégorie OFF la plus précise, enseigne.
- Catégorie du produit déduite des `categories_tags` OFF (sinon « autre »).
- Premier téléchargement manuel : panneau > ⚙ Paramètres > Télécharger, ou service `refresh_off_db`.
  - Le CSV (~1,6 Go) est lu en flux, jamais écrit sur disque ; le panneau affiche la progression (téléchargement en %, produits retenus, puis indexation).
  - Ensuite, contrôle chaque nuit à 03:30 : mise à jour si la base a plus de 7 jours.
  - En cas d'échec, l'ancienne base reste utilisable. Un fichier vide ou corrompu passe en état « missing » avec le message d'erreur, sans bloquer l'intégration.
- Non mesuré sur matériel cible (HA Green). Sur un HA de dev Docker (Mac) : ~7 min avec journal et fsync SQLite désactivés pendant la construction ; avec journal activé sur le volume monté, la construction n'avait pas fini après ~14 min (interrompue).
- Sauvegardes : la base est dans le dossier média, pas dans `/config`. L'inventaire (`.storage`) est sauvegardé avec les réglages HA ; la base OFF ne l'est que si « Média » est coché dans la sauvegarde. Décocher « Média » pour l'exclure ; elle se re-télécharge depuis le panneau.
- Données © contributeurs Open Food Facts, licence ODbL (citation obligatoire ; une base dérivée redistribuée doit rester ouverte).

## Panneau

Entrée « Congélateurs » dans la barre latérale (`/fridge-manager`), JS natif sans build (`panel/panel.js`).

- **Liste** : groupée par congélateur puis tiroir (tiroirs repliables, tri par date d'expiration). Bouton flottant ＋ : ajouter un produit. Bouton ⏱ : historique. Mode étroit : bouton ☰ pour rouvrir le menu HA.
- **Filtre** : tous les mots doivent figurer dans le nom, la marque, la catégorie, le congélateur ou le tiroir ; sans accents ni casse.
  - Tolérant aux fautes : 1 faute dès 4 lettres, 2 dès 7, inversion de deux lettres comprise, comparées au début de chaque mot.
  - Un filtre actif déplie tous les tiroirs. Le ✕ (visible dès qu'un filtre ou un onglet de congélateur est actif) remet tout à zéro.
- **Détail** : consommer −1, ajouter +1 (journalisé en `adjusted`), modifier, dupliquer, supprimer, étoile ★ (jaune si favori) pour ajouter ou retirer des favoris.
  - Annulation par toast (5 s) pour : favoris, suppression d'un produit (recrée le produit sous un nouvel id), consommation, renommage, durée enregistrée.
  - Plusieurs consommations rapprochées partagent un seul toast.
- **Ajout** : recherche OFF avec autocomplétion (250 ms après la dernière frappe, ≥ 2 caractères) ; le ✕ à côté du champ efface la recherche et les résultats.
  - Le champ Nom propose les favoris puis Ciqual (pas OFF), même délai. Le bouton « Retirer l'image » (formulaire d'ajout, de modification et de duplication) supprime l'image d'une suggestion erronée ; en modification, l'image du produit est effacée à l'enregistrement.
  - Les favoris correspondants (même tolérance que le filtre, 5 au plus) passent en premier, marqués ★, et masquent les doublons OFF.
  - Le champ « Nom » propose aussi les favoris dès la première lettre (ajout seulement, pas à la modification) ; un ✕ ou Échap masque ces suggestions.
- **Paramètres** (⚙) : base OFF ; un écran par congélateur (nom et tiroirs enregistrés à la sortie du champ, ordre par ↑↓, création avec N tiroirs « Tiroir 1…N ») ; écran des durées (pastille « Modifiée », retour au défaut) ; écran des favoris (vignette, suppression ✕ avec toast « Annuler » qui recrée le favori, pas de renommage).
- **Suppression d'un tiroir ou congélateur non vide** : feuille de choix, produits « sans tiroir » (par défaut pour un tiroir) ou déplacés vers un autre tiroir ou congélateur.
- **Navigation** : chaque changement d'écran ajoute une entrée à l'historique du navigateur ; ← et le retour système reviennent à l'écran précédent. Le brouillon d'un formulaire est abandonné au retour, sans confirmation.
- **Rendu** : un envoi du serveur ne redessine pas l'écran tant qu'un champ a le focus.
- Testé seulement dans un viewport simulé de 390 px (iframe) sur un navigateur de bureau, pas dans l'app Companion.

## Historique

- Journal `history` dans l'inventaire (`.storage`) : un événement par ajout (`added`), consommation (`consumed`, y compris l'unité qui vide le produit), suppression manuelle (`removed`) ou changement de quantité par `update_item` (`adjusted`, `qty` signée).
- Champs : `id`, `item_id`, date UTC, nom, marque, quantité, unité, congélateur (les produits supprimés disparaissent de l'inventaire, le journal garde le nom). Borné aux 2000 derniers événements.
- Annulation : `undo_consume(event_id)` rend la quantité au produit s'il existe encore (état courant conservé), sinon le recrée avec son id d'origine (copie stockée dans l'événement quand la consommation l'a vidé), puis retire l'événement.
  - Refusée si l'événement est inconnu ou déjà annulé, si le produit a été supprimé après une consommation partielle, ou si son congélateur n'existe plus (un tiroir supprimé devient « sans tiroir »).
  - Le panneau regroupe les consommations rapprochées (moins de 5 s entre deux) dans un seul toast qui les annule toutes, dans l'ordre inverse.

## Capteurs

- `Produits`, `Bientôt périmés`, `Périmés` : comptent des produits (lignes), pas des quantités. `Bientôt périmés` exclut les périmés.
- L'attribut `freezers` de `Produits` donne les compteurs et les ids par congélateur.
- Rafraîchis à minuit (heure HA).

## Développement

- Tests logique : `python3 -m unittest discover -s tests`
- HA de dev (jamais la prod) :
  `docker run -d --name fridge_manager_dev -p 8123:8123 -e TZ=Europe/Paris -v "$PWD/dev_config:/config" -v "$PWD/dev_media:/media" -v "$PWD/custom_components/fridge_manager:/config/custom_components/fridge_manager" ghcr.io/home-assistant/home-assistant:stable`
  (`dev_config/` est ignoré par git ; y mettre `default_config:` dans `configuration.yaml`). Changement Python : `docker restart fridge_manager_dev`.
