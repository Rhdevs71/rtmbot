from .common import *
from .views import *


class EntertainmentCoreMixin:
    def __init__(self, bot):
        self.bot = bot
        self.mongo_client = getattr(bot, "mongo_client", None)
        if self.mongo_client:
            self.db = self.mongo_client["reSwan"]
            self.col = self.db["prank_nicknames"]
            self.confess_col = self.db["confession_settings"]
        else:
            self.db = None
            self.col = None
            self.confess_col = None
        self.hewan_lucu = [
            "Ayam", "Kelinci", "Kucing", "Anjing", "Bebek", "Beruang", "Koala", "Kancil",
            "Tupai", "Katak", "Burung", "Domba", "Sapi", "Kuda", "Singa", "Harimau",
            "Gajah", "Jerapah", "Monyet", "Gorila", "Kudanil", "Babi", "Ular", "Musang",
            "Lebah", "Capung", "Rubah", "Landak", "Lutung", "Rusa", "Kambing", "Kerbau",
            "Banteng", "Unta", "Keledai", "Serigala", "Tikus", "Semut", "Nyamuk", "Lalat",
            "Kecoak", "Belalang", "Merpati", "Elang", "Gagak", "Bangau", "Angsa", "Paus",
            "Hiu", "Gurita", "Cumi", "Kepiting", "Udang", "Buaya", "Komodo", "Biawak",
            "Kadal", "Cicak", "Tokek", "Bunglon", "Belut", "Kakap", "Gurame"
        ]
        if self.col is not None:
            self.check_expiry.start()
        self.bot.add_view(ConfessionSetupView(self))

    def cog_unload(self):
        self.check_expiry.cancel()

    def parse_duration(self, duration_str: str) -> float:
        if not duration_str:
            return None
        unit = duration_str[-1].lower()
        try:
            val = int(duration_str[:-1])
        except ValueError:
            return None

        if unit == 's':
            return val
        elif unit == 'm':
            return val * 60
        elif unit == 'h':
            return val * 3600
        elif unit == 'd':
            return val * 86400
        return None

    @tasks.loop(seconds=30)
    async def check_expiry(self):
        if self.col is None:
            return
        now = time.time()
        try:
            expired_docs = await asyncio.to_thread(
                lambda: list(self.col.find({"active": True, "expires_at": {"$lt": now}}))
            )
        except Exception as e:
            log.warning(f"⚠️ [Fun] Database timeout / error saat check_expiry: {e}")
            return

        for doc in expired_docs:
            guild_id = int(doc["_id"])
            guild = self.bot.get_guild(guild_id)
            if guild:
                success = 0
                failed = 0
                original_nicks = doc.get("original_nicknames", {})
                for member_id_str, assigned_nick in doc.get("nicknames", {}).items():
                    member_id = int(member_id_str)

                    member = guild.get_member(member_id)
                    if not member:
                        try:
                            member = await guild.fetch_member(member_id)
                        except Exception:
                            pass

                    if member:
                        try:
                            orig_nick = original_nicks.get(member_id_str)
                            if member.nick != orig_nick:
                                await member.edit(nick=orig_nick)
                                success += 1
                                await asyncio.sleep(1.2)
                        except Exception:
                            failed += 1

                channel_id_str = doc.get("activation_channel_id")
                channel = None
                if channel_id_str:
                    channel = guild.get_channel(int(channel_id_str))

                if not channel:
                    channel = guild.system_channel
                if not channel:
                    for ch in guild.text_channels:
                        if ch.permissions_for(guild.me).send_messages:
                            channel = ch
                            break
                if channel:
                    try:
                        await channel.send(f"⏰ **Prank Nickname Telah Berakhir!**\nSemua nickname member (termasuk bot) telah dikembalikan ke semula sebelum diubah. (Berhasil reset **{success}** member).")
                    except Exception:
                        pass

            try:
                await asyncio.to_thread(lambda d_id=doc["_id"]: self.col.delete_one({"_id": d_id}))
            except Exception as e:
                log.warning(f"⚠️ [Fun] Gagal menghapus doc prank expired {doc['_id']}: {e}")

    @check_expiry.before_loop
    async def before_check_expiry(self):
        await self.bot.wait_until_ready()

    @check_expiry.error
    async def on_check_expiry_error(self, error):
        log.warning(f"⚠️ [Fun] Exception caught in check_expiry loop: {error}")

    @commands.Cog.listener()
    async def on_member_update(self, before, after):
        if self.col is None or before.nick == after.nick:
            return
        guild_id_str = str(after.guild.id)
        try:
            doc = await asyncio.to_thread(lambda: self.col.find_one({"_id": guild_id_str, "active": True}))
        except Exception:
            return

        if doc:
            if after.bot and after.id != self.bot.user.id:
                return
            if after == after.guild.owner:
                return
            if after.guild.me.top_role <= after.top_role and after.id != self.bot.user.id:
                return

            member_id_str = str(after.id)
            assigned_nick = doc.get("nicknames", {}).get(member_id_str)

            if assigned_nick:
                if after.nick != assigned_nick:
                    try:
                        await after.edit(nick=assigned_nick)
                    except Exception:
                        pass
            else:
                used_nicks = set(doc.get("nicknames", {}).values())
                new_nickname = None
                attempts = 0
                while attempts < 100:
                    random_animal = random.choice(self.hewan_lucu)
                    last_char = random_animal[-1]
                    repeated_chars = last_char * random.randint(8, 14)
                    candidate = f"{random_animal[:-1]}{repeated_chars}"
                    if candidate not in used_nicks:
                        new_nickname = candidate
                        break
                    attempts += 1

                if not new_nickname:
                    new_nickname = f"{random_animal[:-1]}{repeated_chars}{random.randint(1, 99)}"

                try:
                    await asyncio.to_thread(lambda: self.col.update_one(
                        {"_id": guild_id_str},
                        {"$set": {
                            f"nicknames.{member_id_str}": new_nickname,
                            f"original_nicknames.{member_id_str}": before.nick
                        }}
                    ))
                except Exception:
                    pass
                try:
                    await after.edit(nick=new_nickname)
                except Exception:
                    pass

    @commands.Cog.listener()
    async def on_member_join(self, member):
        if self.col is None or member.bot:
            return
        guild_id_str = str(member.guild.id)
        try:
            doc = await asyncio.to_thread(lambda: self.col.find_one({"_id": guild_id_str, "active": True}))
        except Exception:
            return

        if doc:
            if member.guild.me.top_role <= member.top_role:
                return

            member_id_str = str(member.id)
            used_nicks = set(doc.get("nicknames", {}).values())
            new_nickname = None
            attempts = 0
            while attempts < 100:
                random_animal = random.choice(self.hewan_lucu)
                last_char = random_animal[-1]
                repeated_chars = last_char * random.randint(8, 14)
                candidate = f"{random_animal[:-1]}{repeated_chars}"
                if candidate not in used_nicks:
                    new_nickname = candidate
                    break
                attempts += 1

            if not new_nickname:
                new_nickname = f"{random_animal[:-1]}{repeated_chars}{random.randint(1, 99)}"

            try:
                await asyncio.to_thread(lambda: self.col.update_one(
                    {"_id": guild_id_str},
                    {"$set": {
                        f"nicknames.{member_id_str}": new_nickname,
                        f"original_nicknames.{member_id_str}": None
                    }}
                ))
            except Exception:
                pass
            try:
                await member.edit(nick=new_nickname)
            except Exception:
                pass
