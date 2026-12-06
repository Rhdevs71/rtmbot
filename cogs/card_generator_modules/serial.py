from .common import *


def get_or_create_member_serial_id(guild: discord.Guild, member: discord.Member) -> int:
    """
    Mengambil atau menerbitkan Nomor Registrasi Anggota Permanen (Permanent Serial ID).
    Nomor ini abadi dan tidak akan berkurang/berubah meskipun ada anggota lain yang keluar dari server.
    """
    if not guild or not member:
        return 1

    guild_id = str(guild.id)
    user_id = str(member.id)

    registry = {}
    try:
        if os.path.exists(REGISTRY_FILE):
            with open(REGISTRY_FILE, "r", encoding="utf-8") as f:
                registry = json.load(f)
    except Exception:
        registry = {}

    if guild_id not in registry or not isinstance(registry[guild_id], dict):
        base_count = getattr(guild, "member_count", 1) or 1
        registry[guild_id] = {
            "counter": max(base_count, 1),
            "members": {}
        }

    guild_data = registry[guild_id]
    if "members" not in guild_data or not isinstance(guild_data["members"], dict):
        guild_data["members"] = {}
    if "counter" not in guild_data:
        guild_data["counter"] = max(getattr(guild, "member_count", 1) or 1, 1)

    if user_id in guild_data["members"]:
        return guild_data["members"][user_id]

    current_count = getattr(guild, "member_count", 1) or 1
    new_serial = max(guild_data["counter"] + 1, current_count)
    guild_data["counter"] = new_serial
    guild_data["members"][user_id] = new_serial

    try:
        os.makedirs(os.path.dirname(REGISTRY_FILE), exist_ok=True)
        with open(REGISTRY_FILE, "w", encoding="utf-8") as f:
            json.dump(registry, f, indent=2, ensure_ascii=False)
    except Exception:
        pass

    return new_serial
