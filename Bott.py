import os
from random import randint, choice
import random
import discord
from discord.ext import commands
import json
import asyncio
import sqlite3
from datetime import datetime
from discord import Embed

with open("configuration.json", "r") as config:
    data = json.load(config)
    # Le token ne doit jamais être versionné : variable d'environnement en priorité.
    token = os.environ.get("DISCORD_TOKEN") or data.get("token")
    prefix = data["prefix"]
    log_channel_id = data["log_channel_id"]

if not token:
    raise SystemExit("DISCORD_TOKEN manquant : voir configuration.example.json et le README.")

intents = discord.Intents.default()
intents.members = True  
intents.message_content = True  
intents.dm_messages = True  
intents.guilds = True

email = sqlite3.connect('emails.db')
em = email.cursor()
em.execute('''CREATE TABLE IF NOT EXISTS emails (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sender_id INTEGER,
                receiver_id INTEGER,
                timestamp TEXT,
                content TEXT
            )''')
email.commit()

conn = sqlite3.connect('economy.db')
c = conn.cursor()
c.execute('''CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                balance INTEGER DEFAULT 0
            )''')
conn.commit()


bot = commands.Bot(command_prefix='!', intents=intents)

initial_extensions = [
    "Cogs.help",
    "Cogs.ping"
]

if __name__ == '__main__':
    for extension in initial_extensions:
        try:
            bot.load_extension(extension)
        except Exception as e:
            print(f"Failed to load extension {extension}: {e}")



@bot.event
async def on_ready():
    print(f"Connecté en tant que {bot.user}")
    # await bot.change_presence(activity=discord.Activity(type=discord.ActivityType.playing, name=f"Hacking your webcam 𓀐𓂸🤰🏻 🤱🏻👨‍👩‍👧"))
    await bot.change_presence(activity=discord.Activity(type=discord.ActivityType.playing, name=f"Type !roll to begin and enjoy ;)"))
    print(f"Bot is ready and connected as {bot.user}")
    print(f"Guilds: {bot.guilds}") 
    
@bot.event
async def on_message_delete(message):
    if not message.guild: 
        return
    
    log_channel = bot.get_channel(log_channel_id)  
    if log_channel:
        embed = discord.Embed(title="Message supprimé", color=discord.Color.red())
        embed.add_field(name="Utilisateur", value=message.author.mention, inline=True)
        embed.add_field(name="Salon", value=message.channel.mention, inline=True)
        embed.add_field(name="Contenu", value=message.content or "Aucun contenu (peut-être une pièce jointe)", inline=False)
        embed.set_footer(text=f"ID de l'utilisateur : {message.author.id}")
        await log_channel.send(embed=embed)
    else:
        print("Salon de log introuvable. Vérifiez l'ID du salon dans la configuration.")

user_warns = {}

@bot.event
async def on_message(message):

    if isinstance(message.channel, discord.DMChannel):
        log_channel = bot.get_channel(log_channel_id)
        if log_channel:
            await log_channel.send(f"**{message.author}**: {message.content}") 
        else:
            print("Salon de log introuvable. Vérifiez l'ID du salon dans la configuration.")

    await bot.process_commands(message)

from gacha_cog import GachaSystem

async def load_cogs():
    await bot.add_cog(GachaSystem(bot))


async def main():
    await load_cogs()
    await bot.start(token)

# Supprimer la commande help par défaut
# Placez ce code dans votre fichier principal, là où votre variable 'bot' est définie.

# On retire la commande d'aide par défaut de Discord.py pour la remplacer.
# Placez ce code dans votre fichier principal, là où votre variable 'bot' est définie.

# On retire la commande d'aide par défaut de Discord.py pour la remplacer.
bot.remove_command('help')

HELP_THUMBNAIL = "https://cdn-icons-png.flaticon.com/512/7588/7588147.png"

