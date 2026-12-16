# Fridge Manager

Intégration Home Assistant (custom) pour gérer le contenu de plusieurs congélateurs.

## État (v0.1.0)

- Fait : modèle de données, services, capteurs (`Produits`, `Bientôt périmés`, `Périmés`), options (seuil en jours), base Open Food Facts locale, WebSocket (`fridge_manager/list`, `subscribe`, `search`), panneau « Congélateurs » (liste groupée par congélateur et tiroir, écran de détail, ajout, modification/déplacement, duplication, favoris, annulation d'une consommation, historique des ajouts/consommations/suppressions, paramètres : écran par congélateur, tiroirs, suppression avec déplacement, ordre, création avec tiroirs, durées de conservation).
- À faire : scan code-barres (reporté), test du panneau dans l'app Companion.

## Modèle

- Congélateurs, tiroirs (par congélateur), produits (`qty` entier >= 1, `unit` texte libre de 20 caractères max, « unité » par défaut — paquet, portion…, `expires_on` figée à l'ajout).
- Durée par catégorie (jours) : catégories fixes, seule la durée est modifiable. Modifier une durée ne recalcule pas les produits existants.
- Un premier congélateur « Congélateur » est créé si l'inventaire est vide.
- Stockage : `.storage/fridge_manager.inventory`. Si le fichier est corrompu, HA le renomme en `.corrupt.<date>` (récupérable à la main) et l'intégration repart d'un inventaire vide : prévoir des sauvegardes HA.

## Services

Écriture uniquement par services (`fridge_manager.*`) ; `add_item`, `add_freezer`, `add_location`, `add_favorite` renvoient `{id}` (réponse de service). `add_favorite` ne crée pas de doublon (même nom et même marque, casse ignorée) : il renvoie l'id du favori existant.
`add_item`, `update_item`, `consume_item` (renvoie `{remaining, event_id}`), `undo_consume`, `remove_item`, `move_item`, `add/update/remove_freezer`, `add/update/remove_location`, `reorder_freezers`, `reorder_locations`, `set_category_duration`, `add/remove_favorite`.
Suppression d'un congélateur ou d'un tiroir refusée s'il reste des produits ; le dernier congélateur est insuppressible.

## Base Open Food Facts (locale)

- Recherche texte dans une base SQLite FTS5 construite depuis l'export CSV d'Open Food Facts (produits vendus en France, avec nom et code ; fiches incomplètes — marque, photo ou quantité manquante — écartées sauf si ≥ 20 scans) : `<dossier média>/fridge_manager/fridge_manager_off.db` (`/media` sur HA OS), ~1,18 M de produits sans ce filtre, ~360 000 avec. Sans accents ni casse, préfixes acceptés, requêtes d'un seul caractère ignorées. Sélection des résultats par popularité (`unique_scans_n`), puis fiches complètes (marque, photo, quantité) — pas de tri par pertinence, trop lent sur disque lent —, affichés par ordre alphabétique ; produits de même nom et même marque regroupés (quantités listées) ; chaque ligne affiche marque, quantités, nom générique, catégorie OFF la plus précise et enseigne. Le nom générique est indexé pour la recherche. Autocomplétion dans le panneau : suggestions 250 ms après la dernière frappe (≥ 2 caractères). Un bouton ✕ à côté du champ efface la recherche et les résultats. Les favoris correspondants (même tolérance que le filtre, 5 au plus) passent en premier, marqués ★, et masquent les doublons OFF ; le champ « Nom » propose aussi les favoris dès la première lettre (ajout seulement, pas à la modification) ; un ✕ ou Échap masque ces suggestions).
- Premier téléchargement manuel : panneau > ⚙ Gérer > Télécharger, ou service `fridge_manager.refresh_off_db`. Le CSV (~1,6 Go) est lu en flux, jamais écrit sur disque ; le panneau affiche la progression (téléchargement en %, produits retenus, puis indexation). Ensuite, contrôle chaque nuit à 03:30 : mise à jour si la base a plus de 7 jours. En cas d'échec, l'ancienne base reste utilisable.
- Mesuré sur un HA de dev Docker (Mac) : ~7 min avec journal et fsync SQLite désactivés pendant la construction. Avec journal activé sur le volume monté, la construction n'avait pas fini après ~14 min (interrompue). Non mesuré sur HA Green.
- La base est dans le dossier média, pas dans `/config` : l'inventaire (`.storage`) est sauvegardé avec les réglages HA, la base OFF ne l'est que si « Média » est inclus dans la sauvegarde (la décocher ; elle se re-télécharge depuis le panneau).
- Catégorie du produit déduite des `categories_tags` OFF (sinon « autre »).
- Données © contributeurs Open Food Facts, licence ODbL (citation obligatoire ; une base dérivée redistribuée doit rester ouverte).

## Panneau

Entrée « Congélateurs » dans la barre latérale (`/fridge-manager`), JS natif sans build (`panel/panel.js`). Lecture par WebSocket `subscribe` (état complet poussé à chaque changement), écriture par services. Liste groupée par congélateur puis tiroir (tiroirs repliables, tri par date d'expiration) ; champ de filtre en haut de la liste (tous les mots doivent figurer dans le nom, la marque, la catégorie, le congélateur ou le tiroir ; sans accents ni casse, tolérant aux fautes de frappe : 1 faute dès 4 lettres, 2 dès 7, inversion de deux lettres comprise, comparées au début de chaque mot ; un filtre actif déplie tous les tiroirs ; le bouton ✕ à côté du champ, visible dès qu'un filtre ou un onglet de congélateur est actif, remet tout à zéro) ; toucher un produit ouvre son détail (consommer −1, ajouter +1 — journalisé en `adjusted` —, modifier, dupliquer, étoile ★ (jaune si favori) pour ajouter/retirer des favoris avec toast « Annuler », supprimer, avec toast « Annuler » qui recrée le produit sous un nouvel id). « −1 » consomme une unité et affiche un toast « Annuler » (5 s) : l'annulation (`undo_consume`) remet l'unité, ou recrée le produit avec son id s'il avait été supprimé à 0 ; plusieurs consommations rapprochées partagent un seul toast. Paramètres (⚙) : base OFF, un écran par congélateur (nom et tiroirs enregistrés à la sortie du champ avec toast « Annuler », ordre par boutons ↑↓, création avec N tiroirs « Tiroir 1…N »), écran des durées (pastille « Modifiée », retour au défaut, toast « Annuler » à l'enregistrement). Écran des favoris (liste avec vignette, suppression ✕ avec toast « Annuler » qui recrée le favori ; pas de renommage). Supprimer un tiroir ou un congélateur non vide ouvre une feuille : produits « sans tiroir » (tiroir, par défaut) ou déplacés vers un autre tiroir/congélateur. Services : `remove_freezer` exige `move_to_freezer_id` s'il contient des produits (`move_to_location_id` optionnel) ; `remove_location` accepte les mêmes champs, sans eux ses produits passent « sans tiroir » ; `reorder_freezers(ids)` et `reorder_locations(freezer_id, ids)` exigent la liste complète. Navigation : chaque changement d'écran ajoute une entrée à l'historique du navigateur ; ← et le retour système/navigateur reviennent à l'écran précédent (après enregistrement, création ou suppression, retour à l'écran d'origine). Le brouillon d'un formulaire est abandonné au retour, sans confirmation. Bouton flottant ＋ (liste) : ajouter un produit. Bouton ⏱ : historique (200 derniers événements, du plus récent au plus ancien). Mode étroit : bouton ☰ pour rouvrir le menu HA. Testé seulement dans un viewport simulé de 390 px (iframe) sur un navigateur de bureau, pas dans l'app Companion.

## Historique

Journal `history` dans l'inventaire (`.storage`) : un événement par ajout (`added`), consommation (`consumed`, y compris l'unité qui vide le produit), suppression manuelle (`removed`) ou changement de quantité par `update_item` (`adjusted`, `qty` signée), avec `id`, `item_id`, date UTC, nom, marque, quantité, unité et congélateur (les produits supprimés disparaissent de l'inventaire, le journal garde donc le nom). Borné aux 2000 derniers événements. Lecture : WebSocket `fridge_manager/history` (`limit`, 200 par défaut), non inclus dans `subscribe`.

Annulation : `consume_item` renvoie `{remaining, event_id}` ; `undo_consume(event_id)` rend la quantité au produit s'il existe encore (état courant conservé), sinon le recrée avec son id d'origine (copie stockée dans l'événement quand la consommation l'a vidé), puis retire l'événement du journal. Refusée si l'événement est inconnu ou déjà annulé, si le produit a été supprimé après une consommation partielle, ou si son congélateur n'existe plus (le tiroir supprimé devient « sans tiroir »). Le panneau regroupe les consommations rapprochées (moins de 5 s entre deux) dans un seul toast « Annuler » qui les annule toutes, dans l'ordre inverse.

## Capteurs

Comptent des produits (lignes), pas des quantités. `Bientôt périmés` exclut les périmés. L'attribut `freezers` de `Produits` donne les compteurs et les ids par congélateur. Rafraîchis à minuit (heure HA).

## Installation

Copier `custom_components/fridge_manager/` dans `/config/custom_components/`, redémarrer HA Core, puis Paramètres > Appareils et services > Ajouter.

## Développement

- Tests logique : `python3 -m unittest discover -s tests`
- HA de dev (jamais la prod) :
  `docker run -d --name fridge_manager_dev -p 8123:8123 -e TZ=Europe/Paris -v "$PWD/dev_config:/config" -v "$PWD/dev_media:/media" -v "$PWD/custom_components/fridge_manager:/config/custom_components/fridge_manager" ghcr.io/home-assistant/home-assistant:stable`
  (`dev_config/` est ignoré par git ; y mettre `default_config:` dans `configuration.yaml`). Changement Python : `docker restart fridge_manager_dev`.
