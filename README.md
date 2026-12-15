# Discord Gacha Bot (Peace-Bot)

> Bot Discord de jeu de collection type *gacha* : tirages de cartes par rareté, économie virtuelle,
> échanges entre joueurs, raids de boss, duels classés et expéditions. Toutes les données de jeu
> sont stockées en SQLite.

Projet personnel · 2025 · Python

![Python](https://img.shields.io/badge/Python-3776AB?style=flat&logo=python&logoColor=white)
![discord.py](https://img.shields.io/badge/discord.py-5865F2?style=flat&logo=discord&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-07405E?style=flat&logo=sqlite&logoColor=white)
![Pillow](https://img.shields.io/badge/Pillow-3776AB?style=flat&logo=python&logoColor=white)

## Fonctionnalités

| Domaine | Commandes |
|---|---|
| Tirages | `!roll`, `!multiroll`, `!scratch`, `!sugoroku`, `!package`, `!lootbox` : taux par rareté (N → SCR), système de *pity*, temps de recharge |
| Collection | `!collection`, `!fav`, `!fuse`, `!convert` (doublons → fragments), `!profile` |
| Économie | `!daily`, `!shop`, `!buy`, `!sell`, `!missions`, `!claim` |
| Échanges | `!trade_offer` / `accept` / `cancel`, place de marché (`!market_sell`, `!market_buy`, `!market_list`) |
| Multijoueur | guildes (`!guildcreate`, `!guildjoin`), raids de boss (`!raid`, `!attack`), équipes et `!duel` classés (`!ranks`) |
| Expéditions | `!expedition` : missions chronométrées avec butin aléatoire |

Les images de tirage (cadre de rareté + illustration + numéro d'impression) sont générées à la
volée avec **Pillow**. Le dossier `web/` contient une maquette de portail web (simulateur de tirage,
expéditions, roadmap) en HTML/CSS/JS.

## Architecture

```
Bott.py           Point d'entrée : configuration, journal des messages supprimés, aide interactive
gacha_cog.py      Cog principal : logique de jeu, ~25 tables SQLite (inventaires, pity, échanges,
                  raids, guildes, expéditions…), génération d'images
web/              Maquette du portail web
```

## Lancer le bot

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp configuration.example.json configuration.json   # préfixe et salon de logs
export DISCORD_TOKEN=...                            # token du bot (jamais dans le code)
python Bott.py
```

Le bot a besoin des *intents* `members` et `message_content` (à activer dans le portail
développeur Discord).

## Ce que j'ai appris

- Modéliser un jeu complet en base relationnelle : inventaires, transactions entre joueurs,
  état de raids partagés, compteurs de pity.
- Gérer l'asynchrone de `discord.py` (tâches longues déportées hors de la boucle d'événements).
- Garder les secrets hors du dépôt (variable d'environnement, fichier de config ignoré par Git).

---

Projet de fan non commercial : les illustrations de personnages appartiennent à leurs auteurs.