HELP_CATEGORIES = {
    "overview": {
        "label": "Essentiels",
        "emoji": "✨",
        "description": "Les commandes indispensables pour démarrer avec Hoshii.",
        "select_description": "Roll, bonus quotidiens et mini-jeux.",
        "image": "https://i.gifer.com/4KO.gif",
        "fields": [
            (
                "🎲 Tirages rapides",
                "\n".join([
                    "**`!roll`** · Choisis une carte parmi 4 propositions.",
                    "**`!multiroll`** · Effectue 10 tirages à la suite (30 min de recharge).",
                    "**`!package`** · Ouvre un paquet garanti SR+ toutes les 24h.",
                    "**`!lootbox`** · Dépense 50 fragments pour un bonus aléatoire.",
                ]),
            ),
            (
                "🎁 Bonus & mini-jeux",
                "\n".join([
                    "**`!daily`** · Récupère tes pièces quotidiennes.",
                    "**`!scratch`** · Gratte un ticket pour des pièces ou fragments.",
                    "**`!sugoroku`** · Avance sur le plateau pour débloquer des récompenses.",
                ]),
            ),
            (
                "🌐 Hub & aventures",
                "\n".join([
                    "**`!expedition`** · Lance une mission scénarisée et récupère des récompenses à ton rythme.",
                    "**`!roadmap`** · Découvre les nouveautés et vote pour les prochaines features.",
                    "**`!portal`** · Rejoins le site web immersif pour rejouer l'expérience hors Discord.",
                ]),
            ),
        ],
        "aliases": ["general", "essentiel", "start"],
    },
    "collection": {
        "label": "Collection & Profil",
        "emoji": "🗂️",
        "description": "Tout pour gérer ton album, ton profil et tes ressources.",
        "select_description": "Collection, favoris et boutique.",
        "fields": [
            (
                "📚 Gestion des cartes",
                "\n".join([
                    "**`!collection [filtre]`** · Affiche tes cartes (filtre par série ou rareté).",
                    "**`!pv <id>`** · Inspecte une carte en grand format.",
                    "**`!setfav <id>`** · Définit ta carte favorite pour ton profil.",
                    "**`!convert <id>`** · Recycle une carte en fragments.",
                    "**`!fuse <id1> <id2> <id3>`** · Fusionne trois cartes de même rareté.",
                ]),
            ),
            (
                "💰 Économie personnelle",
                "\n".join([
                    "**`!balance`** · Consulte ton solde de pièces.",
                    "**`!sell <id>`** · Vends une carte contre des pièces.",
                    "**`!shop`** / **`!buy <id>`** · Parcours et achète des boosts ou bordures.",
                ]),
            ),
        ],
        "aliases": ["profil", "collection"],
    },
    "exchange": {
        "label": "Échanges & Marché",
        "emoji": "🤝",
        "description": "Organise des trades sécurisés ou mets tes cartes en vente.",
        "select_description": "Trades privés et marché public.",
        "fields": [
            (
                "🤝 Trades",
                "\n".join([
                    "**`!tradeoffer <ma_carte> <carte_voulue> @membre`** · Propose un échange.",
                    "**`!tradeaccept <id>`** · Accepte une offre reçue.",
                    "**`!tradecancel <id>`** · Annule ton offre en cours.",
                ]),
            ),
            (
                "🏪 Marché public",
                "\n".join([
                    "**`!market`** · Liste les annonces actives.",
                    "**`!marketsell <id> <prix>`** · Mets une carte en vente.",
                    "**`!marketbuy <id>`** · Achète une carte listée.",
                ]),
            ),
        ],
        "aliases": ["trade", "marche", "market"],
    },
    "missions": {
        "label": "Missions & Événements",
        "emoji": "🎯",
        "description": "Suis ta progression quotidienne et affronte les boss de raid.",
        "select_description": "Missions, raids et récompenses.",
        "fields": [
            (
                "📝 Missions quotidiennes",
                "\n".join([
                    "**`!missions`** · Consulte tes objectifs actifs.",
                    "**`!claim <id>`** · Récupère la récompense d'une mission terminée.",
                ]),
            ),
            (
                "🐉 Raids & événements",
                "\n".join([
                    "**`!raid`** / **`!boss`** · Vérifie l'état du boss mondial.",
                    "**`!attack <id_carte>`** · Utilise une carte pour infliger des dégâts.",
                    "**`!lootbox`** et **`!package`** · Bonus temporaires liés aux événements.",
                ]),
            ),
        ],
        "aliases": ["mission", "event", "events"],
    },
    "combat": {
        "label": "Combat & Guildes",
        "emoji": "⚔️",
        "description": "Prépare ton équipe, grimpe le classement et fais vivre ta guilde.",
        "select_description": "PvP, guildes et classements.",
        "fields": [
            (
                "⚔️ PvP",
                "\n".join([
                    "**`!team set <id1> <id2> <id3>`** · Configure ton équipe de duel.",
                    "**`!team view [@membre]`** · Affiche l'équipe de quelqu'un.",
                    "**`!duel [@membre]`** · Lance un duel amical.",
                    "**`!ranks`** · Découvre les paliers et récompenses PvP.",
                    "**`!leaderboard [balance|collection]`** · Classements principaux.",
                ]),
            ),
            (
                "🏰 Guildes",
                "\n".join([
                    "**`!guildcreate <nom>`** · Fonde une guilde.",
                    "**`!guildjoin <nom>`** · Rejoins une guilde existante.",
                    "**`!guildinfo [nom]`** · Consulte les infos d'une guilde.",
                ]),
            ),
        ],
        "aliases": ["pvp", "guilde", "guild"],
    },
    "adventures": {
        "label": "Aventures & Vision",
        "emoji": "🧭",
        "description": "Planez sur les nouvelles features et projetez vos cartes au-delà du Discord.",
        "select_description": "Expéditions, roadmap et portail web.",
        "fields": [
            (
                "🛰️ Expéditions",
                "\n".join([
                    "**`!expedition`** · Démarre ou récupère une mission (`scout`, `voyage`, `abyss`, `claim`).",
                    "Les succès consécutifs augmentent vos chances de réussite jusqu'à +20%.",
                ]),
            ),
            (
                "🌟 Vision communautaire",
                "\n".join([
                    "**`!roadmap`** · Récapitulatif des chantiers en cours et idées proposées.",
                    "Réagissez au message pour prioriser ce qui vous inspire le plus !",
                ]),
            ),
            (
                "🕸️ Portail web",
                "\n".join([
                    "**`!portal`** · Reçois le lien du site vitrine jouable.",
                    "Le site propose des rolls animés, un suivi d'expédition et une ambiance néon.",
                ]),
            ),
        ],
        "aliases": ["expedition", "roadmap", "vision", "web"],
    },
    "admin": {
        "label": "Administration",
        "emoji": "🛠️",
        "description": "Outils réservés au staff pour animer l'expérience.",
        "select_description": "Drops spéciaux et gestion des raids.",
        "fields": [
            (
                "🔑 Commandes staff",
                "\n".join([
                    "**`!devdrop [1-5]`** · Fait apparaître un drop interactif.",
                    "**`!forceroll @membre <rareté>`** · Force la prochaine rareté d'un joueur.",
                    "**`!spawnboss <id> <heures>`** · Lance un nouveau boss de raid.",
                ]),
            ),
            (
                "ℹ️ Astuce",
                "Ces commandes nécessitent les permissions d'administration ou le statut propriétaire du bot.",
            ),
        ],
        "aliases": ["admin", "staff"],
    },
}


