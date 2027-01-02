from .common import *
from .views import *


class QuestMixin:
    @commands.command(name="addquest", help="Tambahkan quest harian baru ke sistem")
    @commands.has_permissions(administrator=True)
    async def add_quest(self, ctx: commands.Context, description: str, reward_exp: int, reward_coins: int):
        if reward_exp < 0 or reward_coins < 0:
            return await ctx.send("❌ Reward harus bernilai positif!", ephemeral=True)
        quests_data = load_json(QUESTS_FILE)
        new_id = str(len(quests_data.get("quests", {})) + 1)
        quests_data.setdefault("quests", {})[new_id] = {
            "description": description, "reward_exp": reward_exp, "reward_coins": reward_coins
        }
        save_json(QUESTS_FILE, quests_data)
        await ctx.send(f"✅ Quest baru berhasil ditambahkan dengan ID `{new_id}`!")

    @commands.hybrid_command(name="daily_quest", description="Cek deskripsi quest harian yang aktif saat ini")
    async def daily_quest(self, ctx: commands.Context):
        guild_id = str(ctx.guild.id)
        try:
            with open(f"data/daily_quest_{guild_id}.json", "r", encoding="utf-8") as f:
                daily_quest_data = json.load(f)
            await ctx.send(f"🎯 Quest Harian: {daily_quest_data['description']}")
        except FileNotFoundError:
            await ctx.send("❌ Belum ada quest harian yang ditentukan!")

    @commands.hybrid_command(name="complete_quest", description="Selesaikan quest harian untuk mengambil hadiah")
    async def complete_quest(self, ctx: commands.Context):
        await ctx.defer()
        guild_id = str(ctx.guild.id)
        user_id = str(ctx.author.id)
        daily_quest_file = f"data/daily_quest_{guild_id}.json"

        if not os.path.exists(daily_quest_file):
            return await ctx.send("❌ Belum ada quest harian yang ditentukan!")

        try:
            with open(daily_quest_file, "r") as f:
                daily_quest_data = json.load(f)

            all_level_data = load_json(LEVEL_FILE)
            data = all_level_data.setdefault(guild_id, {})

            all_configs = load_json(CONFIG_FILE)
            guild_config = all_configs.get(guild_id, {})
            exp_per_level = guild_config.get("exp_per_level", 3500)
            max_level = guild_config.get("max_level", 0)

            if user_id not in data:
                data[user_id] = {"exp": 0, "level": 0, "weekly_exp": 0, "badges": [], "last_completed_quest": None}

            user_level_data = data[user_id]
            last_completed = user_level_data.get("last_completed_quest")

            if last_completed:
                last_completed_date = datetime.fromisoformat(last_completed)
                if last_completed_date.date() == datetime.utcnow().date():
                    return await ctx.send("❌ Kamu sudah menyelesaikan quest harian hari ini!")

            old_level = user_level_data.get("level", 0)
            user_level_data["exp"] += daily_quest_data["reward_exp"]
            user_level_data["quests_completed"] = int(user_level_data.get("quests_completed", 0) or 0) + 1
            user_level_data["last_completed_quest"] = datetime.utcnow().isoformat()

            new_level = calculate_new_level(user_level_data["exp"], exp_per_level, max_level)

            bank_data = load_json(BANK_FILE)
            if user_id not in bank_data:
                bank_data[user_id] = {"balance": 0, "debt": 0}

            bank_data[user_id]["balance"] += daily_quest_data["reward_coins"]
            sync_user_badges_in_memory(ctx.author, ctx.guild, user_level_data, balance=bank_data[user_id]["balance"], guild_data=data)
            save_json(LEVEL_FILE, all_level_data)
            save_json(BANK_FILE, bank_data)
            mark_economy_dirty(self.bot, level=True, bank=True)

            await ctx.send(f"✅ Kamu telah menyelesaikan quest harian! Reward: {daily_quest_data['reward_exp']} EXP dan {daily_quest_data['reward_coins']} 🪙RSWN.")

            if new_level > old_level:
                user_level_data["level"] = new_level
                save_json(LEVEL_FILE, all_level_data)
                await self.level_up(ctx.author, ctx.guild, ctx.channel, new_level, data)

        except json.JSONDecodeError:
            await ctx.send("❌ Terjadi kesalahan saat membaca quest harian.")
        except Exception as e:
            await ctx.send(f"❌ Terjadi kesalahan: {str(e)}")
