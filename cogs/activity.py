import discord
from discord.ext import commands
import os
import json
import time
import logging
from pymongo import MongoClient

log = logging.getLogger(__name__)

mongo_client = None
mongo_db = None
mongo_col = None

ACTIVITY_FILE = 'data/bot_activity.json'

def load_activity():
    if mongo_col is not None:
        try:
            doc = mongo_col.find_one({"_id": ACTIVITY_FILE})
            if doc and "data" in doc:
                return doc["data"]
        except Exception:
            pass
    if not os.path.exists(ACTIVITY_FILE):
        os.makedirs(os.path.dirname(ACTIVITY_FILE), exist_ok=True)
        default = {"type": "watching", "name": "Kestabilan Server"}
        with open(ACTIVITY_FILE, 'w', encoding='utf-8') as f:
            json.dump(default, f)
        return default
    try:
        with open(ACTIVITY_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    except:
        return {"type": "watching", "name": "Kestabilan Server"}

def _write_activity_local(data):
    os.makedirs(os.path.dirname(ACTIVITY_FILE), exist_ok=True)
    with open(ACTIVITY_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=4)

def save_activity(data) -> bool:
    if mongo_col is not None:
        try:
            mongo_col.update_one(
                {"_id": ACTIVITY_FILE},
                {"$set": {"data": data, "updated_at": time.time()}},
                upsert=True
            )
        except Exception:
            log.exception("Gagal menyimpan activity ke MongoDB")
            return False
        try:
            _write_activity_local(data)
        except Exception:
            log.warning("Gagal menulis cermin activity lokal", exc_info=True)
        return True
    try:
        _write_activity_local(data)
        return True
    except Exception:
        log.exception("Gagal menyimpan activity lokal")
        return False

def _is_bot_owner(bot, user) -> bool:
    fn = getattr(bot, "is_bot_owner", None)
    if callable(fn):
        return bool(fn(user))
    if not user:
        return False
    return getattr(user, "id", None) == getattr(bot, "owner_id", None)

class CustomActModal(discord.ui.Modal, title="Set Activity Manual"):
    act_name = discord.ui.TextInput(label="Nama Activity", placeholder="Ketik teks activity...", max_length=100)

    def __init__(self, act_type, cog):
        super().__init__(custom_id="act_custom_modal")
        self.act_type = act_type
        self.cog = cog

    async def on_submit(self, interaction: discord.Interaction):
        if not _is_bot_owner(self.cog.bot, interaction.user):
            return await interaction.response.send_message(
                "❌ Hanya **Owner Bot** yang dapat mengubah activity bot.",
                ephemeral=True,
            )
        name = self.act_name.value.strip()
        if not name:
            return await interaction.response.send_message(
                "❌ Nama activity tidak boleh kosong.",
                ephemeral=True,
            )
        await self.cog.apply_activity(interaction, self.act_type, name)

class ActSelect(discord.ui.Select):
    def __init__(self, cog):
        self.cog = cog
        options = [
            discord.SelectOption(label="Watching Moderation All Server", value="watch_mod", emoji="👁️"),
            discord.SelectOption(label="Watching Kestabilan & Keamanan", value="watch_sec", emoji="🛡️"),
            discord.SelectOption(label="Watching Tingkah Laku Member", value="watch_mem", emoji="👀"),
            discord.SelectOption(label="Watching Anime Donghua", value="watch_anime", emoji="📺"),
            discord.SelectOption(label="Listening Spotify", value="list_spot", emoji="🎧"),
            discord.SelectOption(label="Listening Curhatan Member", value="list_curhat", emoji="👂"),
            discord.SelectOption(label="Listening Perintah Master Rhdevs", value="list_master", emoji="👑"),
            discord.SelectOption(label="Playing Roblox", value="play_rbx", emoji="🎮"),
            discord.SelectOption(label="Playing GTA Roleplay", value="play_gta", emoji="🚗"),
            discord.SelectOption(label="Playing Catur 4D", value="play_chess", emoji="♟️"),
            discord.SelectOption(label="Custom Playing...", value="custom_play", emoji="✏️"),
            discord.SelectOption(label="Custom Watching...", value="custom_watch", emoji="✏️"),
            discord.SelectOption(label="Custom Listening...", value="custom_list", emoji="✏️")
        ]
        super().__init__(placeholder="Pilih Activity Bot...", min_values=1, max_values=1, options=options, custom_id="act_select")

    async def callback(self, interaction: discord.Interaction):
        if not _is_bot_owner(self.cog.bot, interaction.user):
            return await interaction.response.send_message(
                "❌ Hanya **Owner Bot** yang dapat mengubah activity bot.",
                ephemeral=True,
            )
        val = self.values[0]
        presets = {
            "watch_mod": ("watching", "Moderation All Server"),
            "watch_sec": ("watching", "Kestabilan & Keamanan Server"),
            "watch_mem": ("watching", "Tingkah Laku Member"),
            "watch_anime": ("watching", "Anime Donghua"),
            "list_spot": ("listening", "Spotify"),
            "list_curhat": ("listening", "Curhatan Member"),
            "list_master": ("listening", "Perintah Master Rhdevs"),
            "play_rbx": ("playing", "Roblox"),
            "play_gta": ("playing", "GTA Roleplay"),
            "play_chess": ("playing", "Catur 4D")
        }

        if val in presets:
            act_type, act_name = presets[val]
            await self.cog.apply_activity(interaction, act_type, act_name)
        elif val == "custom_play":
            await interaction.response.send_modal(CustomActModal("playing", self.cog))
        elif val == "custom_watch":
            await interaction.response.send_modal(CustomActModal("watching", self.cog))
        elif val == "custom_list":
            await interaction.response.send_modal(CustomActModal("listening", self.cog))

class ActView(discord.ui.View):
    def __init__(self, cog):
        super().__init__(timeout=120)
        self.add_item(ActSelect(cog))

class PresenceHub(commands.Cog, name="Rich Presence & Status"):
    def __init__(self, bot):
        self.bot = bot

    async def apply_activity(self, interaction, act_type, act_name):
        if not interaction.response.is_done():
            await interaction.response.defer(ephemeral=True)
        if not _is_bot_owner(self.bot, interaction.user):
            return await interaction.followup.send(
                "❌ Hanya **Owner Bot** yang dapat mengubah activity bot.",
                ephemeral=True
            )
        old_data = load_activity()
        if not save_activity({"type": act_type, "name": act_name}):
            return await interaction.followup.send(
                "❌ Activity gagal disimpan, status bot tidak diubah. Silakan coba lagi.",
                ephemeral=True
            )
        try:
            if act_type == "watching":
                act_obj = discord.Activity(type=discord.ActivityType.watching, name=act_name)
            elif act_type == "listening":
                act_obj = discord.Activity(type=discord.ActivityType.listening, name=act_name)
            else:
                act_obj = discord.Game(name=act_name)

            await self.bot.change_presence(status=discord.Status.online, activity=act_obj)
        except Exception:
            log.exception("Failed to update bot activity presence")
            rolled_back = save_activity(old_data) if isinstance(old_data, dict) else False
            msg = (
                "❌ Activity tersimpan tapi tampilan status gagal diubah; data dikembalikan ke activity lama."
                if rolled_back
                else "❌ Activity tersimpan tapi tampilan status gagal diubah, dan pengembalian data lama juga gagal. Activity baru akan tampil setelah bot reconnect/restart."
            )
            return await interaction.followup.send(msg, ephemeral=True)

        await interaction.followup.send(
            f"✅ Status berhasil diupdate: **{act_type.capitalize()} {act_name}**",
            ephemeral=True
        )

    @commands.hybrid_command(name="act", aliases=["setact", "statusbot"], description="Atur status aktivitas dan presence bot (Khusus Owner)")
    @commands.check(lambda ctx: _is_bot_owner(ctx.bot, ctx.author))
    async def set_activity_cmd(self, ctx):
        embed = discord.Embed(
            title="⚙️ Pengaturan Activity Bot",
            description="Pilih status presence bot melalui menu dropdown di bawah ini. Jika memilih *Custom*, form isian akan muncul.",
            color=0x3498DB
        )
        if getattr(ctx, "interaction", None):
            await ctx.send(embed=embed, view=ActView(self), ephemeral=True)
        else:
            if ctx.message:
                try:
                    await ctx.message.delete()
                except (discord.Forbidden, discord.NotFound):
                    pass
            await ctx.send(embed=embed, view=ActView(self))

async def setup(bot):
    global mongo_client, mongo_db, mongo_col
    mongo_client = getattr(bot, 'mongo_client', None)
    if mongo_client:
        mongo_db = mongo_client["reSwan"]
        mongo_col = mongo_db["bot_data"]
    await bot.add_cog(PresenceHub(bot))