@bot.command(name="portal")
async def share_portal(ctx):
    """Envoie le lien et les instructions pour accéder au portail web Hoshii."""

    portal_url = "http://localhost:5500"
    embed = discord.Embed(
        title="🌌 Portail Hoshii",
        description=(
            "Découvrez l'expérience Peace-Bot dans un univers néon responsive : rolls animés, progression d'expédition, et vitrine de collection."
        ),
        color=0x7D3C98,
        url=portal_url,
    )
    embed.set_thumbnail(url="https://images.unsplash.com/photo-1511512578047-dfb367046420?auto=format&fit=crop&w=160&q=80")
    embed.add_field(
        name="🚀 Démarrer en local",
        value=(
            "```bash\n"
            "python -m http.server 5500 --directory web\n"
            "```\n"
            f"Puis ouvrez **{portal_url}** dans votre navigateur préféré."
        ),
        inline=False,
    )
    embed.add_field(
        name="🎯 Ce que vous y trouverez",
        value=(
            "• Simulation de roll inspirée du bot\n"
            "• Dashboard d'expédition avec temps réel et storytelling\n"
            "• Hub d'actualités et intégration des futures fonctionnalités"
        ),
        inline=False,
    )
    embed.add_field(
        name="📝 Astuce",
        value="Déployez-le sur GitHub Pages ou Netlify pour partager l'expérience avec toute votre communauté !",
        inline=False,
    )
    embed.set_footer(text="Besoin d'aide ? Utilisez !help adventures pour en savoir plus.")
    await ctx.send(embed=embed)


