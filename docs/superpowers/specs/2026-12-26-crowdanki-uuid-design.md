# Adopter les installations CrowdAnki et Brain Brew (`crowdanki_uuid`)

Validé par Nayan le 26 décembre 2026.

## Pourquoi

CrowdAnki donne au modèle de note et au deck un id Anki aléatoire dans chaque collection. L'add-on ne reconnaît un modèle existant que par `anki_id` ou par son propre marqueur, si bien qu'un apprenant qui a installé un deck par CrowdAnki (Ultimate Geography, Anki-xiehanzi…) et s'y abonne voit toutes ses notes ignorées (`foreign_note`). CrowdAnki garde pourtant une clé stable, `crowdanki_uuid`, au premier niveau du dict du modèle et du deck (`crowd_anki/utils/uuid.py`, `json_serializable.py`, CrowdAnki `861eb91`).

## Objectifs et non-objectifs

- Un abonnement reprend le modèle CrowdAnki, et donc les notes existantes avec leur historique ; les éditions suivantes s'appliquent normalement.
- Non-objectif : écrire `crowdanki_uuid` dans ce qu'Engrami crée ; changer le traitement des notes déjà différentes de l'édition au premier abonnement (`no_base_conflict`, inchangé).
- Anti-objectif : prendre un modèle d'un autre abonnement, ou deviner entre plusieurs candidats.

## Approches

- **A (retenue)** : `notetypes[].crowdanki_uuid` et `deck.crowdanki_uuid`, chaînes optionnelles, même nom que dans CrowdAnki, sur le modèle de `anki_id`.
- B : un objet générique `match: {…}`, surdimensionné pour un cas.
- C : reconnaissance par le nom, sans changer le format ; fragile (renommages, doublons).

## Format

- `crowdanki_uuid` : chaîne non vide, au plus 64 caractères, comparée telle quelle (pas de contrôle de forme : un UUID d'Ultimate Geography n'est pas RFC valide). Ajoutée en engrami 0.5.0 ; un lecteur qui l'ignore ne perd rien (lecteurs non stricts : add-on, hub).
- Spec, schéma JSON, vérificateur, types, `full.json`, exemples invalides.

## Add-on

- Modèle : id mémorisé, puis `anki_id`, puis marqueur Engrami, puis `crowdanki_uuid`. Les ids d'autres abonnements sont exclus. Plusieurs candidats : celui qui contient déjà des notes de l'édition s'il est seul, sinon aucune adoption.
- Structure incompatible après adoption : plan bloqué avec le message habituel (comme `anki_id`).
- Deck racine : id mémorisé, `anki_id`, `crowdanki_uuid` (un seul deck non filtré), puis nom.

## Tests

Collection qui simule une installation CrowdAnki (UUID présent, id aléatoire, révisions) : adoption sans doublon, historique gardé, mise à jour suivante appliquée. Ambiguïtés, modèle d'un autre abonnement, deck renommé, vérificateur et schéma.
