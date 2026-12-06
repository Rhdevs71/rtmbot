from .common import *
from .views import *


class InsightCoreMixin:
    def __init__(self, bot):
        self.bot = bot
        self.config_file = 'gender_roles_config.json'
        self.config = self.load_config()
        self.gender_warning_cooldown = {}

    async def cog_load(self):
        self.bot.add_view(HelpView())

    def cog_unload(self):
        pass

    def load_config(self):
        if os.path.exists(self.config_file):
            with open(self.config_file, 'r') as f:
                return json.load(f)
        return {}

    def save_config(self):
        with open(self.config_file, 'w') as f:
            json.dump(self.config, f, indent=4)

    @commands.Cog.listener()
    async def on_message(self, message):
        if message.author.bot or not message.guild:
            return

        guild_id = str(message.guild.id)
        if guild_id not in self.config:
            return

        try:
            prefix = self.bot.command_prefix
            if callable(prefix):
                prefixes = await prefix(self.bot, message)
            elif isinstance(prefix, (list, tuple, set)):
                prefixes = prefix
            elif isinstance(prefix, str):
                prefixes = [prefix]
            else:
                prefixes = ["!", "?"]
            if any(message.content.startswith(p) for p in prefixes):
                return
        except Exception:
            pass

        member = message.author
        if not self.has_gender_role(member, guild_id):
            now = time.time()
            last_warn = self.gender_warning_cooldown.get(member.id, 0)
            if now - last_warn < 600:
                return
            self.gender_warning_cooldown[member.id] = now

            guild_settings = self.config.get(guild_id, {})
            custom_message = guild_settings.get('custom_message')

            if custom_message:
                description = custom_message.replace('{user}', member.mention)
            else:
                description = (
                    f"Halo {member.mention}, sepertinya kamu belum memilih role gender.\n\n"
                    f"Mohon ambil salah satu role yang tersedia, seperti **Male** atau **Female**, "
                    f"untuk bisa berinteraksi di server ini."
                )

            embed = discord.Embed(
                title="⚠️ Peringatan Role Gender!",
                description=description,
                color=discord.Color.gold()
            )
            embed.set_footer(text="Pengingat ini muncul berkala sampai kamu mengambil role.")
            await message.channel.send(embed=embed)