class HelpView(discord.ui.View):
    def __init__(self, author: discord.abc.User, initial_key: str = "overview"):
        super().__init__(timeout=180)
        self.author_id = author.id
        self.current_key = initial_key if initial_key in HELP_CATEGORIES else "overview"
        options = []
        for key, data in HELP_CATEGORIES.items():
            options.append(
                discord.SelectOption(
                    label=data["label"],
                    value=key,
                    emoji=data.get("emoji"),
                    description=data.get("select_description"),
                    default=(key == self.current_key),
                )
            )
        self.select = discord.ui.Select(placeholder="Choisis une catégorie", options=options)
        self.select.callback = self._handle_select
        self.add_item(self.select)
        self.message = None

    def build_embed(self, key: str) -> discord.Embed:
        data = HELP_CATEGORIES.get(key, HELP_CATEGORIES["overview"])
        embed = discord.Embed(
            title=f"🌟 Aide Hoshii · {data['label']} 🌟",
            description=data["description"],
            color=discord.Color.magenta(),
        )
        embed.set_thumbnail(url=HELP_THUMBNAIL)
        for name, value in data["fields"]:
            embed.add_field(name=name, value=value, inline=False)
        image_url = data.get("image")
        if image_url:
            embed.set_image(url=image_url)
        embed.set_footer(text="Hoshii Bot • Utilise !help <catégorie> pour accéder directement à une section.")
        return embed

    async def _handle_select(self, interaction: discord.Interaction):
        if interaction.user.id != self.author_id:
            await interaction.response.send_message("Seul l'auteur de la commande peut naviguer dans cette aide.", ephemeral=True)
            return
        self.current_key = self.select.values[0]
        for option in self.select.options:
            option.default = option.value == self.current_key
        embed = self.build_embed(self.current_key)
        await interaction.response.edit_message(embed=embed, view=self)

    async def on_timeout(self):
        for child in self.children:
            if isinstance(child, discord.ui.Select):
                child.disabled = True
        if self.message:
            await self.message.edit(view=self)


@bot.command(name="help", aliases=['aide', 'commandes'])
async def gacha_help(ctx, *, category: str = None):
    """Affiche un panneau d'aide interactif et structuré."""

    selected_key = "overview"
    unknown_request = False
    if category:
        normalized = category.strip().lower()
        for key, data in HELP_CATEGORIES.items():
            candidates = [key] + data.get("aliases", [])
            if normalized in candidates:
                selected_key = key
                break
        else:
            unknown_request = True

    view = HelpView(ctx.author, initial_key=selected_key)
    embed = view.build_embed(selected_key)
    if unknown_request:
        await ctx.send("❓ Catégorie inconnue, affichage des commandes essentielles.", delete_after=8)
    message = await ctx.send(embed=embed, view=view)
    view.message = message

if __name__ == '__main__':
    asyncio.run(main())