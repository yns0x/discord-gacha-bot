import discord
from discord.ext import commands
import sqlite3
import random
import asyncio
import string
from datetime import datetime, timedelta, timezone, date
import requests
from io import BytesIO
from PIL import Image, ImageDraw, ImageFont, ImageOps

try:
    import aiohttp
except ImportError:  # pragma: no cover - aiohttp est optionnel
    aiohttp = None

try:
    RESAMPLE_LANCZOS = Image.Resampling.LANCZOS
except AttributeError:
    RESAMPLE_LANCZOS = Image.LANCZOS


async def run_blocking(func, *args, **kwargs):
    """Execute *func* in a thread, compatible avec Python < 3.9."""

    try:
        to_thread = asyncio.to_thread
    except AttributeError:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, lambda: func(*args, **kwargs))

    return await to_thread(func, *args, **kwargs)

# Ajout d'une nouvelle rareté 'MYTHIC' avec une puissance très élevée
RARITY_POWER_MAP = {
    'N': 100,
    'R': 150,
    'SR': 250,
    'SSR': 400,
    'UR': 700,
    'LR': 1200,
    'SCR': 2000,
    'POSTER': 2500,
    'DIVINE': 5000,
    'MYTHIC': 8000
}
PVP_RANKS = [
    (1, "Bronze", 0, "https://i.imgur.com/BAnW5y1.png"), (2, "Argent", 1200, "https://i.imgur.com/m4x1S94.png"),
    (3, "Or", 1400, "https://i.imgur.com/TMRm9aJ.png"), (4, "Platine", 1600, "https://i.imgur.com/vHZdU9z.png"),
    (5, "Diamant", 1800, "https://i.imgur.com/B43f82E.png"), (6, "Maître", 2000, "https://i.imgur.com/VZuGmsF.png")
]

RAID_BOSSES = {
    1: ("Akaza, Upper Moon 3", "https://c.tenor.com/VsbgTQvtLRAAAAAC/tenor.gif", 50000, "Un démon puissant qui méprise les faibles."),
    2: ("King Of Curses, Sukuna", "https://i.pinimg.com/736x/04/02/e0/0402e017526a5232ca7f723dbf18a956.jpg", 250000, "Une calamité antique incarnée dans un corps humain."),
    3: ("Conquest, The Viltrumite", "https://i.pinimg.com/736x/ad/46/b8/ad46b82b353b47fb681d2d1f7b006d00.jpg", 1000000, "Un conquérant impitoyable qui n'a jamais connu la défaite.")
}

# NOUVEAU : Définition de la boutique
SHOP_ITEMS = {
    "1": {"name": "Boost de Chance Mineur", "price": 300, "description": "Augmente la chance d'obtenir des cartes rares de 5% pendant 24h.", "type": "LUCK_BOOST", "value": 5},
    "2": {"name": "Boost de Chance Majeur", "price": 750, "description": "Augmente la chance d'obtenir des cartes rares de 15% pendant 24h.", "type": "LUCK_BOOST", "value": 15},
    "3": {"name": "Ticket Double Roll", "price": 250, "description": "Votre prochain !roll vous donnera deux cartes au lieu d'une. (Consommable)", "type": "DOUBLE_ROLL", "value": 1}
    ,
    # NOUVEAUX ARTICLES : Bordures spéciales. Ces articles permettent d'acheter une bordure
    # pour agrémenter vos cartes. La valeur correspond à l'identifiant de la bordure (nom du fichier sans extension)
    "4": {"name": "Cadre Sakura", "price": 1000, "description": "Un cadre rose avec des cœurs pour vos cartes.", "type": "BORDER", "value": "sakura"},
    "5": {"name": "Cadre Noir & Blanc", "price": 1200, "description": "Un cadre monochrome inspiré des mangas.", "type": "BORDER", "value": "noirblanc"}
}

POSSIBLE_MISSIONS = [
    (1, 'ROLL', '10', 75, "Faire 10 rolls"),
    (2, 'ROLL', '25', 200, "Faire 25 rolls"),
    (3, 'OBTAIN_RARITY', 'SR', 100, "Obtenir une carte de rareté SR ou mieux"),
    (4, 'OBTAIN_RARITY', 'SSR', 250, "Obtenir une carte de rareté SSR ou mieux"),
    (5, 'DAILY', '1', 50, "Récupérer sa récompense quotidienne"),
    (6, 'SELL', '1', 50, "Vendre une carte")
    ,
]

EXPEDITION_CONFIG = {
    "scout": {
        "label": "Reconnaissance Stellaire",
        "description": "Envoyez vos héros cartographier une ruine céleste et récoltez des fragments cachés.",
        "duration": timedelta(minutes=20),
        "coins": (140, 260),
        "fragments": (2, 4),
        "success": 0.9,
        "color": 0x5DADE2,
        "icon": "🌠",
        "story": "Vos éclaireurs découvrent des autels lumineux. Chaque marque runique amplifie votre collection."
    },
    "voyage": {
        "label": "Voyage des Mirages",
        "description": "Une expédition équilibrée où vos cartes affrontent des anomalies instables pour des récompenses rares.",
        "duration": timedelta(hours=1),
        "coins": (320, 520),
        "fragments": (4, 7),
        "success": 0.78,
        "color": 0xAF7AC5,
        "icon": "🚀",
        "story": "Le convoi traverse une mer d'étoiles gelées. Les gardiens illusoires cèdent devant votre équipe triée sur le volet."
    },
    "abyss": {
        "label": "Fracture de l'Abysse",
        "description": "Un raid risqué contre un titan oublié. Les chances sont plus faibles mais les gains explosifs.",
        "duration": timedelta(hours=3),
        "coins": (650, 1100),
        "fragments": (8, 14),
        "success": 0.62,
        "color": 0xE74C3C,
        "icon": "💎",
        "story": "Vos champions affrontent un colosse de cristal. Chaque fissure libère une pluie de noyaux énergétiques."
    },
}

def gacha_admin_only():
    """Return a command check ensuring the invoker can manage gacha administration."""

    async def predicate(ctx):
        try:
            if await ctx.bot.is_owner(ctx.author):
                return True
        except Exception:
            pass

        if ctx.guild:
            perms = ctx.author.guild_permissions
            if perms.administrator or perms.manage_guild or perms.manage_messages:
                return True

        raise commands.CheckFailure("Vous n'avez pas la permission d'utiliser cette commande.")

    return commands.check(predicate)


class TradeSession:
    def __init__(self, initiator, target):
        self.initiator = initiator
        self.target = target
        self.initiator_cards = []
        self.target_cards = []
        self.initiator_ready = False
        self.target_ready = False
        self.initiator_locked = False
        self.target_locked = False
        self.status = "pending"
        self.created_at = datetime.now()

    def is_expired(self):
        return datetime.now() - self.created_at > timedelta(minutes=10)

class DuelView(discord.ui.View):
    def __init__(self, duel_logic, challenger, target, challenger_team, target_team, challenger_hp, target_hp):
        super().__init__(timeout=300)  # 5 minutes de timeout pour le tour
        self.duel_logic = duel_logic
        self.challenger = challenger
        self.target = target
        self.teams = {challenger.id: challenger_team, target.id: target_team}
        self.hp = {challenger.id: challenger_hp, target.id: target_hp}
        self.max_hp = {challenger.id: challenger_hp, target.id: target_hp}
        self.turn = challenger.id  # Le challenger commence
        self.round = 1
        self.log = ["Le duel commence !"]
        self.message = None

    async def update_embed(self, interaction: discord.Interaction = None):
        """Met à jour l'embed du duel."""
        embed = self.duel_logic.create_duel_embed(self)
        if interaction:
            await interaction.response.edit_message(embed=embed, view=self)
        elif self.message:
            await self.message.edit(embed=embed, view=self)

    async def on_timeout(self):
        """Gère la fin du duel si un joueur est AFK."""
        winner = self.challenger if self.turn == self.target.id else self.target
        loser = self.target if self.turn == self.target.id else self.challenger
        self.log.append(f"⏰ {loser.display_name} n'a pas joué à temps ! {winner.display_name} gagne par forfait.")
        await self.duel_logic._end_duel(winner, loser, self)
    
    @discord.ui.button(label="Attaquer ⚔️", style=discord.ButtonStyle.primary)
    async def attack_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.turn:
            return await interaction.response.send_message("Ce n'est pas votre tour !", ephemeral=True)

        attacker = self.challenger if self.turn == self.challenger.id else self.target
        defender = self.target if self.turn == self.challenger.id else self.challenger

        # Logique d'attaque
        attacking_card_data = self.teams[attacker.id][(self.round - 1) % 3] # Cycle à travers les 3 cartes
        attacking_card_rarity = attacking_card_data[3]
        base_power = RARITY_POWER_MAP.get(attacking_card_rarity, 50)
        damage = random.randint(int(base_power * 0.8), int(base_power * 1.2))

        self.hp[defender.id] -= damage
        self.log.append(f"**Tour {self.round}**: {attacker.display_name} attaque avec **{attacking_card_data[2]}** ({attacking_card_rarity}) et inflige **{damage}** dégâts !")

        if self.hp[defender.id] <= 0:
            self.hp[defender.id] = 0
            self.log.append(f"KO ! {attacker.display_name} a vaincu {defender.display_name} !")
            await self.update_embed(interaction)
            await self.duel_logic._end_duel(attacker, defender, self)
            return

        # Changement de tour
        self.turn = defender.id
        self.round += 1
        await self.update_embed(interaction)

    @discord.ui.button(label="Abandonner 🏳️", style=discord.ButtonStyle.danger)
    async def forfeit_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        winner = self.challenger if interaction.user.id == self.target.id else self.target
        loser = self.target if interaction.user.id == self.target.id else self.challenger
        self.log.append(f"{loser.display_name} a abandonné le duel.")
        await self.update_embed(interaction)
        await self.duel_logic._end_duel(winner, loser, self)

class GachaSystem(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.gachaeco_db = sqlite3.connect('gachaV0.1.db')
        self.gacha_cur = self.gachaeco_db.cursor()
        self.setup_db()
        self.active_trades = {}
        # Ajout de la rareté 'MYTHIC' avec une probabilité extrêmement faible
        self.base_rates = {
            'N': 35,
            'R': 20,
            'SR': 10,
            'SSR': 7,
            'UR': 3,
            'LR': 1,
            'SCR': 0.5,
            'POSTER': 0.1,
            'DIVINE': 0.001,
            'MYTHIC': 0.0005
        }
        # Couleurs associées aux raretés, ajout de la couleur pour 'MYTHIC'
        self.rarity_colors = {
            'N': 0xA9A9A9,
            'R': 0x1E90FF,
            'SR': 0x9370DB,
            'SSR': 0xFF8C00,
            'UR': 0xFFD700,
            'LR': 0x00FFFF,
            'SCR': 0xFF1493,
            'POSTER': 0xFF00FF,
            'DIVINE': 0x480ecd,
            'MYTHIC': 0x8E44AD
        }
        # Charger les bordures personnalisées depuis le dossier 'frames'.
        # Chaque fichier PNG/JPG dans ce dossier est converti en image RGBA et stocké
        # dans le dictionnaire self.frames. La clé est le nom du fichier sans extension.
        self.frames = {}
        try:
            import os
            frames_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'frames')
            if os.path.isdir(frames_dir):
                for fname in os.listdir(frames_dir):
                    if fname.lower().endswith(('.png', '.jpg', '.jpeg', '.webp')):
                        try:
                            frame_img = Image.open(os.path.join(frames_dir, fname)).convert('RGBA')
                            key = os.path.splitext(fname)[0]
                            self.frames[key] = frame_img
                        except Exception:
                            # Ignorer les fichiers illisibles
                            pass
        except Exception:
            # Aucun dossier frames ou erreur d'importation ; les bordures spéciales seront ignorées
            self.frames = {}
        # Paliers de Pity améliorés
        # Paliers de Pity améliorés
        self.pity_milestones = {
            10: {'SSR': +15},
            20: {'UR': +10},
            30: {'SSR': +10, 'UR': +5},
            50: {'LR': +5},
            75: {'SCR': +2},
            100: {'DIVINE': +0.1},
            150: {'UR': +30, 'LR': +5},
            200: {'SCR': +5},
            300: {'DIVINE': +0.5},
            500: {'MYTHIC': +0.05},
            1000: {'DIVINE': +5, 'MYTHIC': +0.1},
            2000: {'MYTHIC': +0.5},
            7777: {'DIVINE': +25, 'MYTHIC': +2}
        }

    async def cog_command_error(self, ctx, error):
        if isinstance(error, commands.CheckFailure):
            await ctx.send(str(error))
        elif isinstance(error, commands.NoPrivateMessage):
            await ctx.send("Cette commande doit être utilisée dans un serveur.")

    def build_card_payload(self, character_row, *, print_number=None, border_id=None, include_preview=False):
        """Normalize a character row into a payload usable for embeds and renders."""

        payload = {
            "character_id": character_row[0],
            "name": character_row[1],
            "rarity": character_row[2],
            "series": character_row[3],
            "image_url": character_row[4],
        }

        if print_number is None and len(character_row) >= 6:
            print_number = character_row[5]
        if border_id is None and len(character_row) >= 7:
            border_id = character_row[6]

        if print_number is not None:
            payload["print_number"] = print_number
        if border_id is not None:
            payload["border_id"] = border_id

        if include_preview and "print_number" not in payload:
            preview = self.peek_print_number(payload["character_id"])
            if preview:
                payload["print_preview"] = preview

        return payload

    def maybe_assign_border(self, user_id):
        """Return a border identifier the user owns if a random roll selects one."""

        if not getattr(self, "frames", None):
            return None

        try:
            if random.random() < 0.05:
                candidate = random.choice(list(self.frames.keys()))
                self.gacha_cur.execute(
                    "SELECT 1 FROM user_borders WHERE user_id = ? AND border_id = ?",
                    (user_id, candidate),
                )
                if self.gacha_cur.fetchone():
                    return candidate
        except Exception:
            return None

        return None

    async def fetch_image_bytes(self, url):
        """Download image bytes off the main event loop."""

        headers = {
            "User-Agent": "PeaceBot/1.0 (+https://discord.gg/)",
        }

        if aiohttp is not None:
            try:
                timeout = aiohttp.ClientTimeout(total=15)
                async with aiohttp.ClientSession(headers=headers, timeout=timeout) as session:
                    async with session.get(url) as response:
                        response.raise_for_status()
                        return await response.read()
            except Exception:
                pass

        def _download():
            response = requests.get(url, headers=headers, timeout=15)
            response.raise_for_status()
            return response.content

        return await run_blocking(_download)

    def peek_print_number(self, character_id):
        """Return the next print label without consuming it."""

        try:
            self.gacha_cur.execute(
                "INSERT OR IGNORE INTO print_counters (character_id) VALUES (?)",
                (character_id,),
            )
            self.gacha_cur.execute(
                "SELECT next_print FROM print_counters WHERE character_id = ?",
                (character_id,),
            )
            row = self.gacha_cur.fetchone()
        except Exception:
            return None

        next_print = row[0] if row else 1
        if next_print > 1000:
            return "X"
        return str(next_print)

    async def generate_drop_image(self, cards):
        """
        Génère une image composite pour un drop de cartes. Chaque carte est dessinée
        avec un cadre coloré correspondant à sa rareté, un bandeau en bas avec le nom
        et la série, et une étiquette de rareté. Retourne le chemin de l'image sauvegardée.
        """
        # Dimensions de chaque carte
        card_width = 360
        card_height = 560
        border_thickness = 10
        text_height = 110
        margin = 28
        inner_width = card_width - border_thickness * 2
        inner_height = card_height - text_height - border_thickness * 2
        total_width = card_width * len(cards) + margin * (len(cards) + 1)
        total_height = card_height + margin * 2
        # Créer une image de fond
        canvas = Image.new("RGB", (total_width, total_height), (24, 24, 32))
        for idx, card in enumerate(cards):
            if isinstance(card, dict):
                card_data = card
            else:
                card_data = self.build_card_payload(card, include_preview=True)

            name = card_data["name"]
            rarity = card_data["rarity"]
            series = card_data["series"]
            image_url = card_data["image_url"]
            print_number = card_data.get("print_number") or card_data.get("print_preview")
            border_id = card_data.get("border_id")
                # Télécharger l'image du personnage
            try:
                content = await self.fetch_image_bytes(image_url)
                img = Image.open(BytesIO(content)).convert("RGB")
            except Exception:
                # Image de secours en cas d'échec
                img = Image.new("RGB", (inner_width, inner_height), (80, 80, 80))

                # Rogner proportionnellement pour remplir le cadre interne sans déborder
            try:
                resized = ImageOps.fit(
                    img,
                    (inner_width, inner_height),
                    method=RESAMPLE_LANCZOS,
                    centering=(0.5, 0.5),
                )
            except Exception:
                resized = img.resize((inner_width, inner_height))

                # Déterminer la couleur de bordure
            hex_color = self.rarity_colors.get(rarity, 0x3498DB)
            border_color = ((hex_color >> 16) & 0xFF, (hex_color >> 8) & 0xFF, hex_color & 0xFF)
                # Position X de la carte
            x = margin + idx * (card_width + margin)
            y = margin
                # Dessiner la bordure
            draw = ImageDraw.Draw(canvas)
                # Zone de dessin pour l'image de la carte
            canvas.paste(resized, (x + border_thickness, y + border_thickness))
                # Si une bordure spéciale est définie pour cette carte, la coller au-dessus de l'image recadrée.
                # Les images de bordure sont attendues dans le dictionnaire self.frames, avec transparence.
            if border_id and hasattr(self, 'frames') and border_id in self.frames:
                frame_img = self.frames[border_id]
                # Redimensionner la bordure aux dimensions de la carte (hors bandeau texte)
                try:
                    frame_resized = frame_img.resize((card_width, card_height - text_height), resample=RESAMPLE_LANCZOS)
                    canvas.paste(frame_resized, (x, y), frame_resized)
                except Exception:
                    # En cas d'erreur, on ignore la bordure et on continue
                    pass
                # Bordure extérieure
            draw.rectangle(
                [x, y, x + card_width, y + card_height - text_height],
                outline=border_color,
                width=border_thickness,
            )
                # Bandeau inférieur
            banner_y = y + card_height - text_height
            draw.rectangle([x, banner_y, x + card_width, banner_y + text_height], fill=(18, 18, 24))
                # Polices
                # Tenter de charger les polices DejaVu ; en cas d'échec, utiliser la police par défaut fournie par Pillow.
            try:
                font_large = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 26)
            except Exception:
                font_large = ImageFont.load_default()
            try:
                font_small = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 16)
            except Exception:
                font_small = ImageFont.load_default()
            text_color = (255, 255, 255)
            # Nom au centre
            text = name
            # Utiliser getbbox pour calculer la taille du texte et centrer le nom
            bbox = font_large.getbbox(text)
            w = bbox[2] - bbox[0]
            h = bbox[3] - bbox[1]
            text_x = x + (card_width - w) // 2
            text_y = banner_y + 8
            draw.text((text_x, text_y), text, font=font_large, fill=text_color)
            # Série en plus petit
            series_text = series
            bbox2 = font_small.getbbox(series_text)
            w2 = bbox2[2] - bbox2[0]
            h2 = bbox2[3] - bbox2[1]
            text_x2 = x + (card_width - w2) // 2
            text_y2 = banner_y + 42
            draw.text((text_x2, text_y2), series_text, font=font_small, fill=(200, 200, 200))
            # Étiquette de rareté
            rarity_label = rarity
            bbox_label = font_small.getbbox(rarity_label)
            label_w = bbox_label[2] - bbox_label[0]
            label_h = bbox_label[3] - bbox_label[1]
            label_pad_x = 6
            label_pad_y = 4
            label_width = label_w + label_pad_x * 2
            label_height = label_h + label_pad_y * 2
            label_x = x + 6
            label_y = y + 6
            draw.rectangle([label_x, label_y, label_x + label_width, label_y + label_height], fill=(0, 0, 0, 180))
            draw.text((label_x + label_pad_x, label_y + label_pad_y), rarity_label, font=font_small, fill=border_color)

            # Dessiner le numéro de print en haut à droite si disponible
            if print_number:
                pn_text = str(print_number)
                # Calculer la taille du numéro
                pn_bbox = font_small.getbbox(pn_text)
                pn_w = pn_bbox[2] - pn_bbox[0]
                pn_h = pn_bbox[3] - pn_bbox[1]
                pn_pad_x = 4
                pn_pad_y = 2
                pn_width = pn_w + pn_pad_x * 2
                pn_height = pn_h + pn_pad_y * 2
                # Position en haut à droite de la carte (à l'intérieur de la bordure)
                pn_x = x + card_width - border_thickness - pn_width - 6
                pn_y = y + border_thickness + 6
                # Dessiner le fond et le texte du numéro
                draw.rectangle([pn_x, pn_y, pn_x + pn_width, pn_y + pn_height], fill=(0, 0, 0, 200))
                draw.text((pn_x + pn_pad_x, pn_y + pn_pad_y), pn_text, font=font_small, fill=(255, 255, 255))
        # Sauvegarder l'image
        timestamp = int(datetime.now().timestamp() * 1000)
        # Déterminer le dossier "drops" à la racine du script. Crée le dossier s'il n'existe pas.
        import os
        base_dir = os.path.dirname(os.path.abspath(__file__))
        drops_dir = os.path.join(base_dir, "drops")
        os.makedirs(drops_dir, exist_ok=True)
        output_path = os.path.join(drops_dir, f"drop_{timestamp}.png")
        canvas.save(output_path)
        return output_path

    class DropCardView(discord.ui.View):
        """
        Vue interactive permettant aux utilisateurs de réclamer des cartes lors d'un drop.
        Chaque bouton correspond à une carte. Lorsque celle-ci est reclammée, elle est
        ajoutée à l'inventaire du joueur et le bouton est désactivé. Après expiration,
        tous les boutons sont désactivés.
        """
        def __init__(self, cog, ctx, drop_cards):
            super().__init__(timeout=120)
            self.cog = cog
            self.ctx = ctx
            self.drop_cards = drop_cards
            self.claimed = [False] * len(drop_cards)
            for idx, card in enumerate(drop_cards):
                button = discord.ui.Button(label=str(idx + 1), style=discord.ButtonStyle.primary)
                button.callback = self.make_callback(idx, button)
                self.add_item(button)
            self.message = None

        def make_callback(self, index, button):
            async def callback(interaction: discord.Interaction):
                # Empêche les doubles claims
                if self.claimed[index]:
                    await interaction.response.send_message("Cette carte a déjà été réclamée !", ephemeral=True)
                    return
                user_id = interaction.user.id
                card_payload = self.drop_cards[index]
                char_id = card_payload["character_id"]
                name = card_payload["name"]
                rarity = card_payload["rarity"]
                # Créer un nouvel ID unique
                card_id = self.cog.generate_unique_id()
                # Ajouter à l'inventaire
                assigned_print = self.cog.add_to_inventory(user_id, char_id, card_id, card_payload.get("print_number"), card_payload.get("border_id"))
                # Mettre à jour la pity
                self.cog.update_pity(user_id, rarity)
                # Attribuer les pièces
                coins = 0
                if rarity == 'MYTHIC':
                    coins = 8000
                elif rarity == 'DIVINE':
                    coins = 3000
                elif rarity in ['SCR', 'POSTER']:
                    coins = random.randint(30, 70)
                elif rarity in ['UR', 'LR']:
                    coins = random.randint(15, 30)
                elif rarity in ['SR', 'SSR']:
                    coins = random.randint(5, 20)
                else:
                    coins = random.randint(1, 5)
                self.cog.update_balance(user_id, coins)
                # Mise à jour des missions
                await self.cog._update_mission_progress(user_id, 'ROLL', 1)
                await self.cog._update_mission_progress(user_id, 'OBTAIN_RARITY', rarity)
                # Marquer comme réclamée et désactiver
                self.claimed[index] = True
                button.disabled = True
                # Message de confirmation
                if assigned_print == "X":
                    print_label = " · Impression finale"
                elif assigned_print:
                    print_label = f" · Impression n°{assigned_print}"
                else:
                    print_label = ""
                await interaction.response.edit_message(
                    content=(
                        f"🎉 {interaction.user.display_name} a réclamé **{name}** ({rarity})"
                        f"{print_label} et gagne {coins} pièces !"
                    ),
                    view=self,
                )
            return callback

        async def on_timeout(self):
            # Désactiver tous les boutons
            for child in self.children:
                if isinstance(child, discord.ui.Button):
                    child.disabled = True
            if self.message:
                await self.message.edit(view=self)

    class RollChoiceView(discord.ui.View):
        """
        Vue interactive pour la commande !roll. Affiche plusieurs cartes et permet au
        joueur de choisir celle qu'il souhaite. Seul l'utilisateur à l'origine du
        roll peut sélectionner une carte. Après sélection, les autres cartes
        disparaissent et la vue est désactivée.
        """
        def __init__(self, cog, ctx, choice_cards):
            # Timeout d'une minute pour faire un choix
            super().__init__(timeout=60)
            self.cog = cog
            self.ctx = ctx
            self.choice_cards = choice_cards  # liste de dictionnaires normalisés
            self.has_chosen = False
            self.message = None
            # Créer un bouton pour chaque option
            for idx, _ in enumerate(choice_cards):
                button = discord.ui.Button(label=str(idx + 1), style=discord.ButtonStyle.primary)
                button.callback = self.make_callback(idx, button)
                self.add_item(button)

        def make_callback(self, index, button):
            async def callback(interaction: discord.Interaction):
                # Seul l'auteur du roll peut cliquer
                if interaction.user.id != self.ctx.author.id:
                    await interaction.response.send_message("Ce choix n'est pas pour vous !", ephemeral=True)
                    return
                if self.has_chosen:
                    await interaction.response.send_message("Vous avez déjà choisi une carte.", ephemeral=True)
                    return
                self.has_chosen = True
                # Récupérer les infos de la carte choisie
                card_payload = self.choice_cards[index]
                char_id = card_payload["character_id"]
                name = card_payload["name"]
                rarity = card_payload["rarity"]
                series = card_payload["series"]
                image_url = card_payload["image_url"]
                print_number = card_payload.get("print_number")
                border_id = card_payload.get("border_id")
                user_id = self.ctx.author.id
                # Générer un identifiant unique et ajouter à l'inventaire
                card_id = self.cog.generate_unique_id()
                # Ajouter la carte à l'inventaire en conservant le numéro de print et la bordure
                assigned_print = self.cog.add_to_inventory(user_id, char_id, card_id, print_number, border_id)
                # Mettre à jour la pity et les missions
                self.cog.update_pity(user_id, rarity)
                # Calcul des pièces
                # Calcul des pièces
                coins = 0
                if rarity == 'MYTHIC':
                    coins = 10000
                elif rarity == 'DIVINE':
                    coins = 5000
                elif rarity in ['SCR', 'POSTER']:
                    coins = random.randint(50, 100)
                elif rarity in ['UR', 'LR']:
                    coins = random.randint(25, 50)
                elif rarity in ['SR', 'SSR']:
                    coins = random.randint(10, 25)
                else:
                    coins = random.randint(1, 5)
                self.cog.update_balance(user_id, coins)
                await self.cog._update_mission_progress(user_id, 'OBTAIN_RARITY', rarity)
                # Désactiver tous les boutons
                for child in self.children:
                    if isinstance(child, discord.ui.Button):
                        child.disabled = True
                # Construire les lignes de description pour l'embed de résultat
                title_text = f"🎉 Carte choisie : {name} ({rarity})"
                desc_lines = [f"Série : {series}", f"ID Carte : `{card_id}`", f"Pièces gagnées : {coins} 🪙"]
                # Insérer le numéro d'impression en premier si présent
                final_print = assigned_print or print_number
                if final_print:
                    desc_lines.insert(0, f"Numéro d'impression : {str(final_print)}")
                # Insérer la bordure en tout premier si présente
                if border_id:
                    desc_lines.insert(0, f"Bordure : {border_id}")
                # Créer l'embed final
                result_embed = discord.Embed(
                    title=title_text,
                    description="\n".join(desc_lines),
                    color=self.cog.rarity_colors.get(rarity, 0xFFFFFF)
                )
                result_embed.set_image(url=image_url)
                # Modifier le message
                await interaction.response.edit_message(embed=result_embed, view=self)
            return callback

        async def on_timeout(self):
            # Si aucun choix n'est fait, désactiver les boutons
            for child in self.children:
                if isinstance(child, discord.ui.Button):
                    child.disabled = True
            # Informer l'utilisateur que le temps est écoulé
            if self.message:
                timeout_embed = discord.Embed(
                    title="⏰ Temps écoulé",
                    description="Vous n'avez pas choisi de carte à temps. Le roll est annulé.",
                    color=0x95A5A6
                )
                await self.message.edit(embed=timeout_embed, view=self)

    def setup_db(self):
        """Initialise ou met à jour la structure de la base de données."""
        # Tables existantes
        self.gacha_cur.execute('''CREATE TABLE IF NOT EXISTS characters (id INTEGER PRIMARY KEY, name TEXT, rarity TEXT, series TEXT, image_url TEXT, UNIQUE(name, rarity, series, image_url))''')
        self.gacha_cur.execute('''CREATE TABLE IF NOT EXISTS user_inventory (card_id TEXT PRIMARY KEY, user_id INTEGER, character_id INTEGER, obtained_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, is_favorite BOOLEAN DEFAULT 0, FOREIGN KEY (character_id) REFERENCES characters(id))''')
        self.gacha_cur.execute('''CREATE TABLE IF NOT EXISTS pity (user_id INTEGER PRIMARY KEY, rolls_since_ssr INTEGER DEFAULT 0, boost_points INTEGER DEFAULT 0)''')
        self.gacha_cur.execute('''CREATE TABLE IF NOT EXISTS cooldowns (user_id INTEGER PRIMARY KEY, last_roll TIMESTAMP, last_daily TIMESTAMP, last_multiroll TIMESTAMP, last_boost TIMESTAMP)''')
        self.gacha_cur.execute('''CREATE TABLE IF NOT EXISTS gachaeco (user_id INTEGER PRIMARY KEY, balance INTEGER DEFAULT 100)''')
        self.gacha_cur.execute('''CREATE TABLE IF NOT EXISTS active_buffs (buff_id INTEGER PRIMARY KEY, user_id INTEGER, buff_type TEXT, value REAL, expires_at TIMESTAMP)''')
        self.gacha_cur.execute('''CREATE TABLE IF NOT EXISTS user_profiles (user_id INTEGER PRIMARY KEY, favorite_card_id TEXT, title TEXT)''')
        self.gacha_cur.execute('''CREATE TABLE IF NOT EXISTS missions (id INTEGER PRIMARY KEY, type TEXT, goal TEXT, reward INTEGER, description TEXT)''')
        self.gacha_cur.execute('''CREATE TABLE IF NOT EXISTS user_missions (id INTEGER PRIMARY KEY, user_id INTEGER, mission_id INTEGER, progress INTEGER DEFAULT 0, is_completed BOOLEAN DEFAULT 0, is_claimed BOOLEAN DEFAULT 0, assigned_date DATE)''')
        self.gacha_cur.execute('''CREATE TABLE IF NOT EXISTS forced_rolls (user_id INTEGER PRIMARY KEY,rarity TEXT NOT NULL)''')
        self.gacha_cur.execute('''CREATE TABLE IF NOT EXISTS active_raids ( raid_id INTEGER PRIMARY KEY, boss_id INTEGER NOT NULL,current_hp INTEGER NOT NULL,spawned_at TIMESTAMP NOT NULL,time_limit_hours INTEGER NOT NULL)''')
        self.gacha_cur.execute('''CREATE TABLE IF NOT EXISTS raid_participants (participant_id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER NOT NULL,total_damage_dealt INTEGER NOT NULL,UNIQUE(user_id))''')
        self.gacha_cur.execute('''CREATE TABLE IF NOT EXISTS pvp_teams (user_id INTEGER PRIMARY KEY,card_id_1 TEXT, card_id_2 TEXT, card_id_3 TEXT)''')
        self.gacha_cur.execute('''CREATE TABLE IF NOT EXISTS pvp_ranks (rank_id INTEGER PRIMARY KEY, name TEXT, min_points INTEGER, icon_url TEXT)''')

        # Tables supplémentaires pour les nouvelles fonctionnalités
        # Fragments accumulés lors de la conversion de doublons ou via des mini-jeux
        self.gacha_cur.execute('''CREATE TABLE IF NOT EXISTS user_fragments (
            user_id INTEGER PRIMARY KEY,
            fragments INTEGER DEFAULT 0
        )''')
        # Gacha package : stocke le pool de cartes restant pour chaque utilisateur
        self.gacha_cur.execute('''CREATE TABLE IF NOT EXISTS package_pools (
            user_id INTEGER PRIMARY KEY,
            pool_ids TEXT
        )''')
        # Mode Sugoroku : position de l'utilisateur sur un plateau (0-9)
        self.gacha_cur.execute('''CREATE TABLE IF NOT EXISTS sugoroku_progress (
            user_id INTEGER PRIMARY KEY,
            position INTEGER DEFAULT 0
        )''')
        # Guildes : informations sur les guildes créées
        self.gacha_cur.execute('''CREATE TABLE IF NOT EXISTS guilds (
            guild_id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            owner_id INTEGER NOT NULL
        )''')
        # Membres de guildes : association guildes-utilisateurs
        self.gacha_cur.execute('''CREATE TABLE IF NOT EXISTS guild_members (
            guild_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            PRIMARY KEY (guild_id, user_id)
        )''')

        # Ajout de la colonne rank_points à user_profiles
        try:
            self.gacha_cur.execute("ALTER TABLE user_profiles ADD COLUMN rank_points INTEGER DEFAULT 1000")
        except sqlite3.OperationalError: pass
        
        # Pré-remplir les rangs si la table est vide
        self.gacha_cur.execute("SELECT COUNT(*) FROM pvp_ranks")
        if self.gacha_cur.fetchone()[0] == 0:
            self.gacha_cur.executemany("INSERT INTO pvp_ranks VALUES (?, ?, ?, ?)", PVP_RANKS)

        # Pré-remplir les missions
        self.gacha_cur.execute("SELECT COUNT(*) FROM missions")
        if self.gacha_cur.fetchone()[0] == 0:
            self.gacha_cur.executemany("INSERT INTO missions VALUES (?, ?, ?, ?, ?)", POSSIBLE_MISSIONS)
        
        # Ajout de la colonne is_favorite si elle manque (pour la compatibilité)
        try:
            self.gacha_cur.execute("ALTER TABLE user_inventory ADD COLUMN is_favorite BOOLEAN DEFAULT 0")
        except sqlite3.OperationalError: pass
        self.gachaeco_db.commit()

        try:
            self.gacha_cur.execute("ALTER TABLE cooldowns ADD COLUMN last_attack TIMESTAMP")
        except sqlite3.OperationalError:
            pass

        # Ajouter une colonne de cooldown pour le package si elle n'existe pas
        try:
            self.gacha_cur.execute("ALTER TABLE cooldowns ADD COLUMN last_package TIMESTAMP")
        except sqlite3.OperationalError:
            pass

        # NOUVEAU : ajouter la colonne de bordure dans l'inventaire si elle n'existe pas
        # Cette colonne stocke l'identifiant de la bordure appliquée à une carte. Une valeur NULL
        # signifie qu'aucune bordure spéciale n'est associée à la carte.
        try:
            self.gacha_cur.execute("ALTER TABLE user_inventory ADD COLUMN border TEXT")
        except sqlite3.OperationalError:
            pass

        # NOUVEAU : table des offres de trade. Permet de stocker les propositions d'échange
        # entre joueurs. Chaque offre a un statut (pending, accepted, cancelled), et les cartes
        # ne sont échangées que lors de l'acceptation. Les identifiants des cartes sont stockés
        # en texte (c'est un champ unique dans user_inventory).
        self.gacha_cur.execute('''CREATE TABLE IF NOT EXISTS trade_offers (
            trade_id INTEGER PRIMARY KEY AUTOINCREMENT,
            offerer_id INTEGER NOT NULL,
            receiver_id INTEGER NOT NULL,
            offered_card_id TEXT NOT NULL,
            requested_card_id TEXT NOT NULL,
            status TEXT DEFAULT 'pending',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP
        )''')

        # NOUVEAU : table des annonces du marché. Chaque ligne correspond à une carte listée
        # par un joueur, avec un prix en pièces ou fragments. Le champ currency peut être
        # 'coins' ou 'fragments'. Le champ active détermine si l'annonce est encore valide.
        self.gacha_cur.execute('''CREATE TABLE IF NOT EXISTS market_listings (
            listing_id INTEGER PRIMARY KEY AUTOINCREMENT,
            seller_id INTEGER NOT NULL,
            card_id TEXT NOT NULL,
            price INTEGER NOT NULL,
            currency TEXT DEFAULT 'coins',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            active BOOLEAN DEFAULT 1
        )''')

        # NOUVEAU : table des bordures achetées par les joueurs
        self.gacha_cur.execute('''CREATE TABLE IF NOT EXISTS user_borders (
            user_id INTEGER NOT NULL,
            border_id TEXT NOT NULL,
            PRIMARY KEY (user_id, border_id)
        )''')

        # NOUVEAU : tables pour les expéditions scénarisées
        self.gacha_cur.execute('''CREATE TABLE IF NOT EXISTS expeditions (
            user_id INTEGER PRIMARY KEY,
            difficulty TEXT NOT NULL,
            ends_at TEXT NOT NULL,
            reward_coins INTEGER NOT NULL,
            reward_fragments INTEGER NOT NULL,
            streak INTEGER DEFAULT 0
        )''')

        self.gacha_cur.execute('''CREATE TABLE IF NOT EXISTS expedition_history (
            history_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            difficulty TEXT NOT NULL,
            completed_at TEXT NOT NULL,
            reward_coins INTEGER NOT NULL,
            reward_fragments INTEGER NOT NULL,
            outcome TEXT NOT NULL
        )''')

        # Ajouter la colonne print_number à l'inventaire si elle n'existe pas
        try:
            self.gacha_cur.execute("ALTER TABLE user_inventory ADD COLUMN print_number TEXT")
        except sqlite3.OperationalError:
            pass

        # Table pour suivre le numéro d'impression (print) de chaque personnage.
        # Chaque fois qu'une carte est imprimée (tirée), on incrémente ce compteur.
        self.gacha_cur.execute('''CREATE TABLE IF NOT EXISTS print_counters (
            character_id INTEGER PRIMARY KEY,
            next_print INTEGER DEFAULT 1
        )''')

        default_chars = [
                # Overlord
            ("Nfirea Bareare", "N", "Overlord", "https://static.wikia.nocookie.net/overlordmaruyama/images/9/99/Nfirea_Databook.png/revision/latest?cb=20170516073803"),
            ("Enri Emmot", "N", "Overlord", "https://i.pinimg.com/736x/12/31/f0/1231f0497bfbf476654707a3439d8b34.jpg"),
            ("Nemu Emmot", "N", "Overlord", "https://static.wikia.nocookie.net/overlordmaruyama/images/d/d8/Nemu_V2.png/revision/latest?cb=20170315132644"),
            ("Lizzie Bareare", "N", "Overlord", "https://static.wikia.nocookie.net/overlordmaruyama/images/6/69/Lizzie_Bareare.png/revision/latest?cb=20170516074057"),
            ("Tuare", "N", "Overlord", "https://static.wikia.nocookie.net/overlordmaruyama/images/b/b9/Tsuare_Anime.png/revision/latest?cb=20181004222214"),
            ("Climb", "R", "Overlord", "https://static.wikia.nocookie.net/overlordmaruyama/images/1/1b/Climb_Anime.png/revision/latest?cb=20180211005539"),
            ("Brain Unglaus", "R", "Overlord", "https://static.wikia.nocookie.net/overlordmaruyama/images/2/2c/Brain_Anime.png/revision/latest?cb=20180210111918"),
            ("Gazef Stronoff", "R", "Overlord", "https://static.wikia.nocookie.net/overlordmaruyama/images/7/79/Gazef_Databook.png/revision/latest?cb=20191002032433"),
            ("Sebas Tian", "R", "Overlord", "https://static.wikia.nocookie.net/overlordmaruyama/images/0/0f/Sebas.png/revision/latest?cb=20240529223411"),
            ("Cocytus", "R", "Overlord", "https://static.wikia.nocookie.net/overlordmaruyama/images/2/2c/Cocytus_Anime_Updated.png/revision/latest?cb=20220209052603"),
            ("Evileye", "SR", "Overlord", "https://i.pinimg.com/736x/0c/1c/06/0c1c060c9a49f59b24ee417f77d6fda8.jpg"),
            ("Lakyus Alvein Dale Aindra", "SR", "Overlord", "https://i.pinimg.com/736x/a1/d2/2f/a1d22f0c8d95bb0b3a16050ae91b6dda.jpg"),
            ("Gagaran", "SR", "Overlord", "https://static.wikia.nocookie.net/overlordmaruyama/images/a/a7/Gagaran_Manga_Profile.png/revision/latest?cb=20220124210455"),
            ("Tia", "SR", "Overlord", "https://i.pinimg.com/736x/69/06/31/69063114f8234d4b64fe4612231a61d3.jpg"),
            ("Tina", "SR", "Overlord", "https://i.pinimg.com/736x/dd/21/c4/dd21c41b1386ffd88f65067c31e024f4.jpg"),
            ("Fluder Paradyne", "SR", "Overlord", "https://static.wikia.nocookie.net/overlordmaruyama/images/a/a5/Fluder_Paradyne_Manga_000.png/revision/latest?cb=20211205225337"),
            ("Jircniv Rune Farlord El-Nix", "SR", "Overlord", "https://i.pinimg.com/736x/aa/f7/be/aaf7beeaeebc6ebcf7693e26b48bb91a.jpg"),
            ("Aura Bella Fiora", "SSR", "Overlord", "https://i.pinimg.com/736x/e2/6b/56/e26b5602f06c48dc229a9b5b8fb58220.jpg"),
            ("Mare Bello Fiore", "SSR", "Overlord", "https://i.pinimg.com/736x/72/48/74/724874a51013f2bfe6119aec16459e1a.jpg"),
            ("Demiurge", "SSR", "Overlord", "https://i.pinimg.com/736x/b1/f2/a4/b1f2a4e51146192dad8da6ca71db47b2.jpg"),
            ("Shalltear Bloodfallen", "SSR", "Overlord", "https://i.pinimg.com/736x/a1/be/bf/a1bebf6101152744b2fcdec2cc2c552d.jpg"),
            ("Albedo", "SSR", "Overlord", "https://i.pinimg.com/736x/96/2f/b3/962fb367d6d1f96453f15e67dc86cb31.jpg"),
            ("Pandora's Actor", "SSR", "Overlord", "https://i.pinimg.com/736x/31/da/95/31da9540e52dede1621af216636f7d26.jpg"),
            ("Ainz Ooal Gown", "UR", "Overlord", "https://i.pinimg.com/736x/c2/91/8b/c2918b780ed9c4135795199ded3b88c6.jpg"),
            ("Momonga (Human Form)", "UR", "Overlord", "https://i.pinimg.com/736x/af/3a/9e/af3a9ecff424f7e0bf9e2a2beb619402.jpg"),
            ("Touch Me", "UR", "Overlord", "https://i.pinimg.com/736x/25/19/fd/2519fd5920e3852e7ab226688087b6ce.jpg"),
            ("Ulbert Alain Odle", "UR", "Overlord", "https://i.pinimg.com/736x/8f/96/40/8f96401681682db218cf54a574f6c347.jpg"),
            ("Bukubukuchagama", "UR", "Overlord", "https://i.pinimg.com/736x/0b/47/9c/0b479ca9e52a072dfa56f3b6cf76ee19.jpg"),
            ("Ainz Ooal Gown", "LR", "Overlord", "https://static.wikia.nocookie.net/overlordmaruyama/images/3/35/Overlord_10_Year_Anniversary.png/revision/latest/scale-to-width-down/1000?cb=20220617003024"),
            ("Rubedo", "LR", "Overlord", "https://i.pinimg.com/736x/83/d6/ba/83d6bacc7b45ee3387fb5859eb2c22f0.jpg"),
            ("Cure Elim Los Malvar", "LR", "Overlord", "https://static.wikia.nocookie.net/overlordmaruyama/images/d/da/Cure_LN.png/revision/latest?cb=20210706052323"),

            # Jujutsu Kaisen
            ("Nobara Kugisaki", "N", "Jujutsu Kaisen", "https://i.pinimg.com/736x/bc/f9/18/bcf9186913a8e7f85a8935b5899778a3.jpg"),
            ("Maki Zenin", "N", "Jujutsu Kaisen", "https://i.pinimg.com/736x/c8/5e/21/c85e21e6ae274703373fe73c5699909a.jpg"),
            ("Toge Inumaki", "N", "Jujutsu Kaisen", "https://i.pinimg.com/736x/6f/a0/e4/6fa0e449a1c0d206b7f4930cf23ed884.jpg"),
            ("Panda", "N", "Jujutsu Kaisen", "https://i.pinimg.com/736x/1a/b9/44/1ab9443775a0daabcc04a51671757132.jpg"),
            ("Kento Nanami", "R", "Jujutsu Kaisen", "https://i.pinimg.com/736x/e5/f3/d6/e5f3d69fa7780f15b454d4410b9ad424.jpg"),
            ("Aoi Todo", "R", "Jujutsu Kaisen", "https://i.pinimg.com/736x/53/69/b5/5369b5a13af01a2c4f22e525aff664fb.jpg"),
            ("Mai Zenin", "R", "Jujutsu Kaisen", "https://i.pinimg.com/736x/68/ce/3a/68ce3a826145a3f0feab53cb21fb3d79.jpg"),
            ("Noritoshi Kamo", "R", "Jujutsu Kaisen", "https://i.pinimg.com/736x/f5/38/fa/f538fa56503b9419f5ebcb76abe0b004.jpg"),
            ("Momo Nishimiya", "R", "Jujutsu Kaisen", "https://i.pinimg.com/736x/99/5d/5e/995d5e608847de18e0f8cc2f14f9ca2f.jpg"),
            ("Megumi Fushiguro", "SR", "Jujutsu Kaisen", "https://i.pinimg.com/736x/77/1f/bc/771fbc376ae658a3534fc8a14c69d663.jpg"),
            ("Yuji Itadori", "SR", "Jujutsu Kaisen", "https://i.pinimg.com/736x/8f/ee/4c/8fee4ccabff45b3e1b197b6bb279d587.jpg"),
            ("Yuta Okkotsu", "SR", "Jujutsu Kaisen", "https://i.pinimg.com/736x/09/32/42/0932428065fbff6d963d0f786f759480.jpg"),
            ("Satoru Gojo", "SR", "Jujutsu Kaisen", "https://i.pinimg.com/736x/6a/90/57/6a9057e6c2a724bd63a59e1d7da87ad8.jpg"),
            ("Suguru Geto", "SR", "Jujutsu Kaisen", "https://i.pinimg.com/736x/b3/66/06/b366061d3be84242bb90afebdf92d4c4.jpg"),
            ("Toji Fushiguro", "SSR", "Jujutsu Kaisen", "https://i.pinimg.com/736x/05/c7/9c/05c79c1651a754c1a6af13f8f4249125.jpg"),
            ("Satoru Gojo (Six Eyes)", "SSR", "Jujutsu Kaisen", "https://i.pinimg.com/736x/18/26/38/182638ce6bd40b4698331b79a97d6b94.jpg"),
            ("Suguru Geto (Curse Manipulation)", "SSR", "Jujutsu Kaisen", "https://i.pinimg.com/736x/85/ea/c2/85eac25f31fdd3ebb1f213bce476e7ec.jpg"),
            ("Yuta Okkotsu (Rika)", "SSR", "Jujutsu Kaisen", "https://i.pinimg.com/736x/c0/cd/b5/c0cdb5aebbdc590837e5d037fd7e619e.jpg"),
            ("Megumi Fushiguro (Ten Shadows)", "SSR", "Jujutsu Kaisen", "https://i.pinimg.com/736x/5a/61/c1/5a61c1262a3d8725ca601c4bbcf5e8f5.jpg"),
            ("Sukuna (Vessel)", "UR", "Jujutsu Kaisen", "https://i.pinimg.com/736x/55/df/3c/55df3c21933be3a86941386199dd4698.jpg"),
            ("Jogo", "UR", "Jujutsu Kaisen", "https://i.pinimg.com/736x/4b/f8/1f/4bf81fc6a92926634047e8a0671a5fc2.jpg"),
            ("Hanami", "UR", "Jujutsu Kaisen", "https://i.pinimg.com/736x/34/8e/41/348e41250e80ed05d8049b21bdf4068e.jpg"),
            ("Mahito", "UR", "Jujutsu Kaisen", "https://i.pinimg.com/736x/8b/f6/34/8bf6343470a915197d9f1a9cc6f24b47.jpg"),
            ("Sukuna (Ten Shadows)", "LR", "Jujutsu Kaisen", "https://i.pinimg.com/736x/90/0b/5b/900b5b360e7ac758598317188950980b.jpg"),
            ("Satoru Gojo (Unlimited Void)", "LR", "Jujutsu Kaisen", "https://i.pinimg.com/736x/67/4b/a3/674ba33c66b9273781eb21cc345852a2.jpg"),
            ("Yuji Itadori (Awakened)", "LR", "Jujutsu Kaisen", "https://i.pinimg.com/736x/f4/be/8a/f4be8a2b3e6f9985ddf56abf767dd30a.jpg"),
            ("Mahoraga", "LR", "Jujutsu Kaisen", "https://i.pinimg.com/736x/95/cc/c8/95ccc8797acce43bce71805b38f3857f.jpg"),
            ("Sukuna (King of Curses)", "SCR", "Jujutsu Kaisen", "https://i.pinimg.com/736x/04/02/e0/0402e017526a5232ca7f723dbf18a956.jpg"),
            ("Satoru Gojo (Prime)", "SCR", "Jujutsu Kaisen", "https://i.pinimg.com/736x/e9/22/51/e92251adfd6d00983ed85070590adfe8.jpg"),
            ("Shinjuku fight", "POSTER", "Jujutsu Kaisen", "https://i.pinimg.com/736x/1b/d2/67/1bd2675237268f764593e7944049e32a.jpg"),
            ("Shibuya Incident", "POSTER", "Jujutsu Kaisen", "https://i.pinimg.com/736x/e4/39/4c/e4394cc97b0f3cab3a11be134131dcd9.jpg"),
            ("The One Who Broke Heaven Restriction", "DIVINE", "Jujutsu Kaisen", "https://i.pinimg.com/736x/79/e5/d8/79e5d81e1b0c21ce701a1da6c5800a94.jpg"),
            ("Strongest Of History VS Strongest Of Today", "DIVINE", "Jujutsu Kaisen", "https://i.pinimg.com/736x/9b/04/8c/9b048c1f25b9736a42007f9877432e81.jpg"),
            ("Astolfo", "SCR", "Fate", "https://i.pinimg.com/736x/fc/c2/74/fcc274c9ff167a54aeb41d072fc0d177.jpg"),
            ("Astolfo", "SCR", "Fate", "https://i.pinimg.com/736x/a7/bc/e5/a7bce517647ced78c9d88f8ced4cf47d.jpg"),


            # Dragon Ball
            ("Yamcha", "N", "Dragon Ball", "https://i.pinimg.com/736x/fa/23/5c/fa235c8fc5e07698148eaba68a79c992.jpg"),
            ("Krillin", "N", "Dragon Ball", "https://i.pinimg.com/736x/a4/bb/c2/a4bbc2900ba336af1e6d7ce1738a69c0.jpg"),
            ("Tien Shinhan", "N", "Dragon Ball", "https://i.pinimg.com/736x/3e/03/72/3e037259452aea09f0ca15a11a04725c.jpg"),
            ("Chiaotzu", "N", "Dragon Ball", "https://i.pinimg.com/736x/10/81/bc/1081bc2a2c74ca9d4670d9904db029b1.jpg"),
            ("Master Roshi", "N", "Dragon Ball", "https://i.pinimg.com/736x/60/85/46/6085466423ceb014df1524e3271edd28.jpg"),
            ("Piccolo", "R", "Dragon Ball", "https://i.pinimg.com/736x/9e/4d/78/9e4d78c2f55c67380b7475d3c2a5ee31.jpg"),
            ("Gohan (Kid)", "R", "Dragon Ball", "https://i.pinimg.com/736x/c1/3d/0c/c13d0c58855dd0465225b2108899651c.jpg"),
            ("Trunks (Kid)", "R", "Dragon Ball", "https://i.pinimg.com/736x/47/03/d2/4703d2824f1385c29b38ecf1fcd8a9d5.jpg"),
            ("Goten", "R", "Dragon Ball", "https://i.pinimg.com/736x/0f/db/1c/0fdb1cc4f607df2895aeccba9c557a4c.jpg"),
            ("Android 18", "R", "Dragon Ball", "https://i.pinimg.com/736x/2d/17/0e/2d170e08ffad5012b123eb48914045a5.jpg"),
            ("Goku", "SR", "Dragon Ball", "https://i.pinimg.com/736x/ae/db/20/aedb208b1f354e3bf8d2f6cf876f8ddf.jpg"),
            ("Vegeta", "SR", "Dragon Ball", "https://i.pinimg.com/736x/e7/d3/f2/e7d3f2e332d99fb1ae350694063e8d31.jpg"),
            ("Gohan (Teen)", "SR", "Dragon Ball", "https://i.pinimg.com/736x/e9/58/2e/e9582eedddf16aff61f93494a2eaaf24.jpg"),
            ("Trunks (Future)", "SR", "Dragon Ball", "https://i.pinimg.com/736x/43/db/71/43db71c6beb44971cdf5fcac4e9b4694.jpg"),
            ("Android 17", "SR", "Dragon Ball", "https://i.pinimg.com/736x/5d/4f/38/5d4f38133748993dbc729e6b6ec22a6c.jpg"),
            ("Goku (Super Saiyan)", "SSR", "Dragon Ball", "https://i.pinimg.com/736x/9d/01/7b/9d017b92c50f5fe486a339f4a824399a.jpg"),
            ("Vegeta (Super Saiyan)", "SSR", "Dragon Ball", "https://i.pinimg.com/736x/fb/c1/4e/fbc14e69b8cc4be012b77c9db01fd350.jpg"),
            ("Gohan (Super Saiyan 2)", "SSR", "Dragon Ball", "https://i.pinimg.com/736x/0b/be/60/0bbe60171c6216fd09df2969e36ed914.jpg"),
            ("Trunks (Super Saiyan)", "SSR", "Dragon Ball", "https://i.pinimg.com/736x/bd/86/35/bd863541dfb1e9a0dee67a90a70a3cf4.jpg"),
            ("Frieza", "UR", "Dragon Ball", "https://i.pinimg.com/736x/3b/66/57/3b665747938ea17422cac028d7d421e6.jpg"),
            ("Cell (Perfect)", "UR", "Dragon Ball", "https://i.pinimg.com/736x/63/b3/08/63b30862d760410f5bf07c61bd9569a5.jpg"),
            ("Majin Buu", "UR", "Dragon Ball", "https://i.pinimg.com/736x/2a/eb/17/2aeb17816e82e172d2ad2816a89da3ec.jpg"),
            ("Broly", "UR", "Dragon Ball", "https://i.pinimg.com/736x/c4/77/d6/c477d6123be2d1b9f89cc178dc938be0.jpg"),
            ("Jiren", "UR", "Dragon Ball", "https://i.pinimg.com/736x/5a/59/df/5a59df2a0c1881e334102a1b115c8c65.jpg"),
            ("Goku (Ultra Instinct)", "LR", "Dragon Ball", "https://i.pinimg.com/736x/ef/87/52/ef8752ce100df16eba9946265eac4e90.jpg"),
            ("Vegeta (Ultra Ego)", "LR", "Dragon Ball", "https://i.pinimg.com/736x/e0/43/3b/e0433b420fa59c9b8c479fc809ffab45.jpg"),
            ("Gohan (Beast)", "LR", "Dragon Ball", "https://i.pinimg.com/736x/58/09/2b/58092b37fa2f98be9dabdbf8cbc80537.jpg"),
            ("Frieza (Black)", "LR", "Dragon Ball", "https://i.pinimg.com/736x/de/f8/1d/def81da4c900a81fb30f74a9fdbcc616.jpg"),
            ("Goku (Mastered Ultra Instinct)", "SCR", "Dragon Ball", "https://i.pinimg.com/736x/c3/ad/55/c3ad5509372c533078f87296eff78f8f.jpg"),
            ("Vegeta (Royal Blue)", "SCR", "Dragon Ball", "https://i.pinimg.com/736x/77/6a/f6/776af6ae1e5e2aa5d5baaf6a8d54cf8d.jpg"),
            ("Zeno (Omni-King)", "SCR", "Dragon Ball", "https://i.pinimg.com/736x/38/a7/e5/38a7e5342405efe4898822eb18e6b144.jpg"),
            ("Whis", "SCR", "Dragon Ball", "https://i.pinimg.com/736x/81/97/f0/8197f010d1eba5408d9074eb2c6a3a35.jpg"),
            # INCINCIBLE

            ("Invincible War", "POSTER", "Invincible", "https://i.pinimg.com/736x/ae/d5/93/aed5935a32bae332c7d6218401ebcecd.jpg"),
            ("Dupli Kate (base)", "N", "Invincible", "https://i.pinimg.com/736x/f8/cd/5f/f8cd5f3dd224106c9314c854e9d41a1d.jpg"),
            ("Shrinking Rae", "N", "Invincible", "https://i.pinimg.com/736x/98/90/84/989084ce321e691a39e7d8796c68a75b.jpg"),
            ("Black Samson", "N", "Invincible", "https://i.pinimg.com/736x/84/9c/83/849c831e039422031412385ec53fe782.jpg"),
            ("Monster Girl (human form)", "N", "Invincible", "https://i.pinimg.com/736x/78/2f/56/782f56ed88f428d07eb803a63a448773.jpg"),
            ("Bulletproof", "N", "Invincible", "https://i.pinimg.com/736x/e7/6a/e6/e76ae6f7a8587904cd65b1c29dde0852.jpg"),


            ("Rex Splode", "R", "Invincible", "https://i.pinimg.com/736x/f3/46/cb/f346cb7ad25d7c3163213b507c8c4997.jpg"),
            ("The Immortal", "R", "Invincible", "https://i.pinimg.com/736x/db/6e/67/db6e672138f7d5cfad6021a558d75548.jpg"),
            ("Titan", "R", "Invincible", "https://i.pinimg.com/736x/23/92/85/239285b6f7417dd1d375c7e8c5748e36.jpg"),
            ("Robot (Base Armor)", "R", "Invincible", "https://i.pinimg.com/736x/78/a4/6a/78a46a9149bed6dad191ed9e3b1bfa4e.jpg"),
            ("Tech Jacket", "R", "Invincible", "https://i.pinimg.com/736x/84/16/93/841693cad55d3598ae4bcf154303c4f9.jpg"),


            ("Atom Eve (Base)", "SR", "Invincible", "https://i.pinimg.com/736x/72/43/5c/72435c17e92b0bdc5f82f9e67fede3cb.jpg"),
            ("Allen the Alien (Base)", "SR", "Invincible", "https://i.pinimg.com/736x/1e/14/2e/1e142edab3952254df18b63cc9baae39.jpg"),
            ("Robot (Comics)", "SR", "Invincible", "https://i.pinimg.com/736x/8b/6c/17/8b6c17e33346fdd312a540aab5b2214a.jpg"),
            ("Cecil Stedman", "SR", "Invincible", "https://i.pinimg.com/736x/f2/f6/9f/f2f69f7107e6c96636d40433a9450060.jpg"),
            ("Thula", "SR", "Invincible", "https://i.pinimg.com/736x/d8/c9/b5/d8c9b5ca71c0602d7d30c9b2330f518f.jpg"),


            ("Mark Grayson (Base Invincible)", "SSR", "Invincible", "https://i.pinimg.com/736x/5f/d5/88/5fd58813b809e76de865661f1f93e5f5.jpg"),
            ("Nolan (Base Omni-Man)", "SSR", "Invincible", "https://i.pinimg.com/736x/68/cf/6e/68cf6e9e1fc5e6966dd4e578ff8a25f6.jpg"),
            ("Battle Beast (base)", "SSR", "Invincible", "https://i.pinimg.com/736x/bc/15/91/bc1591fc23a28599267e9f0690b95ebb.jpg"),
            ("Donald Ferguson (upgraded Form)", "SSR", "Invincible", "https://i.pinimg.com/736x/0a/28/03/0a2803f103831d8022a8cd6b5e341d10.jpg"),
            ("General Kregg", "SSR", "Invincible", "https://i.pinimg.com/736x/f7/2f/4a/f72f4a9a4cd0a7efad915f9ee60e09d8.jpg"),


            ("Atom Eve (Full Power)", "UR", "Invincible", "https://i.pinimg.com/736x/8e/11/fa/8e11fa52a88df85ee56ef4e721cd4758.jpg"),
            ("Omni-Man (After Conquest Of Earth)", "UR", "Invincible", "https://i.pinimg.com/736x/00/a2/e4/00a2e451f6045134d4edc1ded0e3bf4d.jpg"),
            ("Mark (Invincible After Viltrum)", "UR", "Invincible", "https://i.pinimg.com/736x/fc/db/0e/fcdb0eba46821d6d16aa62f29aa43f2f.jpg"),
            ("Oliver Grayson (Kid Omni-Man)", "UR", "Invincible", "https://i.pinimg.com/736x/8a/65/b0/8a65b07de2b833baa3ec674808873e50.jpg"),
            ("Thaedus (Base)", "UR", "Invincible", "https://i.pinimg.com/736x/5e/7d/29/5e7d2998f4a2b15f89b7d1949906a3dc.jpg"),


            ("Oliver (Long Hair version)", "LR", "Invincible", "https://i.pinimg.com/736x/c6/57/fd/c657fd3ba4d3a32cb901850a44ef60f4.jpg"),
            ("Allan The Alien (Prime)", "LR", "Invincible", "https://i.pinimg.com/736x/dd/33/76/dd3376f1631aa05d1787d453d13f041e.jpg"),
            ("Ursaal", "LR", "Invincible", "https://i.pinimg.com/736x/cd/77/c8/cd77c8ea2c438c49169809af609aeffd.jpg"),
            ("Conquest", "LR", "Invincible", "https://i.pinimg.com/736x/ad/46/b8/ad46b82b353b47fb681d2d1f7b006d00.jpg"),
            ("The Grand Regant Thragg (Base)", "LR", "Invincible", "https://i.pinimg.com/736x/55/33/7b/55337bcbd2ae1ed2e3d211be69d2cf6b.jpg"),



            ("Whatsapp Mark", "SCR", "Invincible", "https://i.pinimg.com/736x/3a/59/2d/3a592d3f73d5920166cbcd683eb9d149.jpg"),
            ("Emperor Nolan", "SCR", "Invincible", "https://i.pinimg.com/736x/fb/62/5f/fb625f49133bbb4e08ebfa0e7d882a75.jpg"),
            ("Emperor Mark", "SCR", "Invincible", "https://i.pinimg.com/736x/ef/13/99/ef13999e995c6c5ad67d844987cdafe9.jpg"),
            ("Thragg (Full Power)", "SCR", "Invincible", "https://i.pinimg.com/736x/ab/b1/ac/abb1ac15006a4790754cadfa4dead5a6.jpg"),
            ("Emperor Argall", "SCR", "Invincible", "https://i.pinimg.com/736x/43/93/83/439383cf6d4d511ca64d08828ffa6929.jpg"),
            # One Piece
            ("Usopp", "N", "One Piece", "https://i.pinimg.com/736x/50/ea/cd/50eacdf0c9fc4fc2d239ca9337bc0331.jpg"),
            ("Nami", "N", "One Piece", "https://i.pinimg.com/736x/ab/06/73/ab0673b6a33aab0937950320c9b73ab0.jpg"),
            ("Chopper", "N", "One Piece", "https://i.pinimg.com/736x/df/86/7a/df867ae5dc41bcd988f2d41686f3dc71.jpg"),
            ("Brook", "N", "One Piece", "https://i.pinimg.com/736x/d8/70/13/d8701309d70286dace81b2aa26a2a806.jpg"),
            ("Franky", "N", "One Piece", "https://i.pinimg.com/736x/c6/d6/d6/c6d6d60a94090868d6957a12fbb7955b.jpg"),
            ("Sanji", "R", "One Piece", "https://i.pinimg.com/736x/96/77/a5/9677a5c0540a8d58f360e8815699d7e6.jpg"),
            ("Zoro", "R", "One Piece", "https://i.pinimg.com/736x/9b/d4/67/9bd4677a8ac5708149c03f6a73b343c8.jpg"),
            ("Robin", "R", "One Piece", "https://i.pinimg.com/736x/f7/1b/75/f71b7577e53a1bff6c094a0c5b4abd70.jpg"),
            ("Jinbe", "R", "One Piece", "https://i.pinimg.com/736x/19/39/64/193964399abe484e62723aaa09c9f99c.jpg"),
            ("Vivi", "R", "One Piece", "https://i.pinimg.com/736x/49/c6/d5/49c6d5a57a4fa8f5d1bea189c31b8a09.jpg"),
            ("Luffy", "SR", "One Piece", "https://i.pinimg.com/736x/5a/ef/da/5aefda16973c4dba98170ba30b36302b.jpg"),
            ("Ace", "SR", "One Piece", "https://i.pinimg.com/736x/39/ed/b6/39edb6e02902bbce797364f7eef65936.jpg"),
            ("Sabo", "SR", "One Piece", "https://i.pinimg.com/736x/57/a6/ce/57a6cec9c0767599ed8448cddb96d814.jpg"),
            ("Law", "SR", "One Piece", "https://i.pinimg.com/736x/c5/7f/5d/c57f5d876d3c7ef66611f97ccac7e636.jpg"),
            ("Sanji (Diable Jambe)", "SSR", "One Piece", "https://i.pinimg.com/736x/d2/6e/48/d26e4856dd66fa81a012737838568b40.jpg"),
            ("Whitebeard", "UR", "One Piece", "https://i.pinimg.com/736x/90/1c/12/901c1226dc6a567c62a88b1f4e6008aa.jpg"),
            ("Kaido", "UR", "One Piece", "https://i.pinimg.com/736x/97/99/95/979995073ef476532c800f2e6653f350.jpg"),
            ("Big Mom", "UR", "One Piece", "https://i.pinimg.com/736x/ca/bb/9b/cabb9b0f4b9db6de4330c1eafb88ac17.jpg"),
            ("Shanks", "UR", "One Piece", "https://media.discordapp.net/attachments/1162691135911759933/1381015647831724123/ezgif.com-optimize.gif?ex=6845fa8c&is=6844a90c&hm=3316785d117b32a59d620071776edbfeabe22b8000cbf23b388184630feae80b&=&width=480&height=853"),
            ("Luffy (Gear 5)", "LR", "One Piece", "https://i.pinimg.com/736x/27/a5/44/27a544bbc4e910f58ddd3aafdd34bbea.jpg"),
            ("Zoro (King of Hell)", "LR", "One Piece", "https://i.pinimg.com/736x/d1/a9/55/d1a9550982289e9c549356bbede4874b.jpg"),
            ("Yamato", "LR", "One Piece", "https://i.pinimg.com/736x/c0/43/3c/c0433cb77baa862daf6296643ad3c8b0.jpg"),
            ("Imu", "SCR", "One Piece", "https://i.pinimg.com/736x/bd/39/99/bd3999c77de47d45ca250035552418e3.jpg"),
            ("Joyboy", "SCR", "One Piece", "https://i.pinimg.com/736x/be/ab/4a/beab4af7a27af65a08a80a009ee5a836.jpg"),

            # JoJo's Bizarre Adventure
            ("Speedwagon", "N", "JoJo", "https://i.pinimg.com/736x/7d/2a/37/7d2a37328fc4349f5f7bcefaa197a69e.jpg"),
            ("Erina Pendleton", "N", "JoJo", "https://i.pinimg.com/736x/85/a5/3b/85a53b550ffc774354b9b929ccdd4e23.jpg"),
            ("Suzi Q", "N", "JoJo", "https://i.pinimg.com/736x/39/9a/59/399a596f01ae18fd8f32ab297564f588.jpg"),
            ("Jonathan Joestar", "R", "JoJo", "https://i.pinimg.com/736x/a5/d3/b1/a5d3b16b38638c2b9424c87c2bef656f.jpg"),
            ("Joseph Joestar", "R", "JoJo", "https://i.pinimg.com/736x/69/d6/f9/69d6f94b71f8242b06f5fe853d885e6d.jpg"),
            ("Caesar Zeppeli", "R", "JoJo", "https://i.pinimg.com/736x/d6/4e/a9/d64ea99d6e0f18a5c36f3d8cf37eb132.jpg"),
            ("Lisa Lisa", "R", "JoJo", "https://i.pinimg.com/736x/49/60/f8/4960f8776844469701ad518c906e1091.jpg"),
            ("Polnareff", "R", "JoJo", "https://i.pinimg.com/736x/df/0a/0b/df0a0be31d801d84dacaa0ca0bff9b31.jpg"),
            ("Jotaro Kujo", "SR", "JoJo", "https://i.pinimg.com/736x/b6/c3/2b/b6c32bb46f99096c22b0e7af2e448ea7.jpg"),
            ("Giorno Giovanna", "SR", "JoJo", "https://i.pinimg.com/736x/7a/b6/25/7ab6250f8cb77917f387c9b3ee46f484.jpg"),
            ("Josuke (Crazy Diamond)", "SSR", "JoJo", "https://i.pinimg.com/736x/29/24/28/29242836361682745f383689779aca38.jpg"),
            ("Jolyne (Stone Free)", "SSR", "JoJo", "https://i.pinimg.com/736x/5f/a7/a4/5fa7a44dab2878492873100a84ebb996.jpg"),
            ("Johnny (Tusk)", "SSR", "JoJo", "https://i.pinimg.com/736x/a1/6a/4a/a16a4a53f559f4c9000240e73e147987.jpg"),
            ("Kira Yoshikage", "UR", "JoJo", "https://i.pinimg.com/736x/f4/fe/48/f4fe488597d9261e564da4a6317ae336.jpg"),
            ("Diavolo", "UR", "JoJo", "https://i.pinimg.com/736x/79/ff/3d/79ff3d6bf280990ea0bc3847d236ce73.jpg"),
            ("Giorno (Gold Experience Requiem)", "LR", "JoJo", "https://i.pinimg.com/736x/10/95/2c/10952c122f3d57e7e2be33642f997b98.jpg"),
            ("Pucci (Made in Heaven)", "LR", "JoJo", "https://i.pinimg.com/736x/00/7b/e1/007be11138d56a1ccc3e0ab66b31141a.jpg"),
            ("Funny Valentine (D4C Love Train)", "SCR", "JoJo", "https://i.pinimg.com/736x/12/4b/f2/124bf2b91c5587e393461d8bea916d94.jpg"),

            # Attack on Titan (SNK)
            ("Connie Springer", "N", "SNK", "https://i.pinimg.com/736x/eb/b5/8d/ebb58de0d4d673628485fed3162f6ebd.jpg"),
            ("Sasha Blouse", "N", "SNK", "https://i.pinimg.com/736x/25/33/e9/2533e9465642d8c0246dfb1291c7b398.jpg"),
            ("Jean Kirstein", "N", "SNK", "https://i.pinimg.com/736x/d9/93/54/d993546a79255c37d9593713d1d7d9aa.jpg"),
            ("Marco Bott", "N", "SNK", "https://i.pinimg.com/736x/5b/9e/23/5b9e231643696f91196145dcb7f754b2.jpg"),
            ("Ymir", "N", "SNK", "https://i.pinimg.com/736x/04/60/ff/0460ff03d1092771f206d2e3589d2108.jpg"),
            ("Mikasa Ackerman", "R", "SNK", "https://i.pinimg.com/736x/3c/14/f0/3c14f0863745e5f75611ed4ac062eddf.jpg"),
            ("Armin Arlert", "R", "SNK", "https://i.pinimg.com/736x/92/52/85/9252852789db23a177d1e072246aaf58.jpg"),
            ("Hange Zoë", "R", "SNK", "https://i.pinimg.com/736x/c6/9f/af/c69faf0e5654f2ef818dab4c1485088e.jpg"),
            ("Eren Yeager", "SR", "SNK", "https://i.pinimg.com/736x/7b/91/e4/7b91e48414ebc16f4263ad61060c3aa1.jpg"),
            ("Erwin Smith", "SR", "SNK", "https://i.pinimg.com/736x/fa/98/6e/fa986e26edcc46f3ded281d220079df8.jpg"),
            ("Annie Leonhart", "SR", "SNK", "https://i.pinimg.com/736x/8e/0a/da/8e0adad9a61e307083b4de1260f92c20.jpg"),
            ("Reiner Braun", "SR", "SNK", "https://i.pinimg.com/736x/73/ca/16/73ca16b99fd142b82fc8ff164a959f5b.jpg"),
            ("Bertholdt Hoover", "SR", "SNK", "https://i.pinimg.com/736x/f9/a6/76/f9a676a9019989fd62a7294cddbd925b.jpg"),
            ("Levi", "SSR", "SNK", "https://i.pinimg.com/736x/36/45/3d/36453d23b58e6465ca3f71027b06db93.jpg"),
            ("Ymir Fritz", "LR", "SNK", "https://i.pinimg.com/736x/dd/41/a5/dd41a5d16afbf4b1b007e7b8e82044e9.jpg"),
            ("Eren (Final Form)", "SCR", "SNK", "https://i.pinimg.com/736x/5c/31/6d/5c316dc10389c609b131c9e5435d9fce.jpg"),
            ("The Rumbling", "SCR", "SNK", "https://i.pinimg.com/736x/9d/99/7f/9d997f24f3ff9906a07129941b4649e0.jpg"),
            
            # Bleach
            ("Orihime", "SCR", "Bleach", "https://i.pinimg.com/736x/7c/01/1b/7c011b5b040985dde0d44b2c26589049.jpg"),
            ("Hanatarō Yamada", "N", "Bleach", "https://i.imgur.com/M7OMGpg.jpeg"),
            ("Kon", "N", "Bleach", "https://i.pinimg.com/736x/52/7e/ac/527eaca42881f3af7f0a459a185fc6c4.jpg"),
            ("Keigo Asano", "N", "Bleach", "https://i.pinimg.com/736x/60/e8/1b/60e81bdc90c754cf524eaa1a92c9f355.jpg"),
            ("Mizuiro Kojima", "N", "Bleach", "https://i.pinimg.com/736x/54/4d/a6/544da625d2982d2f432d06cda4b4f50c.jpg"),
            ("Kiyone Kotetsu", "N", "Bleach", "https://i.pinimg.com/736x/e7/70/74/e770747accec536366b28e9ea2ee9988.jpg"),
            ("Ikkaku Madarame", "R", "Bleach", "https://i.pinimg.com/736x/d7/40/62/d74062ce644d3238afd3958327d8c9c0.jpg"),
            ("Yumichika Ayasegawa", "R", "Bleach", "https://i.pinimg.com/736x/40/59/2c/40592cc6c891a4ac411ec831b30eb3ef.jpg"),
            ("Isane Kotetsu", "R", "Bleach", "https://i.pinimg.com/736x/69/a1/6e/69a16ee56c5ecde73a0f6eae5b30c616.jpg"),
            ("Nemu Kurotsuchi", "R", "Bleach", "https://i.pinimg.com/736x/90/c1/0c/90c10ce5cdbfc38d394519158296a8e3.jpg"),
            ("Mashiro Kuna", "R", "Bleach", "https://i.pinimg.com/736x/c8/29/03/c82903001e485a1f6e0939463d519f2a.jpg"),
            ("Renji Abarai", "SR", "Bleach", "https://i.pinimg.com/736x/75/74/ce/7574ceb9f54d73ddb2b053a714d6d90f.jpg"),
            ("Rukia Kuchiki", "SR", "Bleach", "https://i.pinimg.com/736x/15/00/87/1500878a46d179db5b19ea9113588f90.jpg"),
            ("Yoruichi Shihōin", "SR", "Bleach", "https://i.pinimg.com/736x/82/7c/3f/827c3f6babbf476b48d3ac1cf552127a.jpg"),
            ("Uryū Ishida", "SR", "Bleach", "https://i.pinimg.com/736x/5e/74/20/5e742093e57a4394dce6782977be9cc1.jpg"),
            ("Orihime Inoue", "SR", "Bleach", "https://i.pinimg.com/736x/48/4b/4d/484b4dcdac1ba6699cbf851c354e8898.jpg"),
            ("Yasutora Sado", "SR", "Bleach", "https://i.pinimg.com/736x/3e/41/75/3e41756ea96ebea5e92b488e1b008ae6.jpg"),
            ("Kūkaku Shiba", "SR", "Bleach", "https://i.pinimg.com/736x/f8/e7/95/f8e7956977bdc160399e49e20a830ca1.jpg"),
            ("Jūshirō Ukitake", "SR", "Bleach", "https://i.pinimg.com/736x/c8/2b/6c/c82b6cddd0e5ff68dfebc934fcfa1e16.jpg"),
            ("Shunsui Kyōraku", "SR", "Bleach", "https://i.pinimg.com/736x/eb/f0/9b/ebf09bda0ff1137d06dc5f154bd8dcd6.jpg"),
            ("Tōshirō Hitsugaya", "SSR", "Bleach", "https://i.pinimg.com/736x/33/1d/3f/331d3fc299602be103b5e862080d9bc4.jpg"),
            ("Kisuke Urahara", "SSR", "Bleach", "https://i.pinimg.com/736x/2f/70/88/2f7088aa87a8c46945b5434c8474f917.jpg"),
            ("Mayuri Kurotsuchi", "SSR", "Bleach", "https://i.pinimg.com/736x/6f/1d/47/6f1d47020ba62a3cf5adfec4884e35dc.jpg"),
            ("Sajin Komamura", "SSR", "Bleach", "https://i.pinimg.com/736x/5a/54/ad/5a54ad36cc14756f3ef268bf8773fed1.jpg"),
            ("Retsu Unohana", "SSR", "Bleach", "https://i.pinimg.com/736x/99/0b/c3/990bc3b8d7c5db2918d661ee9f59e132.jpg"),
            ("Kenpachi Zaraki", "SSR", "Bleach", "https://i.pinimg.com/736x/d1/c4/79/d1c4792481f7c4de5a68d8dbfd8ad225.jpg"),
            ("Byakuya Kuchiki", "SSR", "Bleach", "https://i.pinimg.com/736x/6a/71/e8/6a71e81e2518ae059649af95c7e426eb.jpg"),
            ("Sōsuke Aizen", "SSR", "Bleach", "https://i.pinimg.com/736x/44/d3/ad/44d3ad1703cd58555465db6133cdb90b.jpg"),
            ("Gin Ichimaru", "SSR", "Bleach", "https://i.pinimg.com/736x/03/92/db/0392db6aaf78cbd36eafecad3eb11e2d.jpg"),
            ("Kaname Tōsen", "SSR", "Bleach", "https://i.pinimg.com/736x/69/c9/86/69c986f8ecc8640c12d30760c038afd3.jpg"),
            ("Ichigo Kurosaki (Bankai)", "UR", "Bleach", "https://i.pinimg.com/736x/5a/a4/31/5aa431d758417b5b0bf710f3c5499626.jpg"),
            ("Grimmjow Jaegerjaquez", "UR", "Bleach", "https://i.pinimg.com/736x/9c/77/76/9c77762b185b57069f5addd4d174f8a6.jpg"),
            ("Ulquiorra Cifer", "UR", "Bleach", "https://i.pinimg.com/736x/99/8f/5d/998f5dc524a6fe106eb68a08f52e496e.jpg"),
            ("Nelliel (Nerfed)", "UR", "Bleach", "https://i.pinimg.com/736x/46/b7/ef/46b7ef15cf224050edae7cdb5ea4b655.jpg"),
            ("Tier Harribel", "UR", "Bleach", "https://i.pinimg.com/736x/28/64/28/2864283c878d7543464e330d17e5d8dc.jpg"),
            ("Coyote Starrk", "UR", "Bleach", "https://i.pinimg.com/736x/81/6b/06/816b06df89cf827c2e0bcdeec24508bf.jpg"),
            ("Baraggan Louisenbairn", "UR", "Bleach", "https://i.pinimg.com/736x/6e/61/c2/6e61c2d103226f2f40cf0a9da95c5788.jpg"),
            ("Yammy Llargo", "UR", "Bleach", "https://i.pinimg.com/736x/b6/47/40/b64740025fe4e8db4b77eea213c5e95a.jpg"),
            ("Szayelaporro Granz", "UR", "Bleach", "https://i.pinimg.com/736x/f6/0a/44/f60a44b01b5064c8c1f3e451a295e062.jpg"),
            ("Aaroniero Arruruerie", "UR", "Bleach", "https://i.pinimg.com/736x/13/90/4a/13904ac6e7d6fd9aa39e7903fca8eb69.jpg"),
            ("Ichigo Kurosaki (Mugetsu)", "LR", "Bleach", "https://i.pinimg.com/736x/dc/d0/39/dcd0397766a135f4fb8b3bd69b431cbf.jpg"),
            ("Sōsuke Aizen (Final Fusion)", "LR", "Bleach", "https://i.pinimg.com/736x/0a/67/8a/0a678a8deb2797e205f913b894b5ef49.jpg"),
            ("Yamamoto Genryūsai (Bankai)", "LR", "Bleach", "https://i.pinimg.com/736x/b4/cc/71/b4cc71bac68cba20b52597b89bacb122.jpg"),
            ("Shinji Hirako (Vizard)", "LR", "Bleach", "https://i.pinimg.com/736x/7a/9a/c2/7a9ac28d6218e10b58c0dc231a47b96f.jpg"),
            ("Hiyori Sarugaki (Vizard)", "LR", "Bleach", "https://i.pinimg.com/736x/e1/4f/40/e14f4065516c86c7c853eb59fa758906.jpg"),
            ("Ichigo Kurosaki (Final Getsuga Tenshō)", "SCR", "Bleach", "https://i.pinimg.com/736x/d5/ed/2e/d5ed2ed25342878270c72d7abced2a3e.jpg"),
            ("Yhwach (The Almighty)", "SCR", "Bleach", "https://i.pinimg.com/736x/df/e6/52/dfe652db8049596e1d52f0f5cf1c1c07.jpg"),
            ("Aizen Sōsuke (Chair Form)", "SCR", "Bleach", "https://i.pinimg.com/736x/c4/9f/75/c49f75e7a0a19e00175de99c94df791f.jpg"),
            ("Ichibe Hyōsube", "SCR", "Bleach", "https://i.pinimg.com/736x/fd/ce/1a/fdce1ac395fb6f6f56c0ceba99011284.jpg"),
            ("Senjumaru Shutara", "SCR", "Bleach", "https://i.pinimg.com/736x/37/67/80/376780ccbe85e7bdf8d68180fd8044e1.jpg"),
            ("Kirio Hikifune", "SCR", "Bleach", "Kirio Hikifune"),
            ("Ichigo Kurosaki (True Bankai)", "SCR", "Bleach", "https://i.pinimg.com/736x/2d/70/fc/2d70fc4aead30e0444f40c479ba62e7c.jpg"),
            ("Nelliel Tu Odelschwanck", "SCR", "Bleach", "https://i.pinimg.com/736x/ed/83/57/ed83574e121c521e56848208decb421a.jpg"),
            ("Beach Party", "POSTER", "Bleach", "https://i.pinimg.com/736x/42/0b/53/420b5333d56590b35d0b2cc0690132eb.jpg"),
            ("Orihime Inoue", "SCR", "Bleach", "https://i.pinimg.com/736x/03/74/27/0374270c87e086a317e920f395c9ff60.jpg"),

            # Demon Slayer
            ("Zenitsu Agatsuma (Standard)", "N", "Demon Slayer", "https://i.imgur.com/JzV9R9Y.png"),
            ("Inosuke Hashibira (Standard)", "N", "Demon Slayer", "https://i.pinimg.com/736x/91/f3/37/91f337c709229bc0331e9bdc48092e59.jpg"),
            ("Kanao Tsuyuri", "N", "Demon Slayer", "https://i.pinimg.com/736x/ba/59/69/ba5969d58c0362a43a26f16e14129605.jpg"),
            ("Genya Shinazugawa", "N", "Demon Slayer", "https://i.pinimg.com/736x/15/c6/6b/15c66b5ed6c9ec6edba273925dc146c0.jpg"),
            ("Murata", "N", "Demon Slayer", "https://i.pinimg.com/736x/1a/3a/8b/1a3a8bd8981b83792fd022d326ad2d96.jpg"),
            ("Tanjiro Kamado (Water Breathing)", "R", "Demon Slayer", "https://i.pinimg.com/736x/f9/1e/7f/f91e7fdd60ec6f716767f9ff51f36ad1.jpg"),
            ("Kyojuro Rengoku (Normal)", "R", "Demon Slayer", "https://i.pinimg.com/736x/ee/dd/94/eedd94adcae06691cace53ddf9781701.jpg"),
            ("Giyu Tomioka (Standard)", "R", "Demon Slayer", "https://i.pinimg.com/736x/42/d7/59/42d759e0e6562f5be015574258ae8159.jpg"),
            ("Shinobu Kocho (Standard)", "R", "Demon Slayer", "https://i.pinimg.com/736x/d5/1e/3e/d51e3e4331a7f4cc03cc3b7de76c8b2f.jpg"),
            ("Tengen Uzui (Standard)", "R", "Demon Slayer", "https://i.pinimg.com/736x/3f/58/a9/3f58a92b1b1b1c1075e99a7570ca76c3.jpg"),
            ("Tanjiro (Hinokami Kagura)", "SR", "Demon Slayer", "https://i.pinimg.com/736x/87/80/9a/87809af46aed3c433207f53137fc4ee3.jpg"),
            ("Zenitsu (Awakening)", "SR", "Demon Slayer", "https://i.pinimg.com/736x/5b/d3/d9/5bd3d948e18cc8bc1cfbe3cdae67317f.jpg"),
            ("Inosuke (Beast Breathing)", "SR", "Demon Slayer", "https://i.pinimg.com/736x/ef/b4/83/efb483950a49bac9d5723454066c321a.jpg"),
            ("Mitsuri Kanroji (Love Breathing)", "SR", "Demon Slayer", "https://c.tenor.com/04IFbGqrYeIAAAAC/tenor.gif"),
            ("Obanai Iguro (Serpent Breathing)", "SR", "Demon Slayer", "https://c.tenor.com/3jBPI8_vMfcAAAAC/tenor.gif"),
            ("Kyojuro Rengoku (Flame Breathing)", "SSR", "Demon Slayer", "https://c.tenor.com/L623KhWWoHIAAAAC/tenor.gif"),
            ("Giyu Tomioka (Dead Calm)", "SSR", "Demon Slayer", "https://c.tenor.com/oUYDgbXW1bEAAAAC/tenor.gif"),
            ("Shinobu Kocho (Insect Breathing)", "SSR", "Demon Slayer", "https://c.tenor.com/ows-n9TDResAAAAC/tenor.gif"),
            ("Tengen Uzui (Sound Breathing)", "SSR", "Demon Slayer", "https://c.tenor.com/btROKDfctmUAAAAd/tenor.gif"),
            ("Muichiro Tokito (Mist Breathing)", "SSR", "Demon Slayer", "https://c.tenor.com/_b0YB5iUN0UAAAAd/tenor.gif"),
            ("Tanjiro (Sun Breathing)", "UR", "Demon Slayer", "https://c.tenor.com/5mxChCC_L3AAAAAC/tenor.gif"),
            ("Nezuko (Awakened Form)", "UR", "Demon Slayer", "https://c.tenor.com/BVIwygb514EAAAAd/tenor.gif"),
            ("Kokushibo (Moon Breathing)", "UR", "Demon Slayer", "https://c.tenor.com/MsHbWIICwZYAAAAC/tenor.gif"),
            ("Akaza (Destruction Form)", "UR", "Demon Slayer", "https://c.tenor.com/VsbgTQvtLRAAAAAC/tenor.gif"),
            ("Doma (Upper Moon 2)", "UR", "Demon Slayer", "https://c.tenor.com/Q8CRRlTVKicAAAAC/tenor.gif"),
            ("Yoriichi Tsugikuni (Sun Breathing)", "LR", "Demon Slayer", "https://c.tenor.com/ZSjh96_MLnMAAAAd/tenor.gif"),
            ("Muzan Kibutsuji", "LR", "Demon Slayer", "https://c.tenor.com/WsySg5HJ1fwAAAAd/tenor.gif"),
            ("Nezuko (Demon King Form)", "LR", "Demon Slayer", "https://static.wikia.nocookie.net/badendfriends/images/5/58/Demon_Queen_Nezuko_BEF.jpg/revision/latest?cb=20240223182723"),
            ("Gyomei Himejima (Stone Breathing)", "LR", "Demon Slayer", "https://c.tenor.com/XiYJt8icLrIAAAAd/tenor.gif"),
            ("Sanemi Shinazugawa (Wind Breathing)", "LR", "Demon Slayer", "https://c.tenor.com/5AH8kCm7264AAAAd/tenor.gif"),
            ("Tanjiro (Demon Form)", "SCR", "Demon Slayer", "https://c.tenor.com/n6K0aauG0AsAAAAd/tenor.gif"),
            ("Muzan (Child Form)", "SCR", "Demon Slayer", "https://c.tenor.com/V3brG2q7N6oAAAAC/tenor.gif"),
            ("Yoriichi (Prime)", "SCR", "Demon Slayer", "https://c.tenor.com/XXyjuatCnV0AAAAd/tenor.gif"),
            ("Tamayo (Ultimate Cure)", "SCR", "Demon Slayer", "https://c.tenor.com/wt1vTr1tT5UAAAAd/tenor.gif"),
            ("Kagaya Ubuyashiki (Final Prayer)", "SCR", "Demon Slayer", "https://c.tenor.com/6W55EYgh2oMAAAAd/tenor.gif"),
            ("Hashira Ensemble", "POSTER", "Demon Slayer", "https://i.pinimg.com/736x/1b/e6/48/1be648ea2f3067dcf34b4b5bfac2f9e5.jpg"),
            ("Upper Moons Gathering", "POSTER", "Demon Slayer", "https://i.pinimg.com/736x/95/cc/52/95cc52e39bded6a1e89aa579935f98d2.jpg"),
            ("Final Battle", "POSTER", "Demon Slayer", "https://i.pinimg.com/736x/9b/6e/31/9b6e313614c825ec57bdaecc2ea9d6a3.jpg"),

            # ---------------------------------
            # --- 🔵 Blue Lock            ---
            # ---------------------------------

            # N Rarity
            ("Gurimu Igarashi", "N", "Blue Lock", "https://i.pinimg.com/736x/0c/05/53/0c05538530a0c54aa980e7215834c3b2.jpg"),
            ("Jingo Raichi", "N", "Blue Lock", "https://i.pinimg.com/736x/e2/bb/d7/e2bbd7b37969953baabe4c08092242e2.jpg"),
            ("Wataru Kuon", "N", "Blue Lock", "https://i.pinimg.com/736x/b6/45/b6/b645b69035d57ec4e87cec55ce1a640e.jpg"),

            # R Rarity
            ("Rensuke Kunigami", "R", "Blue Lock", "https://i.pinimg.com/736x/81/3c/6f/813c6f8a9117bbb19f7ab83152510a6e.jpg"),
            ("Hyoma Chigiri", "R", "Blue Lock", "https://i.pinimg.com/736x/37/89/1e/37891e3982e4c6eb2848cc745a8d1651.jpg"),
            ("Shoei Baro", "R", "Blue Lock", "https://i.pinimg.com/736x/60/a3/12/60a31210dc9a22149f5eb32f5dba6878.jpg"),

            # SR Rarity
            ("Isagi Yoichi", "SR", "Blue Lock", "https://i.pinimg.com/736x/f9/98/91/f99891d81377dffc2ff2306111b14f48.jpg"),
            ("Meguru Bachira", "SR", "Blue Lock", "https://i.pinimg.com/736x/ac/9a/35/ac9a35884c30197800e493e5ebbed509.jpg"),
            ("Seishiro Nagi", "SR", "Blue Lock", "https://i.pinimg.com/736x/46/24/88/462488ef5cf6e9878d58cb1be45ec070.jpg"),

            # SSR Rarity
            ("Rin Itoshi", "SSR", "Blue Lock", "https://i.pinimg.com/736x/55/96/b6/5596b632344f422381e4270c3fb867d4.jpg"),
            ("Jyubei Aryu", "SSR", "Blue Lock", "https://i.pinimg.com/736x/39/59/b3/3959b39ea286c61e101332cab1641d6a.jpg"),
            ("Ryusei Shido", "SSR", "Blue Lock", "https://i.pinimg.com/736x/ec/6d/d3/ec6dd3f0967471951a5a5eb806310601.jpg"),

            # UR Rarity
            ("Sae Itoshi", "UR", "Blue Lock", "https://i.pinimg.com/736x/77/7b/1e/777b1e13d38a24703c039ef928062d48.jpg"),
            ("Isagi (Metavision)", "UR", "Blue Lock", "https://i.pinimg.com/736x/06/ae/ec/06aeecbb5946e5c70fc89fe1c67d8aa5.jpg"),
            ("Nagi (Goal of the century)", "UR", "Blue Lock", "https://i.pinimg.com/736x/40/f2/76/40f2763a52da301bb14bdb2c7cb77a98.jpg"),

            # LR Rarity
            ("Michael Kaiser", "LR", "Blue Lock", "https://i.pinimg.com/736x/64/5f/66/645f66606a7ac16a37b48df55d119306.jpg"),
            ("Baro (Predator Eye)", "LR", "Blue Lock", "https://i.pinimg.com/736x/d2/fa/3b/d2fa3b16889dff807edf7e33d3f6ed9b.jpg"),

            # SCR Rarity
            ("Ego Jinpachi", "SCR", "Blue Lock", "https://i.pinimg.com/736x/ae/91/59/ae9159b15865329afb8bc090b288a2ed.jpg"),
            ("Julian Loki", "SCR", "Blue Lock", "https://i.pinimg.com/736x/c6/c9/aa/c6c9aada00e44fae10769ce5a287e6c7.jpg"),

            # DIVINE Rarity
            ("The Last Piece", "DIVINE", "Blue Lock", "https://i.pinimg.com/736x/4f/2d/13/4f2d13f625cfe4e16f8d953dcce7ada7.jpg"),

            # ---------------------------------
            # --- 🕰️ Link Click            ---
            # ---------------------------------
            
            # N Rarity
            ("Emma", "N", "Link Click", "https://i.pinimg.com/736x/36/2c/0b/362c0b123408086ba2bfa579d0b2089b.jpg"),
            ("Xu Shanshan", "N", "Link Click", "https://i.pinimg.com/736x/0b/1c/de/0b1cdec79a55a95f97aa657ccecfe35d.jpg"),
            ("Dong Yi", "N", "Link Click", "https://i.pinimg.com/736x/87/6e/f8/876ef834667bd1b2014dd007a6b996ab.jpg"),

            # R Rarity
            ("Qiao Ling", "R", "Link Click", "https://i.pinimg.com/736x/ae/c5/e3/aec5e3d252ced40ddfc8bddeacfb439b.jpg"),
            ("Liu Min", "R", "Link Click", "https://i.pinimg.com/736x/0a/36/df/0a36dfde151ee86e8bb47503b3838ec2.jpg"),

            # SR Rarity
            ("Cheng Xiaoshi", "SR", "Link Click", "https://i.pinimg.com/736x/94/91/25/949125d0dc8c41f28137fae499200335.jpg"),
            ("Lu Guang", "SR", "Link Click", "https://i.pinimg.com/736x/fe/ce/33/fece33b5044ab2b69df383b4d909fa3d.jpg"),
            ("The Trio", "SR", "Link Click", "https://i.pinimg.com/736x/0f/6d/4c/0f6d4cd1ad83ad094d34e0c23afb1b94.jpg"),

            # SSR Rarity
            ("Cheng Xiaoshi (Dive)", "SSR", "Link Click", "https://i.pinimg.com/736x/b6/dd/42/b6dd42296732d21d76b6d347757798cc.jpg"),
            ("Lu Guang ", "SSR", "Link Click", "https://i.pinimg.com/736x/17/a6/c3/17a6c3093ead6c9503ae4fd144b0f73b.jpg"),
            ("Vein", "SSR", "Link Click", "https://i.pinimg.com/736x/1c/d2/71/1cd27179781eb4065eb63132b3b9557c.jpg"),

            # UR Rarity
            ("Qiao Ling", "UR", "Link Click", "https://i.pinimg.com/736x/96/12/c2/9612c25eb1440f2097a7c925d0692206.jpg"),

            # LR Rarity
            ("The Power of the Past", "LR", "Link Click", "https://i.pinimg.com/736x/2e/f9/b9/2ef9b9d149e795e98e2b3692d285b4ab.jpg"),
            ("Rules of Time", "LR", "Link Click", "https://i.pinimg.com/736x/0d/df/a0/0ddfa00409354f84b5f15e22ea5e4fb6.jpg"),


            # ---------------------------------
            # --- 👑 Code Geass            ---
            # ---------------------------------

            # N Rarity
            ("Rivalz Cardemonde", "N", "Code Geass", "https://i.pinimg.com/736x/a8/2b/64/a82b642f973b7e66d7bb07be250dc350.jpg"),
            ("Shirley Fenette", "N", "Code Geass", "https://i.pinimg.com/736x/81/1a/71/811a7141ac1242af4890114125619383.jpg"),
            ("Milly Ashford", "N", "Code Geass", "https://i.pinimg.com/736x/36/b3/fd/36b3fd64b7bb885e2200d1d75508eeb8.jpg"),

            # R Rarity
            ("Villetta Nu", "R", "Code Geass", "https://i.pinimg.com/736x/f5/ca/7b/f5ca7b8cd436d574ba6e2ca11c0710b3.jpg"),
            ("Kaname Ohgi", "R", "Code Geass", "https://i.pinimg.com/736x/12/7c/02/127c02f18767e10344846c902d2b4516.jpg"),
            ("Diethard Ried", "R", "Code Geass", "https://i.pinimg.com/736x/1f/6b/a0/1f6ba030e2a1fe8d560b094d02351045.jpg"),

            # SR Rarity
            ("Kallen Stadtfeld", "SR", "Code Geass", "https://i.pinimg.com/736x/86/b7/bf/86b7bfd581da90162cc2354a3d7c6592.jpg"),
            ("C.C.", "SR", "Code Geass", "https://i.pinimg.com/736x/ff/11/0e/ff110e12d9ccf92eba82c993e51eb606.jpg"),
            ("Jeremiah Gottwald", "SR", "Code Geass", "https://i.pinimg.com/736x/8d/33/db/8d33db8b73991752f990668af15c6369.jpg"),

            # SSR Rarity
            ("Lelouch Lamperouge", "SSR", "Code Geass", "https://i.pinimg.com/736x/4b/74/42/4b74426441697ad90f274f907900c83e.jpg"),
            ("Suzaku Kururugi", "SSR", "Code Geass", "https://i.pinimg.com/736x/da/85/15/da85156858e6a3b694e230da70fa121b.jpg"),
            ("Cornelia li Britannia", "SSR", "Code Geass", "https://i.pinimg.com/736x/7a/f5/f0/7af5f05df34befdecef68b317e32ad33.jpg"),

            # UR Rarity
            ("Zero", "UR", "Code Geass", "https://i.pinimg.com/736x/3c/d4/53/3cd45330a51dc6c4338a088d345fd677.jpg"),
            ("Knight of Seven (Suzaku)", "UR", "Code Geass", "https://i.pinimg.com/736x/6e/6a/29/6e6a29ac8cffe261271292386b26c46c.jpg"),
            ("Euphemia li Britannia", "UR", "Code Geass", "https://i.pinimg.com/736x/fe/42/6a/fe426aa27c87f79f32a858abf73c5c94.jpg"),

            # LR Rarity
            ("Emperor Lelouch", "LR", "Code Geass", "https://i.pinimg.com/736x/cd/68/3f/cd683fd3887b3d8a90c322185f987d15.jpg"),
            ("Lancelot Albion", "LR", "Code Geass", "https://i.pinimg.com/736x/d3/74/af/d374af2738661b6758a91adee2714cad.jpg"),
            ("Guren S.E.I.T.E.N.", "LR", "Code Geass", "https://i.pinimg.com/736x/3a/bc/8e/3abc8ef2129bda266958968883cb3457.jpg"),

            # SCR Rarity
            ("Charles zi Britannia", "SCR", "Code Geass", "https://i.pinimg.com/736x/36/e1/dd/36e1dd6692e36a4e7bfb6c0891848c7a.jpg"),
            ("Marianne vi Britannia", "SCR", "Code Geass", "https://i.pinimg.com/736x/67/41/e9/6741e97a0c37b113348ad4e4f1f90b29.jpg"),
            # --- New Cards: Naruto series ---
            ("Sakura Haruno", "N", "Naruto", "https://via.placeholder.com/300x400.png?text=Sakura+Haruno"),
            ("Hinata Hyuga", "N", "Naruto", "https://via.placeholder.com/300x400.png?text=Hinata+Hyuga"),
            ("Shikamaru Nara", "R", "Naruto", "https://via.placeholder.com/300x400.png?text=Shikamaru+Nara"),
            ("Rock Lee", "R", "Naruto", "https://via.placeholder.com/300x400.png?text=Rock+Lee"),
            ("Boruto Uzumaki", "R", "Naruto", "https://via.placeholder.com/300x400.png?text=Boruto+Uzumaki"),
            ("Sarada Uchiha", "R", "Naruto", "https://via.placeholder.com/300x400.png?text=Sarada+Uchiha"),
            ("Kakashi Hatake", "SR", "Naruto", "https://via.placeholder.com/300x400.png?text=Kakashi+Hatake"),
            ("Itachi Uchiha", "SSR", "Naruto", "https://via.placeholder.com/300x400.png?text=Itachi+Uchiha"),
            ("Tsunade", "SR", "Naruto", "https://via.placeholder.com/300x400.png?text=Tsunade"),
            ("Jiraiya", "SR", "Naruto", "https://via.placeholder.com/300x400.png?text=Jiraiya"),
            ("Naruto Uzumaki", "UR", "Naruto", "https://via.placeholder.com/300x400.png?text=Naruto+Uzumaki"),
            ("Sasuke Uchiha", "UR", "Naruto", "https://via.placeholder.com/300x400.png?text=Sasuke+Uchiha"),
            ("Obito Uchiha", "LR", "Naruto", "https://via.placeholder.com/300x400.png?text=Obito+Uchiha"),
            ("Madara Uchiha", "UR", "Naruto", "https://via.placeholder.com/300x400.png?text=Madara+Uchiha"),
            ("Kaguya Otsutsuki", "SCR", "Naruto", "https://via.placeholder.com/300x400.png?text=Kaguya+Otsutsuki"),
            # --- New Cards: My Hero Academia series ---
            ("Izuku Midoriya", "SR", "My Hero Academia", "https://via.placeholder.com/300x400.png?text=Izuku+Midoriya"),
            ("Katsuki Bakugo", "SR", "My Hero Academia", "https://via.placeholder.com/300x400.png?text=Katsuki+Bakugo"),
            ("Shoto Todoroki", "SR", "My Hero Academia", "https://via.placeholder.com/300x400.png?text=Shoto+Todoroki"),
            ("Ochaco Uraraka", "R", "My Hero Academia", "https://via.placeholder.com/300x400.png?text=Ochaco+Uraraka"),
            ("Tsuyu Asui", "R", "My Hero Academia", "https://via.placeholder.com/300x400.png?text=Tsuyu+Asui"),
            ("Momo Yaoyorozu", "R", "My Hero Academia", "https://via.placeholder.com/300x400.png?text=Momo+Yaoyorozu"),
            ("Endeavor", "SSR", "My Hero Academia", "https://via.placeholder.com/300x400.png?text=Endeavor"),
            ("Tomura Shigaraki", "UR", "My Hero Academia", "https://via.placeholder.com/300x400.png?text=Tomura+Shigaraki"),
            ("All Might", "UR", "My Hero Academia", "https://via.placeholder.com/300x400.png?text=All+Might"),
            ("All For One", "LR", "My Hero Academia", "https://via.placeholder.com/300x400.png?text=All+For+One"),
            # --- New Cards: Hunter x Hunter series ---
            ("Gon Freecss", "SR", "Hunter x Hunter", "https://via.placeholder.com/300x400.png?text=Gon+Freecss"),
            ("Killua Zoldyck", "SR", "Hunter x Hunter", "https://via.placeholder.com/300x400.png?text=Killua+Zoldyck"),
            ("Kurapika", "R", "Hunter x Hunter", "https://via.placeholder.com/300x400.png?text=Kurapika"),
            ("Leorio Paradinight", "R", "Hunter x Hunter", "https://via.placeholder.com/300x400.png?text=Leorio+Paradinight"),
            ("Hisoka Morow", "SSR", "Hunter x Hunter", "https://via.placeholder.com/300x400.png?text=Hisoka+Morow"),
            ("Chrollo Lucilfer", "UR", "Hunter x Hunter", "https://via.placeholder.com/300x400.png?text=Chrollo+Lucilfer"),
            ("Meruem", "LR", "Hunter x Hunter", "https://via.placeholder.com/300x400.png?text=Meruem"),
            ("Isaac Netero", "UR", "Hunter x Hunter", "https://via.placeholder.com/300x400.png?text=Isaac+Netero"),
            ("Biscuit Krueger", "R", "Hunter x Hunter", "https://via.placeholder.com/300x400.png?text=Biscuit+Krueger"),
            ("Illumi Zoldyck", "SR", "Hunter x Hunter", "https://via.placeholder.com/300x400.png?text=Illumi+Zoldyck"),

            # --- Seasonal Variants ---
            ("Goku (Halloween)", "SSR", "Dragon Ball", "https://via.placeholder.com/300x400.png?text=Goku+Halloween"),
            ("Goku (Christmas)", "SSR", "Dragon Ball", "https://via.placeholder.com/300x400.png?text=Goku+Christmas"),
            ("Naruto (Christmas)", "SSR", "Naruto", "https://via.placeholder.com/300x400.png?text=Naruto+Christmas"),
            ("Naruto (Valentin)", "SR", "Naruto", "https://via.placeholder.com/300x400.png?text=Naruto+Valentine"),
            ("Sasuke (Halloween)", "UR", "Naruto", "https://via.placeholder.com/300x400.png?text=Sasuke+Halloween"),
            ("Luffy (Halloween)", "UR", "One Piece", "https://via.placeholder.com/300x400.png?text=Luffy+Halloween"),
            ("Ainz Ooal Gown (Halloween)", "UR", "Overlord", "https://via.placeholder.com/300x400.png?text=Ainz+Halloween"),
            ("Gojo (Christmas)", "UR", "Jujutsu Kaisen", "https://via.placeholder.com/300x400.png?text=Gojo+Christmas"),
            ("Yuta Okkotsu (Valentine)", "SR", "Jujutsu Kaisen", "https://via.placeholder.com/300x400.png?text=Yuta+Valentine"),
            ("Gon Freecss (Christmas)", "SR", "Hunter x Hunter", "https://via.placeholder.com/300x400.png?text=Gon+Christmas"),
            ("Tanjiro Kamado (Valentine)", "SR", "Demon Slayer", "https://via.placeholder.com/300x400.png?text=Tanjiro+Valentine"),
            ("Levi Ackerman (Christmas)", "LR", "SNK", "https://via.placeholder.com/300x400.png?text=Levi+Christmas"),

            # Variantes saisonnières supplémentaires
            ("Vegeta (Christmas)", "SSR", "Dragon Ball", "https://via.placeholder.com/300x400.png?text=Vegeta+Christmas"),
            ("Satoru Gojo (Halloween)", "UR", "Jujutsu Kaisen", "https://via.placeholder.com/300x400.png?text=Gojo+Halloween"),
            ("Killua Zoldyck (Halloween)", "SSR", "Hunter x Hunter", "https://via.placeholder.com/300x400.png?text=Killua+Halloween"),
            ("Naruto Uzumaki (Halloween)", "UR", "Naruto", "https://via.placeholder.com/300x400.png?text=Naruto+Halloween"),
            ("Tanjiro Kamado (Halloween)", "UR", "Demon Slayer", "https://via.placeholder.com/300x400.png?text=Tanjiro+Halloween"),
            ("Luffy (Christmas)", "UR", "One Piece", "https://via.placeholder.com/300x400.png?text=Luffy+Christmas"),
            ("Gon Freecss (Halloween)", "SR", "Hunter x Hunter", "https://via.placeholder.com/300x400.png?text=Gon+Halloween"),
            ("Levi Ackerman (Halloween)", "UR", "SNK", "https://via.placeholder.com/300x400.png?text=Levi+Halloween"),
            ("Shoto Todoroki (Valentine)", "SR", "My Hero Academia", "https://via.placeholder.com/300x400.png?text=Todoroki+Valentine"),
            ("Ochaco Uraraka (Halloween)", "R", "My Hero Academia", "https://via.placeholder.com/300x400.png?text=Ochaco+Halloween"),

        ]
        self.gacha_cur.executemany('''INSERT OR IGNORE INTO characters (name, rarity, series, image_url)
                                   VALUES (?, ?, ?, ?)''', default_chars)
        self.gachaeco_db.commit()

    def generate_unique_id(self):
        chars = string.ascii_uppercase + string.digits
        while True:
            card_id = ''.join(random.choices(chars, k=5))
            self.gacha_cur.execute("SELECT 1 FROM user_inventory WHERE card_id = ?", (card_id,))
            if not self.gacha_cur.fetchone():
                return card_id

    # NOUVEAU : Méthode pour obtenir les buffs actifs d'un utilisateur
    def get_active_buffs(self, user_id, buff_type):
        now = datetime.now()
        self.gacha_cur.execute("DELETE FROM active_buffs WHERE expires_at < ?", (now,))
        self.gachaeco_db.commit()
        
        self.gacha_cur.execute("SELECT value FROM active_buffs WHERE user_id = ? AND buff_type = ?", (user_id, buff_type))
        return self.gacha_cur.fetchall()

    # MODIFIÉ : roll() est gratuit et donne des pièces
    @commands.command()
    async def roll(self, ctx):
        """Lance un roll et propose plusieurs cartes au choix."""
        # --- 1. Logique de Cooldown ---
        COOLDOWN_SECONDS = 3
        user_id = ctx.author.id

        # S'assurer que le user a une entrée dans cooldowns
        self.gacha_cur.execute('INSERT OR IGNORE INTO cooldowns (user_id) VALUES (?)', (user_id,))
        self.gachaeco_db.commit()
        last_roll_data = self.get_last_roll(user_id)
        if last_roll_data:
            elapsed = (datetime.now() - last_roll_data).total_seconds()
            if elapsed < COOLDOWN_SECONDS:
                await ctx.send(f"⏳ Attendez encore {COOLDOWN_SECONDS - elapsed:.1f} secondes !")
                return

        # --- 2. Vérification du Roll Forcé (Admin) ---
        self.gacha_cur.execute("SELECT rarity FROM forced_rolls WHERE user_id = ?", (user_id,))
        forced_roll_data = self.gacha_cur.fetchone()
        forced_rarity = None
        if forced_roll_data:
            forced_rarity = forced_roll_data[0]
            await ctx.send(f"✨ Un roll de rareté **{forced_rarity}** a été forcé par un administrateur ! ✨")
            self.gacha_cur.execute("DELETE FROM forced_rolls WHERE user_id = ?", (user_id,))
            self.gachaeco_db.commit()

        # --- 3. Vérification du Double Roll (Boutique) ---
        double_roll_buffs = self.get_active_buffs(user_id, 'DOUBLE_ROLL')
        num_rolls = 1 + len(double_roll_buffs)
        if num_rolls > 1:
            await ctx.send("✨ Votre ticket Double Roll est activé ! Vous obtenez deux cartes ! ✨")
            self.gacha_cur.execute("DELETE FROM active_buffs WHERE buff_id = (SELECT buff_id FROM active_buffs WHERE user_id = ? AND buff_type = 'DOUBLE_ROLL' LIMIT 1)", (user_id,))
            self.gachaeco_db.commit()

        # --- 4. Mise à jour de la mission "Faire X rolls" ---
        await self._update_mission_progress(user_id, 'ROLL', num_rolls)

        # --- 5. Pour chaque roll, proposer plusieurs choix ---
        for roll_index in range(num_rolls):
            choice_cards = []
            # Si un roll forcé est présent et qu'il s'agit du premier tour, inclure une carte de cette rareté
            if forced_rarity and roll_index == 0:
                char = self.get_random_character(forced_rarity)
                if char:
                    border_id = self.maybe_assign_border(user_id)
                    choice_cards.append(self.build_card_payload(char, border_id=border_id, include_preview=True))
            # Générer des cartes aléatoires jusqu'à en avoir 4
            while len(choice_cards) < 4:
                # Déterminer la rareté via pity et buffs
                pity_count, _ = self.get_pity_info(user_id)
                luck_buffs = self.get_active_buffs(user_id, 'LUCK_BOOST')
                total_luck_boost = sum(buff[0] for buff in luck_buffs)
                rarity_candidate = self.determine_rarity(pity_count, total_luck_boost)
                char = self.get_random_character(rarity_candidate)
                if char:
                    border_id = self.maybe_assign_border(user_id)
                    choice_cards.append(self.build_card_payload(char, border_id=border_id, include_preview=True))
            # Mélanger l'ordre des choix pour ne pas favoriser la première position
            random.shuffle(choice_cards)
            # Générer l'image composite
            img_path = await self.generate_drop_image(choice_cards)
            file = discord.File(img_path, filename="choices.png")
            # Construire la description listant les choix
            rarity_emojis = {'MYTHIC':'🎇','DIVINE':'♾️','SCR':'💎','POSTER':'🖼️','LR':'🔥','UR':'✨','SSR':'🌟','SR':'🔷','R':'🔹','N':'⚪'}
            description_lines = []
            for idx, card in enumerate(choice_cards):
                rarity = card["rarity"]
                preview = card.get("print_preview") or card.get("print_number")
                if preview == "X":
                    print_note = " · Impression finale"
                elif preview:
                    print_note = f" · Impression n°{preview}"
                else:
                    print_note = ""
                description_lines.append(
                    f"**{idx+1}.** {rarity_emojis.get(rarity,'❓')} **{card['name']}** ({rarity}) – {card['series']}{print_note}"
                )
            # Choisir la couleur de l'embed selon la meilleure rareté parmi les choix
            rarity_order_list = ["N", "R", "SR", "SSR", "UR", "LR", "SCR", "POSTER", "DIVINE", "MYTHIC"]
            rarity_index = {r: i for i, r in enumerate(rarity_order_list)}
            highest_card = max(choice_cards, key=lambda c: rarity_index.get(c["rarity"], 0))
            embed_color = self.rarity_colors.get(highest_card["rarity"], 0x7289DA)
            # Créer l'embed
            embed = discord.Embed(
                title=f"🎲 Choisissez votre carte ({roll_index+1}/{num_rolls})",
                description="\n".join(description_lines),
                color=embed_color
            )
            embed.set_image(url="attachment://choices.png")
            # Ajouter l'auteur avec avatar si possible
            avatar_url = None
            try:
                avatar_url = ctx.author.display_avatar.url
            except Exception:
                avatar_url = getattr(ctx.author.avatar, 'url', None)
            if avatar_url:
                embed.set_author(name=ctx.author.display_name, icon_url=avatar_url)
            else:
                embed.set_author(name=ctx.author.display_name)
            # Créer la vue
            view = self.RollChoiceView(self, ctx, choice_cards)
            message = await ctx.send(embed=embed, file=file, view=view)
            view.message = message
            # Attendre la sélection ou le timeout
            await view.wait()
            # Supprimer l'image temporaire
            try:
                import os
                os.remove(img_path)
            except Exception:
                pass
            # Petite pause pour éviter un envoi trop rapide dans le cas du double roll
            if num_rolls > 1 and roll_index < num_rolls - 1:
                await asyncio.sleep(1)

        # --- 6. Mise à jour du cooldown ---
        self.set_last_roll(user_id)

    # NOUVEAU : Commande multiroll gratuite avec cooldown
    @commands.command()
    async def multiroll(self, ctx, amount: int = 10):
        MULTIROLL_COOLDOWN_MINUTES = 30
        user_id = ctx.author.id

        if amount != 10:
            await ctx.send("Le multiroll est fixé à 10 cartes pour le moment.")
            return

        # Vérification du cooldown spécifique au multiroll
        last_multi_data = self.get_last_multiroll(user_id)
        if last_multi_data:
            elapsed = (datetime.now() - last_multi_data).total_seconds()
            if elapsed < MULTIROLL_COOLDOWN_MINUTES * 60:
                remaining = (MULTIROLL_COOLDOWN_MINUTES * 60 - elapsed) / 60
                await ctx.send(f"⏳ Le multiroll est en cooldown. Attendez encore {remaining:.1f} minutes.")
                return

        await ctx.send(f"🌀 Lancement du multiroll gratuit de {amount} cartes... Bonne chance !")
        
        obtained_cards = []
        total_coins_won = 0
        for _ in range(amount):
            pity_count, boost_points = self.get_pity_info(user_id)
            luck_buffs = self.get_active_buffs(user_id, 'LUCK_BOOST')
            total_luck_boost = sum(buff[0] for buff in luck_buffs)

            # La méthode determine_rarity n'attend que deux paramètres : pity_count et luck_boost_percent
            rarity = self.determine_rarity(pity_count, total_luck_boost)
            character = self.get_random_character(rarity)
            
            if character:
                card_id = self.generate_unique_id()
                border_id = self.maybe_assign_border(user_id)
                assigned_print = self.add_to_inventory(user_id, character[0], card_id, border_id=border_id)
                self.update_pity(user_id, rarity)

                coins_won = 0
                if rarity == "DIVINE": coins_won = 5000
                elif rarity in ["SCR", "POSTER"]: coins_won = random.randint(50, 100)
                elif rarity in ["UR", "LR"]: coins_won = random.randint(25, 50)
                elif rarity in ["SR", "SSR"]: coins_won = random.randint(10, 25)
                else: coins_won = random.randint(1, 5)
                total_coins_won += coins_won

                obtained_cards.append((character, card_id, coins_won, assigned_print, border_id))

        self.update_balance(user_id, total_coins_won)
        self.set_last_multiroll(user_id) # Mettre à jour le cooldown du multiroll

        rarity_emojis = {'DIVINE':'♾️','SCR':'💎',"POSTER":'🖼️','LR':'🔥','UR':'✨','SSR':'🌟','SR':'🔷','R':'🔹','N':'⚪'}
        description_lines = []
        for entry in obtained_cards:
            # Un résultat d'obtention contient : (character, card_id, coins, print_number, border_id)
            char, card_id, _, pn, border_id = entry
            emoji = rarity_emojis.get(char[2], '❓')
            parts = [f"{emoji} **{char[1]}** ({char[2]})"]
            # Ajouter le numéro de print s'il est défini
            if pn:
                pn_str = f"No. {pn}" if pn != 'X' else "No. X"
                parts.append(pn_str)
            # Ajouter la mention de la bordure si elle existe
            if border_id:
                parts.append(f"Cadre : {border_id}")
            parts.append(f"ID : `{card_id}`")
            description_lines.append(" | ".join(parts))

        # Déterminer la meilleure rareté obtenue pour styliser l'embed
        rarity_order_list = ["N", "R", "SR", "SSR", "UR", "LR", "SCR", "POSTER", "DIVINE", "MYTHIC"]
        rarity_index = {r: i for i, r in enumerate(rarity_order_list)}
        if obtained_cards:
            # Sélectionner la carte ayant la rareté la plus élevée parmi les obtentions
            highest_entry = max(obtained_cards, key=lambda x: rarity_index.get(x[0][2], 0))
            top_char, top_card_id, _, _, _ = highest_entry
            top_rarity = top_char[2]
            top_image = top_char[4]
            embed_color = self.rarity_colors.get(top_rarity, 0x7289DA)
        else:
            top_image = None
            embed_color = 0x7289DA
        embed = discord.Embed(
            title=f"🎉 Résultats du Multiroll de {ctx.author.display_name}",
            description="\n".join(description_lines) or "Aucune carte obtenue.",
            color=embed_color
        )
        # Ajouter l'auteur avec l'avatar de l'utilisateur si disponible
        avatar_url = None
        try:
            avatar_url = ctx.author.display_avatar.url
        except Exception:
            avatar_url = getattr(ctx.author.avatar, 'url', None)
        if avatar_url:
            embed.set_author(name=ctx.author.display_name, icon_url=avatar_url)
        else:
            embed.set_author(name=ctx.author.display_name)
        # Utiliser l'image de la meilleure carte comme miniature
        if top_image:
            embed.set_thumbnail(url=top_image)
        embed.set_footer(text=f"Total de pièces gagnées : {total_coins_won} 🪙")
        await ctx.send(embed=embed)

    # ======== Commande : convert ========
    @commands.command(name="convert")
    async def convert_duplicates(self, ctx):
        """Convertit les doublons de votre collection en fragments (10 fragments par carte)."""
        user_id = ctx.author.id
        # Récupération de l'inventaire
        self.gacha_cur.execute('SELECT card_id, character_id FROM user_inventory WHERE user_id = ?', (user_id,))
        inventory = self.gacha_cur.fetchall()
        if not inventory:
            await ctx.send("📭 Vous n'avez aucune carte à convertir.")
            return
        # Comptage des cartes par personnage
        char_map = {}
        for card_id, char_id in inventory:
            char_map.setdefault(char_id, []).append(card_id)
        total_converted = 0
        for char_id, cards in char_map.items():
            if len(cards) > 1:
                # Garder un exemplaire et convertir le reste
                for cid in cards[1:]:
                    self.gacha_cur.execute('DELETE FROM user_inventory WHERE card_id = ?', (cid,))
                    total_converted += 1
        if total_converted == 0:
            await ctx.send("ℹ️ Aucun doublon à convertir !")
            return
        fragments_earned = total_converted * 10
        self.add_fragments(user_id, fragments_earned)
        embed = discord.Embed(
            title="♻️ Conversion réussie",
            description=(
                f"Vous avez converti **{total_converted}** carte(s) en **{fragments_earned} fragments**.\n"
                f"Fragments totaux : **{self.get_fragments(user_id)}**"
            ),
            color=0x2ECC71
        )
        embed.set_footer(text="Utilisez vos fragments pour des fusions ou d'autres améliorations !")
        self.gachaeco_db.commit()
        await ctx.send(embed=embed)

    # ======== Commande : fuse ========
    @commands.command(name="fuse")
    async def fuse_cards(self, ctx, card_id1: str, card_id2: str, card_id3: str):
        """Fusionne trois cartes de même rareté pour en obtenir une de rareté supérieure."""
        user_id = ctx.author.id
        card_ids = [card_id1.upper(), card_id2.upper(), card_id3.upper()]
        if len(set(card_ids)) != 3:
            await ctx.send("⚠️ Veuillez fournir trois IDs de cartes distincts.")
            return
        card_infos = []
        for cid in card_ids:
            self.gacha_cur.execute('''SELECT ui.card_id, c.rarity, c.id FROM user_inventory ui JOIN characters c ON ui.character_id = c.id WHERE ui.user_id = ? AND ui.card_id = ?''', (user_id, cid))
            data = self.gacha_cur.fetchone()
            if not data:
                await ctx.send(f"❌ Vous ne possédez pas la carte `{cid}`.")
                return
            card_infos.append(data)
        rarities = {info[1] for info in card_infos}
        if len(rarities) != 1:
            await ctx.send("⚠️ Les trois cartes doivent être de la même rareté.")
            return
        current = rarities.pop()
        rarity_order = ['N','R','SR','SSR','UR','LR','SCR','POSTER','DIVINE','MYTHIC']
        if current not in rarity_order or current == 'MYTHIC':
            await ctx.send("🚫 Impossible de fusionner cette rareté.")
            return
        next_rarity = rarity_order[rarity_order.index(current) + 1]
        # Supprimer les cartes
        for cid in card_ids:
            self.gacha_cur.execute('DELETE FROM user_inventory WHERE user_id = ? AND card_id = ?', (user_id, cid))
        new_character = self.get_random_character(next_rarity)
        if not new_character:
            await ctx.send("😕 Aucune carte disponible pour cette rareté.")
            return
        new_card_id = self.generate_unique_id()
        self.add_to_inventory(user_id, new_character[0], new_card_id)
        rarity_emojis = {'MYTHIC':'🎇','DIVINE':'♾️','SCR':'💎','POSTER':'🖼️','LR':'🔥','UR':'✨','SSR':'🌟','SR':'🔷','R':'🔹','N':'⚪'}
        embed = discord.Embed(
            title="🔀 Fusion de cartes",
            description=(
                f"Les cartes `{card_id1}`, `{card_id2}` et `{card_id3}` ont fusionné !\n"
                f"Nouvelle carte : {rarity_emojis.get(next_rarity,'❓')} **{new_character[1]}** ({next_rarity})\n"
                f"ID : `{new_card_id}`"
            ),
            color=self.rarity_colors.get(next_rarity, 0xFFFFFF)
        )
        embed.set_image(url=new_character[4])
        embed.set_footer(text="Les cartes fusionnées ont été consommées.")
        self.gachaeco_db.commit()
        await ctx.send(embed=embed)

    # ======== Commande : scratch ========
    @commands.command(name="scratch")
    async def scratch_gacha(self, ctx):
        """Effectue un tirage suivi d'un bonus scratch aléatoire en fragments ou en pièces."""
        COOLDOWN_MINUTES = 5
        user_id = ctx.author.id
        self.gacha_cur.execute('INSERT OR IGNORE INTO cooldowns (user_id) VALUES (?)', (user_id,))
        self.gachaeco_db.commit()
        self.gacha_cur.execute('SELECT last_attack FROM cooldowns WHERE user_id = ?', (user_id,))
        row = self.gacha_cur.fetchone()
        last_time = datetime.fromisoformat(row[0]) if row and row[0] else None
        if last_time and (datetime.now() - last_time).total_seconds() < COOLDOWN_MINUTES * 60:
            remaining = ((COOLDOWN_MINUTES * 60 - (datetime.now() - last_time).total_seconds()) / 60)
            await ctx.send(f"⏳ Veuillez patienter encore {remaining:.1f} minute(s) avant de réutiliser cette commande.")
            return
        # Tirage classique
        pity_count, boost_points = self.get_pity_info(user_id)
        luck_buffs = self.get_active_buffs(user_id, 'LUCK_BOOST')
        total_luck_boost = sum(buff[0] for buff in luck_buffs)
        rarity = self.determine_rarity(pity_count, total_luck_boost)
        character = self.get_random_character(rarity)
        if not character:
            await ctx.send("Aucun personnage disponible pour ce tirage.")
            return
        card_id = self.generate_unique_id()
        self.add_to_inventory(user_id, character[0], card_id)
        self.update_pity(user_id, rarity)
        coins = 0
        if rarity == 'MYTHIC': coins = 10000
        elif rarity == "DIVINE": coins = 5000
        elif rarity in ["SCR","POSTER"]: coins = random.randint(50,100)
        elif rarity in ["UR","LR"]: coins = random.randint(25,50)
        elif rarity in ["SR","SSR"]: coins = random.randint(10,25)
        else: coins = random.randint(1,5)
        self.update_balance(user_id, coins)
        bonus_type = random.choice(['fragments','coins'])
        if bonus_type == 'fragments':
            bonus_amount = random.randint(5,20)
            self.add_fragments(user_id, bonus_amount)
            bonus_text = f"🎉 Bonus scratch : **{bonus_amount} fragments**"
        else:
            bonus_amount = random.randint(10,100)
            self.update_balance(user_id, bonus_amount)
            bonus_text = f"🎉 Bonus scratch : **{bonus_amount} pièces**"
        now_iso = datetime.now().isoformat()
        self.gacha_cur.execute('UPDATE cooldowns SET last_attack = ? WHERE user_id = ?', (now_iso, user_id))
        self.gachaeco_db.commit()
        rarity_emojis = {'MYTHIC':'🎇','DIVINE':'♾️','SCR':'💎','POSTER':'🖼️','LR':'🔥','UR':'✨','SSR':'🌟','SR':'🔷','R':'🔹','N':'⚪'}
        embed = discord.Embed(
            title=f"🎰 Tirage Scratch pour {ctx.author.display_name}",
            description=(
                f"{rarity_emojis.get(rarity,'❓')} **{character[1]}** ({rarity})\n"
                f"ID : `{card_id}`\n"
                f"Pièces remportées : {coins} 🪙\n\n"
                f"{bonus_text}"
            ),
            color=0x9B59B6
        )
        embed.set_image(url=character[4])
        await ctx.send(embed=embed)

    # ======== Commande : sugoroku ========
    @commands.command(name="sugoroku")
    async def sugoroku(self, ctx):
        """Effectue un tirage et fait progresser l'utilisateur sur un plateau Sugoroku. Bonus toutes les 10 cases."""
        user_id = ctx.author.id
        pity_count, boost_points = self.get_pity_info(user_id)
        luck_buffs = self.get_active_buffs(user_id, 'LUCK_BOOST')
        total_luck_boost = sum(buff[0] for buff in luck_buffs)
        rarity = self.determine_rarity(pity_count, total_luck_boost)
        character = self.get_random_character(rarity)
        if not character:
            await ctx.send("Aucun personnage disponible pour ce tirage.")
            return
        card_id = self.generate_unique_id()
        self.add_to_inventory(user_id, character[0], card_id)
        self.update_pity(user_id, rarity)
        coins = 0
        if rarity == 'MYTHIC': coins = 10000
        elif rarity == "DIVINE": coins = 5000
        elif rarity in ["SCR","POSTER"]: coins = random.randint(50,100)
        elif rarity in ["UR","LR"]: coins = random.randint(25,50)
        elif rarity in ["SR","SSR"]: coins = random.randint(10,25)
        else: coins = random.randint(1,5)
        self.update_balance(user_id, coins)
        completed, pos, thresh = self.advance_sugoroku(user_id, 1, 10)
        bonus_msg = ""
        if completed:
            bonus_frag = random.randint(20,50)
            bonus_coins = random.randint(100,300)
            self.add_fragments(user_id, bonus_frag)
            self.update_balance(user_id, bonus_coins)
            bonus_msg = f"\n🎁 Vous avez complété le plateau et recevez **{bonus_frag} fragments** et **{bonus_coins} pièces** !"
        progress_bar = ''.join(['🟩' if i < pos else '⬜' for i in range(thresh)])
        rarity_emojis = {'MYTHIC':'🎇','DIVINE':'♾️','SCR':'💎','POSTER':'🖼️','LR':'🔥','UR':'✨','SSR':'🌟','SR':'🔷','R':'🔹','N':'⚪'}
        # Choisir la couleur selon la rareté obtenue
        sug_color = self.rarity_colors.get(rarity, 0xE74C3C)
        embed = discord.Embed(
            title=f"🎲 Sugoroku pour {ctx.author.display_name}",
            description=(
                f"{rarity_emojis.get(rarity,'❓')} **{character[1]}** ({rarity})\n"
                f"ID : `{card_id}`\n"
                f"Pièces gagnées : {coins} 🪙\n\n"
                f"Progression : {progress_bar} ({pos}/{thresh})"
                f"{bonus_msg}"
            ),
            color=sug_color
        )
        # Ajouter l'auteur et la miniature
        avatar_url = None
        try:
            avatar_url = ctx.author.display_avatar.url
        except Exception:
            avatar_url = getattr(ctx.author.avatar, 'url', None)
        if avatar_url:
            embed.set_author(name=ctx.author.display_name, icon_url=avatar_url)
        else:
            embed.set_author(name=ctx.author.display_name)
        embed.set_thumbnail(url=character[4])
        await ctx.send(embed=embed)

    # ======== Commande : package ========
    @commands.command(name="package")
    async def package_gacha(self, ctx):
        """
        Gacha de type package : chaque utilisateur dispose d'un petit pool de cartes (SR ou mieux) avec un
        cooldown important. Le paquet est limité à 5 cartes pour limiter l'abus et les récompenses ont été
        réduites. Un nouveau pool est généré lorsque le précédent est épuisé. Après avoir tiré, un cooldown
        s'applique pour empêcher des tirages répétés.
        """
        user_id = ctx.author.id
        # Vérification du cooldown package (12 heures par défaut)
        # Augmentation du cooldown à 24h pour limiter davantage l'usage
        COOLDOWN_HOURS = 24
        last_pkg = self.get_last_package(user_id)
        if last_pkg:
            elapsed = (datetime.now() - last_pkg).total_seconds()
            if elapsed < COOLDOWN_HOURS * 3600:
                remaining = (COOLDOWN_HOURS * 3600 - elapsed) / 60
                await ctx.send(f"⏳ Vous devrez attendre encore {remaining:.1f} minutes avant d'ouvrir un autre package.")
                return
        # Déterminer la taille du pool (5 cartes)
        pool_size = 5
        pool = self.get_package_pool(user_id)
        # Si le pool est inexistant ou vide, en créer un nouveau
        if not pool:
            # Sélectionner uniquement les cartes SR et mieux
            self.gacha_cur.execute('SELECT id FROM characters WHERE rarity IN ("SR","SSR","UR","LR","SCR","POSTER","DIVINE","MYTHIC")')
            all_ids = [str(row[0]) for row in self.gacha_cur.fetchall()]
            if len(all_ids) < pool_size:
                await ctx.send("Pas assez de cartes disponibles pour générer un pool.")
                return
            pool = random.sample(all_ids, pool_size)
            self.set_package_pool(user_id, pool)
        # Tirer la première carte du pool
        char_id = pool.pop(0)
        self.set_package_pool(user_id, pool)
        # Récupérer les informations du personnage
        self.gacha_cur.execute('SELECT id, name, rarity, series, image_url FROM characters WHERE id = ?', (char_id,))
        character = self.gacha_cur.fetchone()
        if not character:
            await ctx.send("Erreur lors du tirage.")
            return
        # Attribuer la carte à l'utilisateur
        card_id = self.generate_unique_id()
        self.add_to_inventory(user_id, character[0], card_id)
        rarity = character[2]
        # Calcul des récompenses en pièces (nerf)
        if rarity == 'MYTHIC':
            coins = 8000
        elif rarity == "DIVINE":
            coins = 3000
        elif rarity in ["SCR", "POSTER"]:
            coins = random.randint(30, 70)
        elif rarity in ["UR", "LR"]:
            coins = random.randint(15, 30)
        elif rarity in ["SR", "SSR"]:
            coins = random.randint(5, 20)
        else:
            coins = random.randint(1, 5)
        self.update_balance(user_id, coins)
        # Déterminer le nombre restant dans le pool
        remaining = len(pool)
        reset_msg = ""
        if remaining == 0:
            reset_msg = "\n🔄 Votre pool est maintenant vide. Un nouveau pool sera généré lors du prochain tirage."
        # Déterminer la couleur en fonction de la rareté pour le visuel
        card_color = self.rarity_colors.get(rarity, 0x1ABC9C)
        # Créer l'embed
        rarity_emojis = {'MYTHIC': '🎇', 'DIVINE': '♾️', 'SCR': '💎', 'POSTER': '🖼️', 'LR': '🔥', 'UR': '✨', 'SSR': '🌟', 'SR': '🔷', 'R': '🔹', 'N': '⚪'}
        embed = discord.Embed(
            title="🎁 Package Gacha",
            description=(
                f"{rarity_emojis.get(rarity, '❓')} **{character[1]}** ({rarity})\n"
                f"ID : `{card_id}`\n"
                f"Pièces gagnées : {coins} 🪙\n"
                f"Cartes restantes dans le pool : {remaining}/{pool_size}"
                f"{reset_msg}"
            ),
            color=card_color
        )
        # Utiliser l'image de la carte comme miniature
        embed.set_image(url=character[4])
        # Pied de page avec l'heure
        embed.set_footer(text=f"Cooldown du package : {COOLDOWN_HOURS}h")
        # Envoyer l'embed
        await ctx.send(embed=embed)
        # Mettre à jour le cooldown du package
        self.set_last_package(user_id)

    # ======== Commande : drop ========
    # Commande de drop réservée à des événements spéciaux
    @commands.command(name="devdrop")
    @commands.guild_only()
    @gacha_admin_only()
    async def drop_cards(self, ctx, amount: int = 3):
        """
        Fait apparaître un ensemble de cartes que les joueurs peuvent réclamer. Les cartes non réclamées
        disparaîtront après 2 minutes. Vous pouvez spécifier entre 1 et 5 cartes.
        """
        # Limiter le nombre de cartes
        amount = max(1, min(amount, 5))
        drop_cards = []
        for _ in range(amount):
            # Choisir une rareté aléatoire basée sur les taux de base
            total_prob = sum(self.base_rates.values())
            r = random.uniform(0, total_prob)
            cumulative = 0
            chosen_rarity = "N"
            for rar, prob in self.base_rates.items():
                cumulative += prob
                if r <= cumulative:
                    chosen_rarity = rar
                    break
            # Sélectionner un personnage de cette rareté
            char = self.get_random_character(chosen_rarity)
            if char:
                drop_cards.append(self.build_card_payload(char, include_preview=True))
        if not drop_cards:
            await ctx.send("Aucune carte disponible pour ce drop.")
            return
        # Générer l'image de drop
        img_path = await self.generate_drop_image(drop_cards)
        file = discord.File(img_path, filename="drop.png")
        embed = discord.Embed(
            title="📦 Drop de cartes !",
            description="Ces cartes s'autodétruiront dans 2 minutes.\nCliquez sur un bouton pour réclamer votre carte préférée !",
            color=0xE67E22
        )
        embed.set_image(url="attachment://drop.png")
        # Ajouter l'auteur
        avatar_url = None
        try:
            avatar_url = ctx.author.display_avatar.url
        except Exception:
            avatar_url = getattr(ctx.author.avatar, 'url', None)
        if avatar_url:
            embed.set_author(name=ctx.author.display_name, icon_url=avatar_url)
        else:
            embed.set_author(name=ctx.author.display_name)
        # Créer la vue
        view = self.DropCardView(self, ctx, drop_cards)
        message = await ctx.send(embed=embed, file=file, view=view)
        view.message = message
        await view.wait()
        # Supprimer l'image temporaire
        try:
            import os
            os.remove(img_path)
        except Exception:
            pass

    # ======== Commande : lootbox ========
    @commands.command(name="lootbox")
    async def open_lootbox(self, ctx):
        """
        Ouvre une loot box en dépensant des fragments. Peut octroyer des pièces,
        un boost de chance ou une carte de haute rareté. Coût : 50 fragments.
        """
        COST = 50
        user_id = ctx.author.id
        current_frags = self.get_fragments(user_id)
        if current_frags < COST:
            await ctx.send(f"❌ Vous n'avez pas assez de fragments pour ouvrir une loot box. Il vous faut {COST} fragments.")
            return
        # Déduire le coût
        self.add_fragments(user_id, -COST)
        # Déterminer la récompense
        roll = random.random()
        reward_msg = ""
        if roll < 0.6:
            coins_amount = random.randint(200, 500)
            self.update_balance(user_id, coins_amount)
            reward_msg = f"💰 Vous obtenez **{coins_amount} pièces** !"
        elif roll < 0.9:
            # Bonus de chance
            boost_value = random.choice([5, 10, 15])
            expires_at = datetime.now() + timedelta(hours=24)
            self.gacha_cur.execute('INSERT INTO active_buffs (user_id, buff_type, value, expires_at) VALUES (?, ?, ?, ?)', (user_id, "LUCK_BOOST", boost_value, expires_at.isoformat()))
            self.gachaeco_db.commit()
            reward_msg = f"🍀 Vous recevez un **boost de chance de {boost_value}% pendant 24h** !"
        else:
            # Carte aléatoire de rareté élevée
            possible_rarities = ["SR", "SSR", "UR", "LR", "SCR", "POSTER", "DIVINE", "MYTHIC"]
            chosen_rarity = random.choice(possible_rarities)
            char = self.get_random_character(chosen_rarity)
            if char:
                card_id = self.generate_unique_id()
                self.add_to_inventory(user_id, char[0], card_id)
                self.update_pity(user_id, char[2])
                reward_msg = f"✨ Vous recevez la carte **{char[1]}** ({char[2]}) !"
            else:
                reward_msg = "😕 Malheureusement, aucune carte n'était disponible dans la loot box."
        embed = discord.Embed(
            title="🎁 Loot Box",
            description=reward_msg,
            color=0xD35400
        )
        embed.set_footer(text=f"Coût : {COST} fragments • Fragments restants : {self.get_fragments(user_id)}")
        await ctx.send(embed=embed)

    def format_expedition_duration(self, delta):
        total_minutes = max(1, int(delta.total_seconds() // 60))
        hours, minutes = divmod(total_minutes, 60)
        parts = []
        if hours:
            parts.append(f"{hours}h")
        if minutes or not parts:
            parts.append(f"{minutes}min")
        return " ".join(parts)

    def build_expedition_menu_embed(self, user):
        embed = discord.Embed(
            title="🧭 Expéditions Astrales",
            description=(
                "Projetez vos cartes dans des missions scénarisées et récoltez des récompenses uniques.\n"
                "Utilisez `!expedition <scout|voyage|abyss>` pour lancer une mission, ou `!expedition claim` pour récupérer vos gains."
            ),
            color=0x1ABC9C,
        )
        avatar = getattr(getattr(user, "display_avatar", None), "url", None)
        if avatar:
            embed.set_author(name=f"Capitaine {user.display_name}", icon_url=avatar)
        else:
            embed.set_author(name=f"Capitaine {user.display_name}")

        for key, config in EXPEDITION_CONFIG.items():
            duration = self.format_expedition_duration(config["duration"])
            success = int(config["success"] * 100)
            coins_range = f"{config['coins'][0]}‒{config['coins'][1]}"
            fragments_range = f"{config['fragments'][0]}‒{config['fragments'][1]}"
            embed.add_field(
                name=f"{config['icon']} {config['label']} — `{key}`",
                value=(
                    f"{config['description']}\n"
                    f"**Durée** : {duration}\n"
                    f"**Réussite de base** : {success}%\n"
                    f"**Récompenses** : {coins_range} 🪙 / {fragments_range} 🔹"
                ),
                inline=False,
            )

        embed.set_footer(text="Les succès consécutifs augmentent vos chances de réussite jusqu'à +20% !")
        return embed

    def build_expedition_status_embed(self, user, expedition, config):
        ends_at = expedition["ends_at"]
        now = datetime.now(timezone.utc)
        ready = expedition.get("ready")
        if ready is None:
            ready = now >= ends_at

        relative = discord.utils.format_dt(ends_at, "R") if hasattr(discord, "utils") else f"dans {self.format_expedition_duration(ends_at - now)}"
        duration = self.format_expedition_duration(config["duration"])
        coins_range = f"{expedition['reward_coins']} 🪙"
        fragments_range = f"{expedition['reward_fragments']} 🔹"

        embed = discord.Embed(
            title=f"{config['icon']} {config['label']}",
            description=config["description"],
            color=config.get("color", 0x3498DB),
        )
        avatar = getattr(getattr(user, "display_avatar", None), "url", None)
        if avatar:
            embed.set_author(name=user.display_name, icon_url=avatar)
        else:
            embed.set_author(name=user.display_name)

        if ready:
            embed.add_field(name="Statut", value="✅ Mission terminée — utilisez `!expedition claim` pour récupérer vos gains !", inline=False)
        else:
            embed.add_field(name="Statut", value=f"⏳ En cours — arrivée {relative}", inline=False)

        embed.add_field(name="Temps de traversée", value=duration, inline=True)
        embed.add_field(name="Butin prévu", value=f"{coins_range}\n{fragments_range}", inline=True)
        embed.set_footer(text=f"Multiplicateur de série : {expedition.get('streak', 0)} succès d'affilée")
        return embed

    def build_expedition_result_embed(self, user, result):
        config = result["config"]
        success = result["success"]
        color = 0x2ECC71 if success else 0xC0392B
        outcome = "Victoire écrasante" if success else "Mission compromise"
        embed = discord.Embed(
            title=f"{config['icon']} Rapport d'expédition — {config['label']}",
            description=(
                config["story"] if success else "Les vents du Nexus étaient contraires, mais votre équipe revient avec quelques reliques."
            ),
            color=color,
        )
        avatar = getattr(getattr(user, "display_avatar", None), "url", None)
        if avatar:
            embed.set_author(name=user.display_name, icon_url=avatar)
        else:
            embed.set_author(name=user.display_name)

        embed.add_field(
            name="Récompenses",
            value=f"{result['reward_coins']} 🪙\n{result['reward_fragments']} 🔹",
            inline=True,
        )

        chance_percent = int(result["chance"] * 100)
        embed.add_field(
            name="Données",
            value=(
                f"{outcome}\n"
                f"Chance finale : {chance_percent}%\n"
                f"Série avant mission : {result['streak_before']}\n"
                f"Nouvelle série : {result['streak_after']}"
            ),
            inline=True,
        )
        embed.set_footer(text="Utilisez !expedition pour repartir immédiatement en mission." if success else "Réparez vos cartes et retentez votre chance !")
        return embed

    @commands.command(name="expedition")
    async def expedition(self, ctx, difficulty: str = None):
        """Lance ou récupère une expédition scénarisée pour gagner pièces et fragments."""

        user_id = ctx.author.id
        active = self.get_active_expedition(user_id)

        if difficulty is None:
            if active and active.get("ready"):
                result = self.complete_expedition(user_id)
                if result and not result.get("pending"):
                    embed = self.build_expedition_result_embed(ctx.author, result)
                    await ctx.send(embed=embed)
                    return
            if active:
                config = EXPEDITION_CONFIG.get(active["difficulty"], {"label": active["difficulty"].title(), "icon": "🧭", "duration": timedelta(minutes=5), "description": "Expédition en cours."})
                embed = self.build_expedition_status_embed(ctx.author, active, config)
                await ctx.send(embed=embed)
            else:
                await ctx.send(embed=self.build_expedition_menu_embed(ctx.author))
            return

        normalized = difficulty.lower()

        if normalized == "claim":
            result = self.complete_expedition(user_id)
            if not result:
                await ctx.send("❌ Vous n'avez aucune expédition active.")
                return
            if result.get("pending"):
                config = EXPEDITION_CONFIG.get(result["expedition"]["difficulty"], {"label": "Expédition", "icon": "🧭", "duration": timedelta(minutes=5), "description": "Expédition en cours."})
                embed = self.build_expedition_status_embed(ctx.author, result["expedition"], config)
                embed.insert_field_at(0, name="Info", value="⏳ Patientez encore un peu avant de récupérer vos gains.", inline=False)
                await ctx.send(embed=embed)
                return
            embed = self.build_expedition_result_embed(ctx.author, result)
            await ctx.send(embed=embed)
            return

        if normalized not in EXPEDITION_CONFIG:
            await ctx.send("❌ Difficulté inconnue. Choisissez parmi `scout`, `voyage`, `abyss` ou utilisez `!expedition claim`.")
            return

        if active:
            if active.get("ready"):
                await ctx.send("⚠️ Vous avez une expédition terminée. Utilisez `!expedition claim` avant d'en lancer une nouvelle.")
            else:
                config = EXPEDITION_CONFIG.get(active["difficulty"], {"label": "Expédition", "icon": "🧭", "duration": timedelta(minutes=5), "description": "Expédition en cours."})
                embed = self.build_expedition_status_embed(ctx.author, active, config)
                embed.insert_field_at(0, name="Info", value="🛰️ Votre équipe est déjà sur le terrain !", inline=False)
                await ctx.send(embed=embed)
            return

        expedition = self.start_expedition(user_id, normalized)
        embed = self.build_expedition_status_embed(ctx.author, expedition, expedition["config"])
        embed.insert_field_at(0, name="Mission lancée !", value="Bonne chance commandant, surveillez le salon pour le rapport de mission.", inline=False)
        await ctx.send(embed=embed)

    @commands.command(name="roadmap", aliases=["vision", "idee", "idees"])
    async def roadmap(self, ctx):
        """Présente les prochaines fonctionnalités et axes d'évolution du bot."""

        embed = discord.Embed(
            title="📒 Vision du Nexus",
            description=(
                "Voici notre carnet de bord : nouveautés déployées, chantiers en cours et rêves à concrétiser.\n"
                "Votez avec vos réactions pour prioriser ce qui vous hype le plus !"
            ),
            color=0x00B5D8,
        )

        embed.add_field(
            name="✨ Disponible dès maintenant",
            value=(
                "• **Expéditions Astrales** — programmez des missions scénarisées avec `!expedition`.\n"
                "• **Tableau des idées** — ce message sert de point de ralliement pour vos retours.\n"
                "• **Portail web Hoshii** — testez vos tirages depuis le navigateur (voir section ci-dessous)."
            ),
            inline=False,
        )

        embed.add_field(
            name="🧠 Gameplay en préparation",
            value=(
                "• **Légendes saisonnières** : des bannières limitées avec mécaniques de collection communautaire.\n"
                "• **Labo d'alchimie** : fusionnez cartes + fragments pour créer des versions alt-art personnalisées.\n"
                "• **PvE Narratif** : des chapitres scénarisés jouables en solo où vos choix influencent les récompenses."
            ),
            inline=False,
        )

        embed.add_field(
            name="🎮 Portail web immersif",
            value=(
                "Un prototype de site jouable est disponible dans le dossier `web/`.\n"
                "Hebergez-le en local avec `python -m http.server 5500 --directory web` puis ouvrez `http://localhost:5500`.\n"
                "Rolls animés, progression d'expédition et hub de collection vous y attendent !"
            ),
            inline=False,
        )

        embed.add_field(
            name="💡 Vos suggestions",
            value=(
                "Proposez vos idées en répondant à ce message ou via `#feedback`. Les projets les plus plébiscités seront intégrés à la roadmap."
            ),
            inline=False,
        )

        embed.set_footer(text="Peace-Bot évolue avec sa communauté — merci pour votre créativité !")
        await ctx.send(embed=embed)

    # ======== Commandes de guildes ========
    @commands.command(name="guildcreate")
    async def guild_create(self, ctx, *, name: str):
        """Crée une guilde avec le nom donné et devient son chef."""
        user_id = ctx.author.id
        self.gacha_cur.execute('SELECT guild_id FROM guild_members WHERE user_id = ?', (user_id,))
        if self.gacha_cur.fetchone():
            await ctx.send("❌ Vous faites déjà partie d'une guilde !")
            return
        self.gacha_cur.execute('SELECT guild_id FROM guilds WHERE LOWER(name) = LOWER(?)', (name,))
        if self.gacha_cur.fetchone():
            await ctx.send("❌ Une guilde porte déjà ce nom.")
            return
        self.gacha_cur.execute('INSERT INTO guilds (name, owner_id) VALUES (?, ?)', (name, user_id))
        guild_id = self.gacha_cur.lastrowid
        self.gacha_cur.execute('INSERT INTO guild_members (guild_id, user_id) VALUES (?, ?)', (guild_id, user_id))
        self.gachaeco_db.commit()
        embed = discord.Embed(
            title="🏰 Guilde créée !",
            description=(
                f"Vous avez fondé la guilde **{name}** (ID : {guild_id}).\n"
                "Vous en êtes maintenant le chef."
            ),
            color=0xF39C12
        )
        await ctx.send(embed=embed)

    @commands.command(name="guildjoin")
    async def guild_join(self, ctx, *, name: str):
        """Rejoint une guilde existante."""
        user_id = ctx.author.id
        self.gacha_cur.execute('SELECT guild_id FROM guild_members WHERE user_id = ?', (user_id,))
        if self.gacha_cur.fetchone():
            await ctx.send("❌ Vous faites déjà partie d'une guilde.")
            return
        self.gacha_cur.execute('SELECT guild_id, owner_id FROM guilds WHERE LOWER(name) = LOWER(?)', (name,))
        row = self.gacha_cur.fetchone()
        if not row:
            await ctx.send("❌ Cette guilde n'existe pas.")
            return
        guild_id, owner_id = row
        self.gacha_cur.execute('INSERT INTO guild_members (guild_id, user_id) VALUES (?, ?)', (guild_id, user_id))
        self.gachaeco_db.commit()
        embed = discord.Embed(
            title="🤝 Guilde rejointe",
            description=f"Vous avez rejoint la guilde **{name}** !",
            color=0xF39C12
        )
        await ctx.send(embed=embed)

    @commands.command(name="guildinfo")
    async def guild_info(self, ctx, *, name: str = None):
        """Affiche les informations d'une guilde (par nom ou votre guilde courante)."""
        if name is None:
            self.gacha_cur.execute('SELECT guild_id FROM guild_members WHERE user_id = ?', (ctx.author.id,))
            row = self.gacha_cur.fetchone()
            if not row:
                await ctx.send("ℹ️ Vous ne faites pas partie d'une guilde. Spécifiez un nom pour consulter une guilde.")
                return
            guild_id = row[0]
            self.gacha_cur.execute('SELECT name, owner_id FROM guilds WHERE guild_id = ?', (guild_id,))
            info = self.gacha_cur.fetchone()
            if not info:
                await ctx.send("❌ Erreur : guilde introuvable.")
                return
            name = info[0]
            owner_id = info[1]
        else:
            self.gacha_cur.execute('SELECT guild_id, owner_id FROM guilds WHERE LOWER(name) = LOWER(?)', (name,))
            row = self.gacha_cur.fetchone()
            if not row:
                await ctx.send("❌ Aucune guilde trouvée avec ce nom.")
                return
            guild_id, owner_id = row
        self.gacha_cur.execute('SELECT user_id FROM guild_members WHERE guild_id = ?', (guild_id,))
        members = [self.bot.get_user(u[0]) for u in self.gacha_cur.fetchall()]
        owner = self.bot.get_user(owner_id)
        member_lines = '\n'.join([
            m.display_name if m else f"ID {u.id}"
            for m,u in zip(members, [{'id': mem.id if mem else None} for mem in members])
        ])
        embed = discord.Embed(
            title=f"🏰 Guilde : {name}",
            description=(
                f"Chef : {owner.display_name if owner else f'ID {owner_id}'}\n"
                f"Membres ({len(members)}) :\n{member_lines}"
            ),
            color=0xF39C12
        )
        await ctx.send(embed=embed)

    # MODIFIÉ : Collection avec recherche étendue
    @commands.command(aliases=['col'])
    async def collection(self, ctx, *, query: str = None):
        target = ctx.author
        
        sql_query = '''SELECT ui.card_id, ui.user_id, c.name, c.rarity, c.series,
                       c.image_url, strftime('%d/%m/%Y', ui.obtained_at), ui.is_favorite
                       FROM user_inventory ui
                       JOIN characters c ON ui.character_id = c.id
                       WHERE ui.user_id = ?'''
        params = [target.id]
        title_extra = ""

        if query:
            parts = query.lower().split()
            filter_type = parts[0]
            filter_value = " ".join(parts[1:])

            if filter_type in ["series", "série"]:
                sql_query += " AND LOWER(c.series) LIKE ?"
                params.append(f"%{filter_value}%")
                title_extra = f" — Série: {filter_value.title()}"
            elif filter_type in ["name", "nom"]:
                sql_query += " AND LOWER(c.name) LIKE ?"
                params.append(f"%{filter_value}%")
                title_extra = f" — Nom: {filter_value.title()}"
            else: 
                rarity = query.upper()
                valid_raretes = ['MYTHIC','DIVINE','SCR', "POSTER", 'LR', 'UR', 'SSR', 'SR', 'R', 'N']
                if rarity in valid_raretes:
                    sql_query += " AND c.rarity = ?"
                    params.append(rarity)
                    title_extra = f" — Rareté: {rarity}"
                else:
                    await ctx.send("❌ Filtre non valide. Syntaxe : `!col [rareté]` ou `!col series <nom>` ou `!col name <nom>`.")
                    return
        
        sql_query += " ORDER BY c.rarity DESC, c.name"
        self.gacha_cur.execute(sql_query, tuple(params))
        characters = self.gacha_cur.fetchall()

        if not characters:
            await ctx.send(f"📭 Aucun personnage correspondant à '{query}' n'a été trouvé.")
            return

        rarity_emojis = {'DIVINE':'♾️','SCR':'💎',"POSTER":'🖼️','LR':'🔥','UR':'✨','SSR':'🌟','SR':'🔷','R':'🔹','N':'⚪'}
        
        collection_data = []
        for char in characters:
            emoji = rarity_emojis.get(char[3], '❓')
            line = f"{emoji} [{char[3]}] {char[2]} · {char[4]} | `{char[0]}`"
            collection_data.append(line)

        pages = []
        for i in range(0, len(collection_data), 10):
            embed = discord.Embed(
                title=f"🗂️ Collection de {target.display_name}{title_extra}",
                description= "\n".join(collection_data[i:i+10]),
                color=0x7289DA
            )
            embed.set_footer(text=f"Page {i//10 + 1}/{(len(collection_data)-1)//10 + 1}")
            pages.append(embed)

        message = await ctx.send(embed=pages[0])
        if len(pages) > 1:
            await self.add_pagination_controls(message, pages, ctx.author)

    # NOUVEAU : Commandes de la boutique
    @commands.command()
    async def shop(self, ctx):
        # Réorganisation de la boutique par catégories. Les types disponibles sont par exemple
        # LUCK_BOOST, DOUBLE_ROLL, BORDER, etc. Chaque catégorie est regroupée sous un titre.
        embed = discord.Embed(title="🛒 Boutique", color=0x3498DB)
        embed.set_footer(text="Les boosts durent 24h sauf indication contraire. Les tickets sont à usage unique.")
        # Construire un dictionnaire catégorie -> liste d'articles
        categories = {}
        for item_id, item in SHOP_ITEMS.items():
            cat = item.get('type', 'AUTRE')
            categories.setdefault(cat, []).append((item_id, item))
        # Mappage des noms de catégorie plus lisibles
        cat_names = {
            'LUCK_BOOST': 'Boosts de Chance',
            'DOUBLE_ROLL': 'Tickets Double Roll',
            'BORDER': 'Bordures',
            'SKIN': 'Skins',
            'OTHER': 'Divers'
        }
        for cat, items in categories.items():
            # Nom lisible ou fallback
            friendly = cat_names.get(cat, cat.title())
            embed.add_field(name=f"— {friendly} —", value="\u200b", inline=False)
            for item_id, item in items:
                embed.add_field(
                    name=f"**{item_id}**. {item['name']} – `{item['price']} pièces`",
                    value=item['description'],
                    inline=False
                )
        await ctx.send(embed=embed)

    @commands.command()
    async def buy(self, ctx, item_id: str):
        user_id = ctx.author.id
        if item_id not in SHOP_ITEMS:
            await ctx.send("❌ Cet article n'existe pas.")
            return

        item = SHOP_ITEMS[item_id]
        price = item["price"]

        if not self.check_balance(user_id, price):
            await ctx.send(f"❌ Pas assez de pièces pour acheter '{item['name']}'.")
            return

        self.update_balance(user_id, -price)
        buff_type = item['type']
        value = item['value']
        # Traitement spécifique pour les bordures : on les stocke dans la table user_borders
        if buff_type == 'BORDER':
            # Enregistrer la bordure pour l'utilisateur s'il ne la possède pas déjà
            self.gacha_cur.execute(
                "INSERT OR IGNORE INTO user_borders (user_id, border_id) VALUES (?, ?)",
                (user_id, value)
            )
            self.gachaeco_db.commit()
            await ctx.send(f"✅ Vous avez acheté la bordure **{item['name']}** ! Elle peut apparaître lors de vos prochains tirages.")
            return
        # Le Double Roll est un consommable sans expiration, les autres durent 1 jour
        expires_at = datetime.now() + timedelta(days=1) if buff_type != 'DOUBLE_ROLL' else None
        self.gacha_cur.execute(
            "INSERT INTO active_buffs (user_id, buff_type, value, expires_at) VALUES (?, ?, ?, ?)",
            (user_id, buff_type, value, expires_at)
        )
        self.gachaeco_db.commit()
        await ctx.send(f"✅ Achat réussi ! Vous avez activé **{item['name']}**.")

    @commands.command()
    @commands.guild_only()
    @gacha_admin_only()
    async def forceroll(self, ctx, member: discord.Member, rarity: str):
        """[ADMIN] Force la rareté du prochain roll pour un utilisateur."""

        rarity = rarity.upper()
        if rarity not in self.base_rates:
            return await ctx.send(f"❌ Rareté invalide. Options valides : {', '.join(self.base_rates.keys())}")

        user_id = member.id
        self.gacha_cur.execute("INSERT OR REPLACE INTO forced_rolls (user_id, rarity) VALUES (?, ?)", (user_id, rarity))
        self.gachaeco_db.commit()

        await ctx.send(f"✅ Le prochain roll de **{member.display_name}** sera de rareté **{rarity}**.")

    # --- FONCTIONNALITÉ AMÉLIORÉE: SYSTÈME DE CHANCE ---
    
    def determine_rarity(self, pity_count, luck_boost_percent=0):
        """Détermine la rareté avec un système de pity amélioré."""
        rates = self.base_rates.copy()
        
        # 1. Application des paliers de Pity (inchangé, mais les paliers sont plus généreux)
        for milestone, bonuses in self.pity_milestones.items():
            if pity_count >= milestone:
                for rarity, bonus in bonuses.items():
                    rates[rarity] += bonus
        
        # 2. NOUVEAU : "Soft Pity" après 50 rolls
        SOFT_PITY_THRESHOLD = 50
        if pity_count > SOFT_PITY_THRESHOLD:
            rolls_past_threshold = pity_count - SOFT_PITY_THRESHOLD
            # Augmentation graduelle pour les raretés hautes
            rates['UR'] += rolls_past_threshold * 0.1  # +0.1% de chance par roll après 50
            rates['LR'] += rolls_past_threshold * 0.05 # +0.05% de chance par roll après 50
            rates['SCR'] += rolls_past_threshold * 0.02 # etc...
            rates['DIVINE'] += rolls_past_threshold * 0.005

        # 3. Application du boost de chance de la boutique (inchangé)
        if luck_boost_percent > 0:
            for r in ['SR', 'SSR', 'UR', 'LR', 'SCR', 'DIVINE', 'POSTER']:
                rates[r] *= (1 + luck_boost_percent / 100)

        # 4. Normalisation des taux (inchangé, gère automatiquement les nouveaux totaux)
        total_rate_sum = sum(rates.values())
        if total_rate_sum == 0: return "N"

        roll_fortune = random.uniform(0, total_rate_sum)
        cumulative_rate = 0
        # L'ordre détermine la priorité des tirages ; la rareté 'MYTHIC' est la plus rare
        for rarity in ["MYTHIC", "DIVINE", "POSTER", "SCR", "LR", "UR", "SSR", "SR", "R", "N"]:
            rate = rates.get(rarity, 0)
            if roll_fortune < cumulative_rate + rate:
                return rarity
            cumulative_rate += rate
        return "N"
        
    # --- AUTRES COMMANDES ET MÉTHODES UTILITAIRES (pv, fav, daily, etc. restent quasi inchangées) ---
    
    @commands.command()
    async def pv(self, ctx, card_id: str):
        character = self.get_character_by_card_id(card_id)
        if not character:
            await ctx.send("❌ Carte introuvable.")
            return
        embed = discord.Embed(
            title=f"🎴 {character[2]} ({character[3]})",
            description=f"**Série**: {character[4]}\n**ID Carte**: `{card_id}`\n**Possesseur**: <@{character[1]}>\n**Obtenu le**: {character[6]}",
            color=self.rarity_colors.get(character[3], 0xFFFFFF)
        )
        embed.set_image(url=character[5])
        if character[7]:
            embed.set_footer(text="⭐ Cette carte est dans les favoris du possesseur")
        await ctx.send(embed=embed)

    @commands.command()
    async def fav(self, ctx, card_id: str):
        if not self.user_owns_card(ctx.author.id, card_id):
            await ctx.send("❌ Vous ne possédez pas cette carte !")
            return
        is_now_fav = self.toggle_favorite_card(ctx.author.id, card_id)
        await ctx.send(f"✅ Carte `{card_id}` {'ajoutée aux' if is_now_fav else 'retirée des'} favoris !")

    @commands.command()
    async def daily(self, ctx):
        user_id = ctx.author.id
        last_daily = self.get_last_daily(user_id)
        if last_daily:
            if datetime.now() - last_daily < timedelta(hours=24):
                # ... (logique de cooldown existante)
                return
        reward = random.randint(150, 300) # Daily un peu augmenté pour rester pertinent
        self.update_balance(user_id, reward)
        self.set_last_daily(user_id)
        await ctx.send(embed=discord.Embed(
            title="💰 Daily récupéré !",
            description=f"Vous avez reçu **{reward}** pièces ! Solde : **{self.get_balance(user_id)}** 🪙",
            color=0x00FF00
        ))

    # L'ancienne commande !profile a été supprimée pour éviter le doublon. La version actuelle se trouve plus bas et inclut le rang PvP.
    # async def _profile_legacy(self, ctx, member: discord.Member = None):
    #     pass

    @commands.command()
    async def setfav(self, ctx, card_id: str):
        """Définit une carte comme votre favorite pour l'afficher sur votre profil."""
        user_id = ctx.author.id; card_id = card_id.upper()
        if not self.user_owns_card(user_id, card_id): await ctx.send("❌ Vous ne possédez pas cette carte !"); return
        self.gacha_cur.execute("INSERT OR IGNORE INTO user_profiles (user_id) VALUES (?)", (user_id,))
        self.gacha_cur.execute("UPDATE user_profiles SET favorite_card_id = ? WHERE user_id = ?", (card_id, user_id)); self.gachaeco_db.commit()
        await ctx.send(f"✅ La carte `{card_id}` est maintenant votre carte favorite !")

    @commands.command()
    async def sell(self, ctx, card_id: str):
        """Vend une carte de votre collection contre des pièces."""
        user_id = ctx.author.id; card_id = card_id.upper()
        if not self.user_owns_card(user_id, card_id): await ctx.send("❌ Vous ne possédez pas cette carte !"); return
        self.gacha_cur.execute("SELECT favorite_card_id FROM user_profiles WHERE user_id = ?", (user_id,))
        res = self.gacha_cur.fetchone()
        if res and res[0] == card_id: await ctx.send("❌ Vous ne pouvez pas vendre votre carte favorite."); return
        card_info = self.get_character_by_card_id(card_id); rarity = card_info[3]
        sell_prices = {'N': 1, 'R': 3, 'SR': 10, 'SSR': 25, 'UR': 75, 'LR': 200, 'SCR': 500, 'POSTER': 1000, 'DIVINE': 10000}
        price = sell_prices.get(rarity, 0)
        if price == 0: await ctx.send("❌ Cette carte ne peut pas être vendue."); return
        self.gacha_cur.execute("DELETE FROM user_inventory WHERE card_id = ?", (card_id,)); self.update_balance(user_id, price); self.gachaeco_db.commit()
        await self._update_mission_progress(user_id, 'SELL', 1)
        await ctx.send(f"✅ Vous avez vendu **{card_info[2]}** (`{card_id}`) pour **{price}** pièces.")

    @commands.command(aliases=['lb'])
    async def leaderboard(self, ctx, category: str = "balance"):
        """Affiche les classements du serveur. Catégories: balance, collection."""
        try:
            category = category.lower()
            if category not in ["balance", "collection"]:
                await ctx.send("❌ Catégorie non valide. Utilisez: `balance` ou `collection`")
                return

            embed = discord.Embed(color=0xFFD700)
            lines = []

            if category == "balance":
                embed.title = "🏆 Classement - Balance 💰"
                self.gacha_cur.execute("SELECT user_id, balance FROM gachaeco ORDER BY balance DESC LIMIT 10")
                results = self.gacha_cur.fetchall()
                
                for i, (user_id, balance) in enumerate(results):
                    user = self.bot.get_user(user_id)
                    if user is None:
                        # Essayer de récupérer l'utilisateur depuis l'API Discord
                        try:
                            user = await self.bot.fetch_user(user_id)
                        except:
                            # Si impossible, utiliser l'ID
                            user_name = f"Utilisateur #{user_id}"
                        else:
                            user_name = user.display_name
                    else:
                        user_name = user.display_name
                    
                    lines.append(f"**{i+1}.** {user_name} - {balance:,} 🪙")

            elif category == "collection":
                embed.title = "🏆 Classement - Collection 📚"
                self.gacha_cur.execute("""
                    SELECT user_id, COUNT(DISTINCT character_id) as u_count 
                    FROM user_inventory 
                    GROUP BY user_id 
                    ORDER BY u_count DESC 
                    LIMIT 10
                """)
                results = self.gacha_cur.fetchall()
                
                for i, (user_id, u_count) in enumerate(results):
                    user = self.bot.get_user(user_id)
                    if user is None:
                        try:
                            user = await self.bot.fetch_user(user_id)
                        except:
                            user_name = f"Utilisateur #{user_id}"
                        else:
                            user_name = user.display_name
                    else:
                        user_name = user.display_name
                    
                    lines.append(f"**{i+1}.** {user_name} - {u_count} cartes uniques")

            # Vérifier si on a des résultats
            if not lines:
                embed.description = "Personne n'est encore dans le classement."
            else:
                embed.description = "\n".join(lines)

            await ctx.send(embed=embed)

        except Exception as e:
            # Log l'erreur pour débugger
            print(f"Erreur dans leaderboard: {e}")
            await ctx.send(f"❌ Une erreur s'est produite lors de l'affichage du classement: {str(e)}")

    async def _assign_daily_missions(self, user_id):
        """Assigne 3 nouvelles missions à un utilisateur pour le jour courant si ce n'est pas déjà fait."""
        today = date.today()
        self.gacha_cur.execute("SELECT COUNT(*) FROM user_missions WHERE user_id = ? AND assigned_date = ?", (user_id, today))
        if self.gacha_cur.fetchone()[0] == 0:
            # Supprimer les anciennes missions non réclamées pour ne pas polluer
            self.gacha_cur.execute("DELETE FROM user_missions WHERE user_id = ? AND is_claimed = 0", (user_id,))
            
            # Sélectionner 3 missions aléatoires
            self.gacha_cur.execute("SELECT id FROM missions ORDER BY RANDOM() LIMIT 3")
            missions_to_assign = self.gacha_cur.fetchall()
            for mission_id_tuple in missions_to_assign:
                self.gacha_cur.execute(
                    "INSERT INTO user_missions (user_id, mission_id, assigned_date) VALUES (?, ?, ?)",
                    (user_id, mission_id_tuple[0], today)
                )
            self.gachaeco_db.commit()

    async def _update_mission_progress(self, user_id, mission_type, value):
        """Met à jour la progression d'une mission pour un utilisateur."""
        today = date.today()
        # Récupère la mission active du bon type
        self.gacha_cur.execute("""
            SELECT um.id, m.goal, um.progress, um.is_completed
            FROM user_missions um JOIN missions m ON um.mission_id = m.id
            WHERE um.user_id = ? AND m.type = ? AND um.assigned_date = ? AND um.is_completed = 0
        """, (user_id, mission_type, today))
        mission_data = self.gacha_cur.fetchone()

        if mission_data:
            mission_id, goal, current_progress, is_completed = mission_data
            
            new_progress = current_progress
            should_update = False

            if mission_type in ['ROLL', 'DAILY', 'SELL']:
                new_progress += int(value)
                should_update = True
            elif mission_type == 'OBTAIN_RARITY':
                rarity_order = ['N', 'R', 'SR', 'SSR', 'UR', 'LR', 'SCR', 'POSTER', 'DIVINE', 'MYTHIC']
                # Si la rareté obtenue est >= à la rareté requise
                try:
                    if rarity_order.index(value) >= rarity_order.index(goal):
                        new_progress = 1  # Simple complétion
                        should_update = True
                except ValueError:
                    # La rareté n'est pas reconnue : ne rien faire pour éviter une exception
                    pass

            if should_update and new_progress > current_progress:
                self.gacha_cur.execute("UPDATE user_missions SET progress = ? WHERE id = ?", (new_progress, mission_id))
                
                # Vérifier si l'objectif est atteint
                goal_value = int(goal) if mission_type in ['ROLL', 'DAILY', 'SELL'] else 1
                if new_progress >= goal_value:
                    self.gacha_cur.execute("UPDATE user_missions SET is_completed = 1 WHERE id = ?", (mission_id,))
                    user = self.bot.get_user(user_id)
                    if user:
                        try:
                            await user.send(f"🎉 Mission accomplie ! Vous pouvez réclamer votre récompense avec `!claim {mission_id}`.")
                        except discord.Forbidden:
                            pass # Ne peut pas envoyer de MP
                
                self.gachaeco_db.commit()

    @commands.command()
    async def missions(self, ctx):
        """Affiche vos missions quotidiennes."""
        user_id = ctx.author.id; await self._assign_daily_missions(user_id)
        self.gacha_cur.execute("""SELECT um.id, m.description, m.goal, um.progress, m.reward, um.is_completed, um.is_claimed FROM user_missions um JOIN missions m ON um.mission_id = m.id WHERE um.user_id = ? AND um.assigned_date = ?""", (user_id, date.today())); missions = self.gacha_cur.fetchall()
        embed = discord.Embed(title=f"Missions Quotidiennes de {ctx.author.display_name}", color=0x3498DB)
        if not missions: embed.description = "Aucune mission pour aujourd'hui."
        else:
            for m_id, desc, goal, prog, reward, completed, claimed in missions:
                status_emoji = "✅" if claimed else ("🎉" if completed else "⏳")
                prog_str = f"({prog}/{goal})" if goal != '1' else ""
                field_name = f"{status_emoji} {desc} {prog_str}"
                field_value = f"Récompense : **{reward}** 🪙"
                if completed and not claimed: field_value += f"\n*Prêt à réclamer avec `!claim {m_id}`*"
                elif claimed: field_value += "\n*Récompense réclamée*"
                embed.add_field(name=field_name, value=field_value, inline=False)
        await ctx.send(embed=embed)
        
    @commands.command()
    async def claim(self, ctx, mission_id: int):
        """Réclame la récompense d'une mission accomplie."""
        user_id = ctx.author.id
        self.gacha_cur.execute("SELECT is_completed, is_claimed, mission_id FROM user_missions WHERE id = ? AND user_id = ?", (mission_id, user_id)); mission_data = self.gacha_cur.fetchone()
        if not mission_data: await ctx.send("❌ Mission introuvable."); return
        is_completed, is_claimed, m_id = mission_data
        if is_claimed: await ctx.send("❌ Récompense déjà réclamée."); return
        if not is_completed: await ctx.send("❌ Mission non accomplie."); return
        self.gacha_cur.execute("SELECT reward FROM missions WHERE id = ?", (m_id,)); reward = self.gacha_cur.fetchone()[0]
        self.update_balance(user_id, reward)
        self.gacha_cur.execute("UPDATE user_missions SET is_claimed = 1 WHERE id = ?", (mission_id,)); self.gachaeco_db.commit()
        await ctx.send(f"🎉 Vous avez réclamé **{reward}** pièces ! Solde : **{self.get_balance(user_id)}** 🪙.")

    @commands.command(name="spawnboss")
    @commands.guild_only()
    @gacha_admin_only()
    async def spawn_boss(self, ctx, boss_id: int, time_limit_hours: int):
        """[ADMIN] Fait apparaître un boss de raid mondial."""
        self.gacha_cur.execute("SELECT 1 FROM active_raids WHERE raid_id = 1")
        if self.gacha_cur.fetchone():
            return await ctx.send("❌ Un boss de raid est déjà actif !")

        if boss_id not in RAID_BOSSES:
            return await ctx.send("❌ Cet ID de boss n'existe pas.")

        # Nettoyer les participants du raid précédent
        self.gacha_cur.execute("DELETE FROM raid_participants")

        boss_data = RAID_BOSSES[boss_id]
        max_hp = boss_data[2]
        spawn_time = datetime.now()

        self.gacha_cur.execute(
            "INSERT INTO active_raids (raid_id, boss_id, current_hp, spawned_at, time_limit_hours) VALUES (1, ?, ?, ?, ?)",
            (boss_id, max_hp, spawn_time, time_limit_hours)
        )
        self.gachaeco_db.commit()

        embed = discord.Embed(
            title=f"{boss_data[0]} menace le serveur !",
            description=(
                f"**{boss_data[0]}** est apparu ! Il a **{max_hp:,} PV**.\n"
                f"Vous avez **{time_limit_hours} heures** pour le vaincre ensemble !"
            ),
            color=0xFF0000
        )
        embed.set_image(url=boss_data[1])
        embed.set_footer(text="Utilisez !raid pour voir son état, et !attack <id_carte> pour l'attaquer !")
        await ctx.send("@everyone", embed=embed)

    @commands.command(name="raid", aliases=["boss"])
    async def raid_status(self, ctx):
        """Affiche l'état du boss de raid actuel."""
        self.gacha_cur.execute("SELECT * FROM active_raids WHERE raid_id = 1")
        raid_data = self.gacha_cur.fetchone()

        if not raid_data:
            return await ctx.send("Il n'y a aucun boss de raid actif pour le moment.")

        _, boss_id, current_hp, spawned_at_str, time_limit_hours = raid_data
        spawned_at = datetime.fromisoformat(spawned_at_str)
        end_time = spawned_at + timedelta(hours=time_limit_hours)
        
        if datetime.now() > end_time:
            await ctx.send("Le temps est écoulé ! Le boss s'est échappé...")
            self.gacha_cur.execute("DELETE FROM active_raids WHERE raid_id = 1")
            self.gachaeco_db.commit()
            return

        boss_info = RAID_BOSSES[boss_id]
        max_hp = boss_info[2]
        
        # Création de la barre de vie
        hp_percentage = current_hp / max_hp
        bar_length = 20
        filled_length = int(bar_length * hp_percentage)
        hp_bar = '▓' * filled_length + '░' * (bar_length - filled_length)
        
        time_left = end_time - datetime.now()
        hours, remainder = divmod(int(time_left.total_seconds()), 3600)
        minutes, _ = divmod(remainder, 60)

        embed = discord.Embed(
            title=f"Combat Contre : {boss_info[0]}",
            description=boss_info[3],
            color=0xFF0000
        )
        embed.set_image(url=boss_info[1])
        embed.add_field(
            name="Points de Vie",
            value=f"**`{hp_bar}`**\n**{current_hp:,} / {max_hp:,} PV** ({hp_percentage:.2%})",
            inline=False
        )
        embed.add_field(name="Temps Restant", value=f"{hours}h {minutes}min", inline=False)
        await ctx.send(embed=embed)

    @commands.command(name="attack")
    async def attack_boss(self, ctx, card_id: str):
        """Attaque le boss de raid avec une de vos cartes."""
        user_id = ctx.author.id
        card_id = card_id.upper()
        ATTACK_COOLDOWN_MINUTES = 0

        self.gacha_cur.execute("SELECT * FROM active_raids WHERE raid_id = 1")
        raid_data = self.gacha_cur.fetchone()
        if not raid_data:
            return await ctx.send("❌ Il n'y a pas de boss à attaquer !")

        # Vérification du cooldown d'attaque
        self.gacha_cur.execute("SELECT last_attack FROM cooldowns WHERE user_id = ?", (user_id,))
        cooldown_data = self.gacha_cur.fetchone()
        if cooldown_data and cooldown_data[0]:
            last_attack_time = datetime.fromisoformat(cooldown_data[0])
            if datetime.now() < last_attack_time + timedelta(minutes=ATTACK_COOLDOWN_MINUTES):
                remaining = (last_attack_time + timedelta(minutes=ATTACK_COOLDOWN_MINUTES)) - datetime.now()
                return await ctx.send(f"⏳ Vous êtes fatigué ! Prochaine attaque possible dans **{int(remaining.total_seconds() / 60)} minutes**.")

        if not self.user_owns_card(user_id, card_id):
            return await ctx.send("❌ Vous ne possédez pas cette carte.")
        
        card_info = self.get_character_by_card_id(card_id)
        rarity = card_info[3]

        # Calcul des dégâts basé sur la rareté
        damage_map = {'N': 50, 'R': 100, 'SR': 250, 'SSR': 600, 'UR': 1500, 'LR': 4000, 'SCR': 10000, 'POSTER': 15000, 'DIVINE': 50000}
        base_damage = damage_map.get(rarity, 10)
        damage = random.randint(int(base_damage * 0.9), int(base_damage * 1.1)) # +/- 10% de variance
        
        # Mise à jour des PV du boss
        new_hp = raid_data[2] - damage
        self.gacha_cur.execute("UPDATE active_raids SET current_hp = ? WHERE raid_id = 1", (new_hp,))
        
        # Mise à jour des dégâts du joueur
        self.gacha_cur.execute("INSERT OR IGNORE INTO raid_participants (user_id, total_damage_dealt) VALUES (?, 0)", (user_id,))
        self.gacha_cur.execute("UPDATE raid_participants SET total_damage_dealt = total_damage_dealt + ? WHERE user_id = ?", (damage, user_id))

        # Mise à jour du cooldown
        self.gacha_cur.execute("INSERT OR IGNORE INTO cooldowns (user_id) VALUES (?)", (user_id,))
        self.gacha_cur.execute("UPDATE cooldowns SET last_attack = ? WHERE user_id = ?", (datetime.now().isoformat(), user_id))

        self.gachaeco_db.commit()

        await ctx.send(f"💥 **{ctx.author.display_name}** utilise **{card_info[2]}** ({rarity}) et inflige **{damage:,}** points de dégâts !")

        # Vérification si le boss est vaincu
        if new_hp <= 0:
            await self._handle_boss_defeat(ctx, raid_data[1])
        else:
            await ctx.send(f"Le boss a maintenant **{new_hp:,}** PV restants.")

    @commands.command(name="ranks")
    async def ranks_list(self, ctx):
        """Affiche les différents rangs PvP et les points nécessaires."""
        embed = discord.Embed(title="🏆 Rangs Compétitifs PvP", color=0xFFD700)
        self.gacha_cur.execute("SELECT name, min_points, icon_url FROM pvp_ranks ORDER BY min_points ASC")
        for name, min_points, icon_url in self.gacha_cur.fetchall():
            embed.add_field(name=f"{name}", value=f"{min_points} PC", inline=True)
        await ctx.send(embed=embed)

    @commands.group(invoke_without_command=True)
    async def team(self, ctx):
        """Commande principale pour la gestion d'équipe PvP. Utilisez !team set ou !team view."""
        await ctx.send("Utilisez `!team set <id1> <id2> <id3>` ou `!team view`.")

    @team.command(name="set")
    async def set_team(self, ctx, card1_id: str, card2_id: str, card3_id: str):
        """Définit votre équipe de 3 cartes pour les duels."""
        user_id = ctx.author.id
        card_ids = [card1_id.upper(), card2_id.upper(), card3_id.upper()]

        # Vérifier si l'utilisateur possède les cartes
        for card_id in card_ids:
            if not self.user_owns_card(user_id, card_id):
                return await ctx.send(f"❌ Vous ne possédez pas la carte `{card_id}`.")
        
        self.gacha_cur.execute("INSERT OR REPLACE INTO pvp_teams (user_id, card_id_1, card_id_2, card_id_3) VALUES (?, ?, ?, ?)", (user_id, *card_ids))
        self.gachaeco_db.commit()
        await ctx.send(f"✅ Votre équipe PvP a été mise à jour !")

    @team.command(name="view")
    async def view_team(self, ctx, member: discord.Member = None):
        """Affiche votre équipe PvP ou celle d'un autre joueur."""
        user = member or ctx.author
        team_data = self.get_user_team(user.id)
        if not team_data:
            # Construire un message différent selon que la cible est un autre membre ou l'auteur.
            if member:
                msg = "Ce joueur n'a pas encore défini d'équipe."
            else:
                msg = "Vous n'avez pas encore défini d'équipe."
            return await ctx.send(f"{msg} (`!team set ...`)")
        
        embed = discord.Embed(title=f"Équipe PvP de {user.display_name}", color=user.color)
        for i, card_id in enumerate(team_data):
            card_info = self.get_character_by_card_id(card_id)
            embed.add_field(name=f"Slot {i+1}", value=f"**{card_info[2]}** ({card_info[3]}) - `{card_id}`", inline=False)
        await ctx.send(embed=embed)

    @commands.command(name="duel")
    async def duel(self, ctx, target: discord.Member):
        """Lance un défi en duel à un autre joueur."""
        challenger = ctx.author
        if target == challenger or target.bot:
            return await ctx.send("❌ Vous ne pouvez pas vous défier vous-même ou un bot.")

        # Vérifier si les deux joueurs ont une équipe
        challenger_team = self.get_user_team(challenger.id)
        target_team = self.get_user_team(target.id)
        if not challenger_team: return await ctx.send(f"❌ Vous devez définir une équipe avec `!team set` avant de lancer un duel.")
        if not target_team: return await ctx.send(f"❌ {target.display_name} n'a pas encore d'équipe définie.")

        # Demande de confirmation
        view = discord.ui.View(timeout=60)
        async def on_confirm(interaction):
            if interaction.user != target:
                return await interaction.response.send_message("Ce n'est pas votre défi.", ephemeral=True)
            # Démarrer le duel
            await interaction.response.defer()
            await interaction.message.delete()
            await self.start_duel_instance(ctx, challenger, target, challenger_team, target_team)
        confirm_button = discord.ui.Button(label="Accepter le Duel", style=discord.ButtonStyle.success)
        confirm_button.callback = on_confirm
        view.add_item(confirm_button)
        await ctx.send(f"{target.mention}, {challenger.mention} vous défie en duel ! Acceptez-vous ?", view=view)

    # --- Fonctions logiques pour le duel ---
    def get_user_team(self, user_id):
        self.gacha_cur.execute("SELECT card_id_1, card_id_2, card_id_3 FROM pvp_teams WHERE user_id = ?", (user_id,))
        return self.gacha_cur.fetchone()

    def get_user_rank(self, user_id):
        self.gacha_cur.execute("SELECT rank_points FROM user_profiles WHERE user_id = ?", (user_id,))
        res = self.gacha_cur.fetchone()
        points = res[0] if res else 1000
        self.gacha_cur.execute("SELECT name, icon_url FROM pvp_ranks WHERE min_points <= ? ORDER BY min_points DESC LIMIT 1", (points,))
        rank_data = self.gacha_cur.fetchone()
        return rank_data[0], points, rank_data[1]

    def create_duel_embed(self, view: DuelView):
        """Crée l'embed principal pour le duel."""
        # Logique de création de barre de vie...
        def create_hp_bar(current, max_hp):
            percentage = current / max_hp
            bar = '▓' * int(percentage * 10) + '░' * (10 - int(percentage * 10))
            return f"`{bar}` {current}/{max_hp} HP"

        embed = discord.Embed(title="⚔️ DUEL EN COURS ⚔️", color=0xE74C3C)
        # Challenger (Joueur 1)
        challenger_hp_bar = create_hp_bar(view.hp[view.challenger.id], view.max_hp[view.challenger.id])
        embed.add_field(name=f"{view.challenger.display_name}", value=challenger_hp_bar, inline=True)
        # Target (Joueur 2)
        target_hp_bar = create_hp_bar(view.hp[view.target.id], view.max_hp[view.target.id])
        embed.add_field(name=f"{view.target.display_name}", value=target_hp_bar, inline=True)
        
        embed.add_field(name="\u200b", value="\u200b", inline=False) # Ligne vide
        
        # Log de combat
        log_text = "\n".join(view.log[-5:]) # Affiche les 5 derniers messages
        embed.add_field(name="Journal de Combat", value=f"```\n{log_text}\n```", inline=False)
        
        # Tour actuel
        current_player = self.bot.get_user(view.turn)
        embed.set_footer(text=f"C'est au tour de {current_player.display_name} d'attaquer.")
        return embed

    async def start_duel_instance(self, ctx, p1, p2, p1_team_ids, p2_team_ids):
        p1_team_data = [self.get_character_by_card_id(c) for c in p1_team_ids]
        p2_team_data = [self.get_character_by_card_id(c) for c in p2_team_ids]

        # Calcul des HP totaux basés sur la puissance des cartes
        p1_hp = sum(RARITY_POWER_MAP.get(card[3], 50) for card in p1_team_data) * 5
        p2_hp = sum(RARITY_POWER_MAP.get(card[3], 50) for card in p2_team_data) * 5

        view = DuelView(self, p1, p2, p1_team_data, p2_team_data, p1_hp, p2_hp)
        embed = self.create_duel_embed(view)
        message = await ctx.send(embed=embed, view=view)
        view.message = message

    async def _end_duel(self, winner, loser, view: DuelView):
        """Termine le duel, calcule les PC et met à jour l'embed."""
        view.stop() # Arrête la View et désactive les boutons
        for item in view.children:
            item.disabled = True
        
        # Calcul du changement de PC (Elo simplifié)
        winner_rank, winner_points, _ = self.get_user_rank(winner.id)
        loser_rank, loser_points, _ = self.get_user_rank(loser.id)
        
        elo_k = 32 # Facteur d'ajustement
        winner_expected = 1 / (1 + 10 ** ((loser_points - winner_points) / 400))
        loser_expected = 1 - winner_expected
        
        winner_new_points = round(winner_points + elo_k * (1 - winner_expected))
        loser_new_points = round(loser_points + elo_k * (0 - loser_expected))
        
        points_gained = winner_new_points - winner_points
        points_lost = loser_points - loser_new_points

        # Mise à jour dans la BDD
        self.gacha_cur.execute("UPDATE user_profiles SET rank_points = ? WHERE user_id = ?", (winner_new_points, winner.id))
        self.gacha_cur.execute("UPDATE user_profiles SET rank_points = ? WHERE user_id = ?", (loser_new_points, loser.id))
        self.gachaeco_db.commit()

        final_embed = view.message.embeds[0]
        final_embed.color = 0x2ECC71
        final_embed.title = "FIN DU DUEL"
        final_embed.set_footer(text=f"{winner.display_name} gagne {points_gained} PC ! | {loser.display_name} perd {points_lost} PC.")
        await view.message.edit(embed=final_embed, view=view)

    @commands.command()
    async def profile(self, ctx, member: discord.Member = None):
        """Affiche le profil gacha d'un joueur, incluant le rang PvP."""
        user = member or ctx.author
        user_id = user.id
        self.gacha_cur.execute("INSERT OR IGNORE INTO user_profiles (user_id) VALUES (?)", (user_id,))
        self.gachaeco_db.commit()

        balance = self.get_balance(user_id)
        self.gacha_cur.execute("SELECT COUNT(*), COUNT(DISTINCT character_id) FROM user_inventory WHERE user_id = ?", (user_id,))
        total_cards, unique_cards = self.gacha_cur.fetchone()
        self.gacha_cur.execute("SELECT favorite_card_id, title FROM user_profiles WHERE user_id = ?", (user_id,))
        fav_card_id, title = self.gacha_cur.fetchone()
        
        # NOUVEAU : Récupérer le rang
        rank_name, rank_points, rank_icon = self.get_user_rank(user_id)

        embed = discord.Embed(title=f"Profil de {user.display_name}", color=user.color)
        embed.set_thumbnail(url=rank_icon) # Utilise l'icône du rang comme thumbnail
        
        embed.add_field(name=f"🏆 Rang : {rank_name}", value=f"**{rank_points} PC**", inline=False)
        embed.add_field(name="💰 Pièces", value=f"{balance} 🪙", inline=True)
        embed.add_field(name="🃏 Total Cartes", value=str(total_cards), inline=True)
        embed.add_field(name="📚 Collection Unique", value=str(unique_cards), inline=True)
        # NOUVEAU : afficher le nombre de trades acceptés pour le joueur
        self.gacha_cur.execute("SELECT COUNT(*) FROM trade_offers WHERE status = 'accepted' AND (offerer_id = ? OR receiver_id = ?)", (user_id, user_id))
        trade_count = self.gacha_cur.fetchone()[0]
        embed.add_field(name="🔁 Trades", value=str(trade_count), inline=True)
        # NOUVEAU : afficher le nombre de cartes avec bordures spéciales
        self.gacha_cur.execute("SELECT COUNT(*), COUNT(DISTINCT border) FROM user_inventory WHERE user_id = ? AND border IS NOT NULL", (user_id,))
        count_borders, unique_borders = self.gacha_cur.fetchone()
        embed.add_field(name="🎨 Bordures", value=f"{count_borders} cartes\n{unique_borders} styles", inline=True)
        if title:
            embed.add_field(name="Titre Honorifique", value=title, inline=False)
        if fav_card_id:
            fav_card = self.get_character_by_card_id(fav_card_id)
            if fav_card:
                embed.add_field(name="Carte Favorite", value=f"**{fav_card[2]}** ({fav_card[3]}) - `{fav_card_id}`", inline=False)
                embed.set_image(url=fav_card[5])
        else: embed.add_field(name="Carte Favorite", value="Aucune carte définie. Utilisez `!setfav <id>`.", inline=False)
        await ctx.send(embed=embed)

    async def _handle_boss_defeat(self, ctx, boss_id):
        """Gère la défaite du boss et la distribution du butin."""
        boss_info = RAID_BOSSES[boss_id]
        self.gacha_cur.execute("DELETE FROM active_raids WHERE raid_id = 1")

        embed = discord.Embed(title=f"VICTOIRE ! {boss_info[0]} a été vaincu !", color=0x00FF00)
        embed.set_image(url="https://i.gifer.com/DBI.gif") # GIF de victoire
        await ctx.send("@everyone", embed=embed)

        # Récupérer les participants et leurs dégâts
        self.gacha_cur.execute("SELECT user_id, total_damage_dealt FROM raid_participants ORDER BY total_damage_dealt DESC")
        participants = self.gacha_cur.fetchall()
        
        if not participants: return

        # Distribution du butin
        loot_summary = []
        
        # Top 3
        top_bonuses = {0: 20000, 1: 10000, 2: 5000}
        for i, (user_id, damage_dealt) in enumerate(participants[:3]):
            bonus = top_bonuses.get(i, 0)
            self.update_balance(user_id, bonus)
            user_name = await self._get_user_display_name(user_id)
            loot_summary.append(f"🏅 **Top {i+1} : {user_name}** - `{damage_dealt:,}` dégâts (+{bonus:,} 🪙)")
        
        # Coup fatal (le dernier attaquant)
        final_blow_bonus = 2500
        self.update_balance(ctx.author.id, final_blow_bonus)
        loot_summary.append(f"☠️ **Coup Fatal : {ctx.author.display_name}** (+{final_blow_bonus:,} 🪙)")

        # Récompense de participation
        participation_reward = 1000
        for user_id, _ in participants:
            self.update_balance(user_id, participation_reward)
        
        loot_embed = discord.Embed(title="📜 Butin de Raid - Tableau des Récompenses", color=0x00FF00)
        loot_embed.description = "\n".join(loot_summary)
        loot_embed.add_field(name="Récompense pour tous les participants", value=f"Chaque combattant reçoit **{participation_reward:,}** pièces ! Bravo à tous !", inline=False)

        await ctx.send(embed=loot_embed)
        self.gachaeco_db.commit()

    async def _get_user_display_name(self, user_id):
        """Récupère le display name d'un utilisateur, même s'il n'est pas en cache."""
        user = self.bot.get_user(user_id)
        if user is not None:
            return user.display_name
        try:
            user = await self.bot.fetch_user(user_id)
        except Exception:
            return f"Utilisateur #{user_id}"
        return user.display_name
    # --- DEBUT DES METHODES UTILITAIRES ---
    
    def get_last_roll(self, user_id):
        self.gacha_cur.execute("SELECT last_roll FROM cooldowns WHERE user_id = ?", (user_id,))
        res = self.gacha_cur.fetchone()
        return datetime.fromisoformat(res[0]) if res and res[0] else None

    def set_last_roll(self, user_id):
        now = datetime.now().isoformat()
        # Assure que la ligne existe avant la mise à jour
        self.gacha_cur.execute("INSERT OR IGNORE INTO cooldowns (user_id) VALUES (?)", (user_id,))
        self.gacha_cur.execute("UPDATE cooldowns SET last_roll = ? WHERE user_id = ?", (now, user_id))
        self.gachaeco_db.commit()

    def get_last_multiroll(self, user_id):
        self.gacha_cur.execute("SELECT last_multiroll FROM cooldowns WHERE user_id = ?", (user_id,))
        res = self.gacha_cur.fetchone()
        return datetime.fromisoformat(res[0]) if res and res[0] else None

    def set_last_multiroll(self, user_id):
        now = datetime.now().isoformat()
        # Assure que la ligne existe avant la mise à jour pour éviter les échecs silencieux
        self.gacha_cur.execute("INSERT OR IGNORE INTO cooldowns (user_id) VALUES (?)", (user_id,))
        self.gacha_cur.execute("UPDATE cooldowns SET last_multiroll = ? WHERE user_id = ?", (now, user_id))
        self.gachaeco_db.commit()

    # ======== Gestion du cooldown du package ========
    def get_last_package(self, user_id):
        """
        Renvoie la date du dernier package utilisé par l'utilisateur. Si aucune donnée n'existe, retourne None.
        """
        self.gacha_cur.execute("SELECT last_package FROM cooldowns WHERE user_id = ?", (user_id,))
        res = self.gacha_cur.fetchone()
        return datetime.fromisoformat(res[0]) if res and res[0] else None

    def set_last_package(self, user_id):
        """
        Met à jour la date du dernier package pour l'utilisateur. Crée l'entrée si nécessaire.
        """
        now = datetime.now().isoformat()
        # S'assure qu'une ligne existe
        self.gacha_cur.execute("INSERT OR IGNORE INTO cooldowns (user_id) VALUES (?)", (user_id,))
        self.gacha_cur.execute("UPDATE cooldowns SET last_package = ? WHERE user_id = ?", (now, user_id))
        self.gachaeco_db.commit()

    def get_pity_info(self, user_id):
        self.gacha_cur.execute("SELECT rolls_since_ssr, boost_points FROM pity WHERE user_id = ?", (user_id,))
        result = self.gacha_cur.fetchone()
        return (result[0], result[1]) if result else (0, 0)
        
    def add_to_inventory(self, user_id, character_id, card_id, print_number=None, border_id=None):
        """
        Ajoute une carte à l'inventaire de l'utilisateur.

        Args:
            user_id (int): identifiant du joueur
            character_id (int): identifiant du personnage tiré
            card_id (str): identifiant unique de la carte
            print_number (str|int|None): numéro d'impression à associer à la carte. Si None,
                le numéro est généré via le système de print
            border_id (str|None): identifiant de la bordure à appliquer. Si None, aucune
                bordure n'est enregistrée.

        Cette méthode assure que chaque carte possède un numéro d'impression. Les bordures
        spéciales sont optionnelles et stockées dans la colonne 'border'.
        """
        # Déterminer le numéro d'impression si non fourni
        if print_number is None:
            print_number = self.get_and_increment_print(character_id)
        # Construction de la requête d'insertion, incluant le champ border
        self.gacha_cur.execute(
            'INSERT INTO user_inventory (card_id, user_id, character_id, print_number, border) VALUES (?, ?, ?, ?, ?)',
            (card_id, user_id, character_id, print_number, border_id)
        )
        self.gachaeco_db.commit()
        return print_number

    def update_pity(self, user_id, rarity):
        # Réinitialiser le compteur de pity également pour les raretés très élevées comme MYTHIC
        if rarity in ("UR", "LR", "SCR", "POSTER", "DIVINE", "MYTHIC"):
            self.gacha_cur.execute('''INSERT OR REPLACE INTO pity (user_id, rolls_since_ssr, boost_points)
                           VALUES (?, 0, COALESCE((SELECT boost_points FROM pity WHERE user_id = ?), 0) * 0.5)''',
                           (user_id, user_id))
        else:
            self.gacha_cur.execute('INSERT OR IGNORE INTO pity (user_id) VALUES (?)', (user_id,))
            self.gacha_cur.execute('UPDATE pity SET rolls_since_ssr = rolls_since_ssr + 1 WHERE user_id = ?', (user_id,))
        self.gachaeco_db.commit()
    
    def get_random_character(self, rarity):
        self.gacha_cur.execute('SELECT id, name, rarity, series, image_url FROM characters WHERE rarity = ? ORDER BY RANDOM() LIMIT 1', (rarity,))
        return self.gacha_cur.fetchone()
        
    def get_character_by_card_id(self, card_id):
        self.gacha_cur.execute('''SELECT ui.card_id, ui.user_id, c.name, c.rarity, c.series, c.image_url,
                       strftime('%d/%m/%Y', ui.obtained_at), ui.is_favorite
                       FROM user_inventory ui JOIN characters c ON ui.character_id = c.id
                       WHERE ui.card_id = ?''', (card_id.upper(),))
        return self.gacha_cur.fetchone()

    # ======== Gestion des fragments ========
    def get_fragments(self, user_id):
        """
        Retourne le nombre de fragments que possède l'utilisateur. Initialise l'entrée si nécessaire.
        """
        self.gacha_cur.execute('INSERT OR IGNORE INTO user_fragments (user_id) VALUES (?)', (user_id,))
        self.gachaeco_db.commit()
        self.gacha_cur.execute('SELECT fragments FROM user_fragments WHERE user_id = ?', (user_id,))
        row = self.gacha_cur.fetchone()
        return row[0] if row else 0

    def add_fragments(self, user_id, amount):
        """
        Ajoute ou retire des fragments pour l'utilisateur.
        """
        self.gacha_cur.execute('INSERT OR IGNORE INTO user_fragments (user_id) VALUES (?)', (user_id,))
        self.gacha_cur.execute('UPDATE user_fragments SET fragments = fragments + ? WHERE user_id = ?', (amount, user_id))
        self.gachaeco_db.commit()

    # ======== Gestion des expéditions ========
    def get_active_expedition(self, user_id):
        self.gacha_cur.execute(
            'SELECT difficulty, ends_at, reward_coins, reward_fragments, streak FROM expeditions WHERE user_id = ?',
            (user_id,),
        )
        row = self.gacha_cur.fetchone()
        if not row:
            return None

        difficulty, ends_at_raw, reward_coins, reward_fragments, stored_streak = row
        try:
            ends_at = datetime.fromisoformat(ends_at_raw)
        except ValueError:
            ends_at = datetime.now(timezone.utc)

        ready = datetime.now(timezone.utc) >= ends_at
        return {
            "difficulty": difficulty,
            "ends_at": ends_at,
            "reward_coins": reward_coins,
            "reward_fragments": reward_fragments,
            "streak": stored_streak or 0,
            "ready": ready,
        }

    def get_expedition_streak(self, user_id):
        self.gacha_cur.execute(
            "SELECT outcome FROM expedition_history WHERE user_id = ? ORDER BY history_id DESC LIMIT 15",
            (user_id,),
        )
        streak = 0
        for (outcome,) in self.gacha_cur.fetchall():
            if outcome == "success":
                streak += 1
            else:
                break
        return streak

    def start_expedition(self, user_id, difficulty):
        difficulty = difficulty.lower()
        if difficulty not in EXPEDITION_CONFIG:
            raise ValueError("unknown_difficulty")

        config = EXPEDITION_CONFIG[difficulty]
        now = datetime.now(timezone.utc)
        ends_at = now + config["duration"]
        reward_coins = random.randint(*config["coins"])
        reward_fragments = random.randint(*config["fragments"])
        streak = self.get_expedition_streak(user_id)

        self.gacha_cur.execute('DELETE FROM expeditions WHERE user_id = ?', (user_id,))
        self.gacha_cur.execute(
            'INSERT INTO expeditions (user_id, difficulty, ends_at, reward_coins, reward_fragments, streak) VALUES (?, ?, ?, ?, ?, ?)',
            (user_id, difficulty, ends_at.isoformat(), reward_coins, reward_fragments, streak),
        )
        self.gachaeco_db.commit()

        return {
            "difficulty": difficulty,
            "config": config,
            "ends_at": ends_at,
            "reward_coins": reward_coins,
            "reward_fragments": reward_fragments,
            "streak": streak,
            "started_at": now,
            "ready": False,
        }

    def complete_expedition(self, user_id):
        expedition = self.get_active_expedition(user_id)
        if not expedition:
            return None

        if not expedition["ready"]:
            return {"pending": True, "expedition": expedition}

        difficulty = expedition["difficulty"]
        config = EXPEDITION_CONFIG.get(difficulty)
        if not config:
            self.gacha_cur.execute('DELETE FROM expeditions WHERE user_id = ?', (user_id,))
            self.gachaeco_db.commit()
            return None

        streak_before = expedition.get("streak", 0)
        streak_bonus = min(streak_before * 0.05, 0.20)
        success_chance = min(config["success"] + streak_bonus, 0.97)
        success = random.random() <= success_chance

        now = datetime.now(timezone.utc)
        reward_coins = expedition["reward_coins"] if success else max(25, expedition["reward_coins"] // 4)
        reward_fragments = expedition["reward_fragments"] if success else max(1, expedition["reward_fragments"] // 3)

        if success:
            self.update_balance(user_id, reward_coins)
            self.add_fragments(user_id, reward_fragments)
        else:
            # Consolation récompensée mais réduite
            self.update_balance(user_id, reward_coins)
            if reward_fragments:
                self.add_fragments(user_id, reward_fragments)

        self.gacha_cur.execute(
            'INSERT INTO expedition_history (user_id, difficulty, completed_at, reward_coins, reward_fragments, outcome) VALUES (?, ?, ?, ?, ?, ?)',
            (user_id, difficulty, now.isoformat(), reward_coins, reward_fragments, "success" if success else "failure"),
        )
        self.gacha_cur.execute('DELETE FROM expeditions WHERE user_id = ?', (user_id,))
        self.gachaeco_db.commit()

        streak_after = streak_before + 1 if success else 0
        return {
            "pending": False,
            "success": success,
            "reward_coins": reward_coins,
            "reward_fragments": reward_fragments,
            "difficulty": difficulty,
            "config": config,
            "chance": success_chance,
            "streak_before": streak_before,
            "streak_after": streak_after,
            "completed_at": now,
        }

    # ======== Gestion des numéros d'impression ========
    def get_and_increment_print(self, character_id):
        """
        Retourne le prochain numéro d'impression pour un personnage donné et incrémente le compteur.

        Chaque personnage possède son propre compteur d'impression dans la table print_counters. Lorsqu'une carte
        est tirée, le compteur est utilisé pour générer un numéro unique entre 1 et 1000. Si le compteur
        dépasse 1000, la fonction renvoie 'X' et n'incrémente plus le compteur. Ce numéro est stocké dans
        la colonne print_number de la table user_inventory.
        """
        # S'assurer que le compteur existe
        self.gacha_cur.execute("INSERT OR IGNORE INTO print_counters (character_id) VALUES (?)", (character_id,))
        self.gacha_cur.execute("SELECT next_print FROM print_counters WHERE character_id = ?", (character_id,))
        row = self.gacha_cur.fetchone()
        next_print = row[0] if row else 1
        # Déterminer le numéro à retourner
        if next_print > 1000:
            print_label = "X"
        else:
            print_label = str(next_print)
        # Incrémenter le compteur uniquement si on est < 1000
        if next_print <= 1000:
            self.gacha_cur.execute("UPDATE print_counters SET next_print = next_print + 1 WHERE character_id = ?", (character_id,))
        self.gachaeco_db.commit()
        return print_label

    # ======== Gestion du mode Sugoroku ========
    def get_sugoroku_position(self, user_id):
        self.gacha_cur.execute('INSERT OR IGNORE INTO sugoroku_progress (user_id) VALUES (?)', (user_id,))
        self.gachaeco_db.commit()
        self.gacha_cur.execute('SELECT position FROM sugoroku_progress WHERE user_id = ?', (user_id,))
        row = self.gacha_cur.fetchone()
        return row[0] if row else 0

    def advance_sugoroku(self, user_id, steps=1, threshold=10):
        """
        Avance la position de l'utilisateur de 'steps' cases. Si le seuil est atteint ou dépassé, remet la position à 0
        et retourne True. Retourne (completed, nouvelle_position, seuil).
        """
        pos = self.get_sugoroku_position(user_id)
        new_pos = pos + steps
        completed = False
        if new_pos >= threshold:
            new_pos = 0
            completed = True
        self.gacha_cur.execute('UPDATE sugoroku_progress SET position = ? WHERE user_id = ?', (new_pos, user_id))
        self.gachaeco_db.commit()
        return completed, new_pos, threshold

    # ======== Gestion des pools du gacha package ========
    def get_package_pool(self, user_id):
        """Renvoie la liste des IDs de personnages du pool package de l'utilisateur ou None si inexistant."""
        self.gacha_cur.execute('SELECT pool_ids FROM package_pools WHERE user_id = ?', (user_id,))
        row = self.gacha_cur.fetchone()
        if not row or not row[0]:
            return None
        return row[0].split(',') if row[0] else []

    def set_package_pool(self, user_id, pool_list):
        pool_str = ','.join(pool_list)
        self.gacha_cur.execute('INSERT OR REPLACE INTO package_pools (user_id, pool_ids) VALUES (?, ?)', (user_id, pool_str))
        self.gachaeco_db.commit()

    def user_owns_card(self, user_id, card_id):
        self.gacha_cur.execute('SELECT 1 FROM user_inventory WHERE user_id = ? AND card_id = ?', (user_id, card_id.upper()))
        return self.gacha_cur.fetchone() is not None

    def toggle_favorite_card(self, user_id, card_id):
        self.gacha_cur.execute('UPDATE user_inventory SET is_favorite = NOT is_favorite WHERE user_id = ? AND card_id = ?', (user_id, card_id.upper()))
        self.gachaeco_db.commit()
        self.gacha_cur.execute('SELECT is_favorite FROM user_inventory WHERE user_id = ? AND card_id = ?', (user_id, card_id.upper()))
        return bool(self.gacha_cur.fetchone()[0])
        
    def check_balance(self, user_id, amount):
        return self.get_balance(user_id) >= amount

    def update_balance(self, user_id, amount):
        self.gacha_cur.execute('INSERT OR IGNORE INTO gachaeco (user_id) VALUES (?)', (user_id,))
        self.gacha_cur.execute('UPDATE gachaeco SET balance = balance + ? WHERE user_id = ?', (amount, user_id))
        self.gachaeco_db.commit()

    def get_balance(self, user_id):
        self.gacha_cur.execute("SELECT balance FROM gachaeco WHERE user_id = ?", (user_id,))
        res = self.gacha_cur.fetchone()
        return res[0] if res else 0
        
    def get_last_daily(self, user_id):
        self.gacha_cur.execute("SELECT last_daily FROM cooldowns WHERE user_id = ?", (user_id,))
        res = self.gacha_cur.fetchone()
        return datetime.fromisoformat(res[0]) if res and res[0] else None

    def set_last_daily(self, user_id):
        now = datetime.now().isoformat()
        # Insère une nouvelle ligne si nécessaire avant de mettre à jour
        self.gacha_cur.execute("INSERT OR IGNORE INTO cooldowns (user_id) VALUES (?)", (user_id,))
        self.gacha_cur.execute("UPDATE cooldowns SET last_daily = ? WHERE user_id = ?", (now, user_id))
        self.gachaeco_db.commit()
    
    async def add_pagination_controls(self, message, pages, user):
        await message.add_reaction("⬅️")
        await message.add_reaction("➡️")
        current_page = 0
        def check(reaction, u):
            return u == user and str(reaction.emoji) in ["⬅️", "➡️"] and reaction.message.id == message.id
        while True:
            try:
                reaction, u = await self.bot.wait_for("reaction_add", timeout=120.0, check=check)
                if str(reaction.emoji) == "➡️" and current_page < len(pages) - 1: current_page += 1
                elif str(reaction.emoji) == "⬅️" and current_page > 0: current_page -= 1
                await message.edit(embed=pages[current_page])
                await message.remove_reaction(reaction.emoji, u)
            except asyncio.TimeoutError:
                await message.clear_reactions()
                break

    @commands.Cog.listener()
    async def on_command_error(self, ctx, error):
        """Intercepte les erreurs des commandes pour aider au débogage.

        Cette méthode capture toutes les exceptions non traitées lors de l'exécution des commandes
        et envoie un message d'erreur à l'utilisateur tout en affichant la trace complète dans
        la console. Cela permet d'identifier plus facilement les problèmes qui surviennent
        silencieusement sans logs Discord.
        """
        import traceback
        # Afficher la trace complète dans la sortie standard du bot
        traceback.print_exception(type(error), error, error.__traceback__)
        # Envoyer un message clair à l'utilisateur
        try:
            await ctx.send(f"❌ Une erreur est survenue : {error}")
        except Exception:
            # Si l'envoi échoue (ex. DM), ignorer
            pass
    
    # =======================
    # Système de Trade
    # =======================
    @commands.command(name="tradeoffer")
    async def trade_offer(self, ctx, offered_card_id: str, requested_card_id: str, member: discord.Member):
        """Crée une offre d'échange entre vous et un autre joueur.

        Usage : `!tradeoffer <ma_carte_id> <carte_voulue_id> @joueur`.
        La commande vérifie que votre carte vous appartient et que la carte demandée
        appartient au joueur ciblé. Une entrée est ensuite ajoutée dans la table trade_offers.
        """
        offerer_id = ctx.author.id
        receiver_id = member.id
        # Normaliser les identifiants de cartes en majuscules
        offered_card_id = offered_card_id.upper()
        requested_card_id = requested_card_id.upper()
        # Empêcher d'offrir ou de demander la même carte
        if offered_card_id == requested_card_id:
            return await ctx.send("❌ Vous ne pouvez pas échanger une carte contre elle-même.")
        # Vérifier que l'offrant possède bien la carte proposée
        self.gacha_cur.execute("SELECT user_id FROM user_inventory WHERE card_id = ?", (offered_card_id,))
        row_offered = self.gacha_cur.fetchone()
        if not row_offered or row_offered[0] != offerer_id:
            return await ctx.send("❌ Vous ne possédez pas cette carte ou elle n'existe pas.")
        # Vérifier que le receveur possède bien la carte demandée
        self.gacha_cur.execute("SELECT user_id FROM user_inventory WHERE card_id = ?", (requested_card_id,))
        row_requested = self.gacha_cur.fetchone()
        if not row_requested or row_requested[0] != receiver_id:
            return await ctx.send("❌ Le joueur ciblé ne possède pas la carte demandée, ou celle-ci n'existe pas.")
        # Créer l'offre dans la base de données
        self.gacha_cur.execute(
            "INSERT INTO trade_offers (offerer_id, receiver_id, offered_card_id, requested_card_id, status) VALUES (?, ?, ?, ?, 'pending')",
            (offerer_id, receiver_id, offered_card_id, requested_card_id)
        )
        trade_id = self.gacha_cur.lastrowid
        self.gachaeco_db.commit()
        # Informer les joueurs
        await ctx.send(f"💼 Offre d'échange créée (# {trade_id}). {member.mention}, utilisez `!tradeaccept {trade_id}` pour accepter ou `!tradecancel {trade_id}` pour annuler.")

    @commands.command(name="tradeaccept")
    async def trade_accept(self, ctx, trade_id: int):
        """Accepte une offre d'échange.

        Usage : `!tradeaccept <trade_id>`.
        Seul le joueur receveur peut accepter l'offre. Les cartes sont échangées et
        l'offre est marquée comme acceptée.
        """
        user_id = ctx.author.id
        # Récupérer l'offre
        self.gacha_cur.execute("SELECT trade_id, offerer_id, receiver_id, offered_card_id, requested_card_id, status FROM trade_offers WHERE trade_id = ?", (trade_id,))
        trade = self.gacha_cur.fetchone()
        if not trade:
            return await ctx.send("❌ Aucune offre avec cet identifiant.")
        _, offerer_id, receiver_id, offered_card_id, requested_card_id, status = trade
        if status != 'pending':
            return await ctx.send("❌ Cette offre n'est plus disponible.")
        if user_id != receiver_id:
            return await ctx.send("❌ Seul le joueur ciblé peut accepter cette offre.")
        # Vérifier que les cartes appartiennent toujours aux joueurs appropriés
        self.gacha_cur.execute("SELECT user_id FROM user_inventory WHERE card_id = ?", (offered_card_id,))
        offered_owner_row = self.gacha_cur.fetchone()
        self.gacha_cur.execute("SELECT user_id FROM user_inventory WHERE card_id = ?", (requested_card_id,))
        requested_owner_row = self.gacha_cur.fetchone()
        if not offered_owner_row or offered_owner_row[0] != offerer_id or not requested_owner_row or requested_owner_row[0] != receiver_id:
            return await ctx.send("❌ L'une des cartes n'appartient plus au joueur indiqué. L'offre est annulée.")
        # Échanger les cartes : assigner la carte offerte au receveur et la carte demandée à l'offrant
        self.gacha_cur.execute("UPDATE user_inventory SET user_id = ? WHERE card_id = ?", (receiver_id, offered_card_id))
        self.gacha_cur.execute("UPDATE user_inventory SET user_id = ? WHERE card_id = ?", (offerer_id, requested_card_id))
        # Mettre à jour le statut de l'offre
        now = datetime.now().isoformat()
        self.gacha_cur.execute("UPDATE trade_offers SET status = 'accepted', updated_at = ? WHERE trade_id = ?", (now, trade_id))
        self.gachaeco_db.commit()
        # Envoyer les confirmations
        offerer_user = self.bot.get_user(offerer_id)
        receiver_user = ctx.author
        await ctx.send(f"✅ Échange effectué entre {offerer_user.mention} et {receiver_user.mention} !")
        try:
            await offerer_user.send(f"Votre échange (offre #{trade_id}) a été accepté par {receiver_user.display_name}.")
        except Exception:
            pass

    @commands.command(name="tradecancel")
    async def trade_cancel(self, ctx, trade_id: int):
        """Annule une offre d'échange.

        Usage : `!tradecancel <trade_id>`.
        Seul le joueur ayant émis l'offre peut l'annuler.
        """
        user_id = ctx.author.id
        self.gacha_cur.execute("SELECT offerer_id, status FROM trade_offers WHERE trade_id = ?", (trade_id,))
        row = self.gacha_cur.fetchone()
        if not row:
            return await ctx.send("❌ Aucune offre avec cet identifiant.")
        offerer_id, status = row
        if status != 'pending':
            return await ctx.send("❌ Cette offre n'est plus active et ne peut pas être annulée.")
        if offerer_id != user_id:
            return await ctx.send("❌ Vous n'êtes pas l'auteur de cette offre.")
        # Annuler l'offre
        now = datetime.now().isoformat()
        self.gacha_cur.execute("UPDATE trade_offers SET status = 'cancelled', updated_at = ? WHERE trade_id = ?", (now, trade_id))
        self.gachaeco_db.commit()
        await ctx.send(f"❌ Offre #{trade_id} annulée.")

    # =======================
    # Système de Marché
    # =======================
    @commands.command(name="marketsell")
    async def market_sell(self, ctx, card_id: str, price: int, currency: str = 'coins'):
        """Met en vente une carte sur le marché.

        Usage : `!marketsell <card_id> <prix> [monnaie]`. La monnaie peut être 'coins' ou 'fragments'.
        """
        seller_id = ctx.author.id
        card_id = card_id.upper()
        # Vérifier l'appartenance de la carte
        self.gacha_cur.execute("SELECT user_id FROM user_inventory WHERE card_id = ?", (card_id,))
        row = self.gacha_cur.fetchone()
        if not row or row[0] != seller_id:
            return await ctx.send("❌ Cette carte ne vous appartient pas.")
        # Vérifier si déjà listée
        self.gacha_cur.execute("SELECT listing_id FROM market_listings WHERE card_id = ? AND active = 1", (card_id,))
        if self.gacha_cur.fetchone():
            return await ctx.send("❌ Cette carte est déjà en vente.")
        # Vérifier la monnaie
        currency = currency.lower()
        if currency not in ('coins', 'fragments'):
            return await ctx.send("❌ Monnaie invalide. Utilisez 'coins' ou 'fragments'.")
        # Insérer l'annonce
        self.gacha_cur.execute(
            "INSERT INTO market_listings (seller_id, card_id, price, currency, active) VALUES (?, ?, ?, ?, 1)",
            (seller_id, card_id, price, currency)
        )
        listing_id = self.gacha_cur.lastrowid
        self.gachaeco_db.commit()
        await ctx.send(f"📦 Carte listée avec succès (Annonce #{listing_id}). Prix : {price} {currency}.")

    @commands.command(name="marketbuy")
    async def market_buy(self, ctx, listing_id: int):
        """Achète une carte mise en vente sur le marché.

        Usage : `!marketbuy <listing_id>`
        """
        buyer_id = ctx.author.id
        # Récupérer l'annonce
        self.gacha_cur.execute("SELECT listing_id, seller_id, card_id, price, currency, active FROM market_listings WHERE listing_id = ?", (listing_id,))
        listing = self.gacha_cur.fetchone()
        if not listing or listing[5] != 1:
            return await ctx.send("❌ Cette annonce n'existe pas ou n'est plus active.")
        _, seller_id, card_id, price, currency, _ = listing
        if seller_id == buyer_id:
            return await ctx.send("❌ Vous ne pouvez pas acheter votre propre carte.")
        # Vérifier que le vendeur possède toujours la carte
        self.gacha_cur.execute("SELECT user_id FROM user_inventory WHERE card_id = ?", (card_id,))
        owner_row = self.gacha_cur.fetchone()
        if not owner_row or owner_row[0] != seller_id:
            return await ctx.send("❌ Le vendeur ne possède plus cette carte. L'annonce est retirée.")
        # Vérifier que l'acheteur a assez de monnaie
        if currency == 'coins':
            if not self.check_balance(buyer_id, price):
                return await ctx.send("❌ Vous n'avez pas assez de pièces.")
        else:  # fragments
            buyer_fragments = self.get_fragments(buyer_id)
            if buyer_fragments < price:
                return await ctx.send("❌ Vous n'avez pas assez de fragments.")
        # Retirer la monnaie à l'acheteur
        if currency == 'coins':
            self.update_balance(buyer_id, -price)
        else:
            self.add_fragments(buyer_id, -price)
        # Ajouter la monnaie (moins 10% de frais) au vendeur
        fee = int(price * 0.10)
        net_gain = price - fee
        if currency == 'coins':
            self.update_balance(seller_id, net_gain)
        else:
            self.add_fragments(seller_id, net_gain)
        # Transférer la carte
        self.gacha_cur.execute("UPDATE user_inventory SET user_id = ? WHERE card_id = ?", (buyer_id, card_id))
        # Désactiver l'annonce
        self.gacha_cur.execute("UPDATE market_listings SET active = 0 WHERE listing_id = ?", (listing_id,))
        self.gachaeco_db.commit()
        # Informer les utilisateurs
        seller_user = self.bot.get_user(seller_id)
        buyer_user = ctx.author
        await ctx.send(f"✅ {buyer_user.mention} a acheté la carte `{card_id}` pour {price} {currency} (frais 10%).")
        try:
            await seller_user.send(f"Votre carte `{card_id}` a été vendue à {buyer_user.display_name} pour {price} {currency} (frais 10%).")
        except Exception:
            pass

    @commands.command(name="market")
    async def market_list(self, ctx):
        """Affiche les cartes actuellement en vente sur le marché.

        Usage : `!market`
        """
        # Récupérer quelques annonces actives
        self.gacha_cur.execute("""
            SELECT ml.listing_id, ml.card_id, ml.price, ml.currency, ml.seller_id, c.name, c.rarity, c.series
            FROM market_listings ml
            JOIN user_inventory ui ON ml.card_id = ui.card_id
            JOIN characters c ON ui.character_id = c.id
            WHERE ml.active = 1
            ORDER BY ml.created_at ASC
            LIMIT 10
        """)
        listings = self.gacha_cur.fetchall()
        if not listings:
            return await ctx.send("🚫 Aucune carte n'est actuellement en vente.")
        embed = discord.Embed(title="🛒 Marché des cartes", description="Voici les cartes disponibles :", color=0x2ECC71)
        for listing in listings:
            listing_id, card_id, price, currency, seller_id, name, rarity, series = listing
            seller_user = self.bot.get_user(seller_id)
            seller_name = seller_user.display_name if seller_user else f"ID {seller_id}"
            currency_symbol = "🪙" if currency == 'coins' else "🔹"
            embed.add_field(
                name=f"#{listing_id} – {name} ({rarity})",
                value=f"Prix : {price} {currency_symbol}\nVendeur : {seller_name}\nID : `{card_id}`\nSérie : {series}",
                inline=False
            )
        await ctx.send(embed=embed)

    # =======================

async def setup(bot):
    await bot.add_cog(GachaSystem(bot))