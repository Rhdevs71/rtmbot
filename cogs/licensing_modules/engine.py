from .common import *


class LicensingEngine:
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.paywall_enabled: bool = False
        self.whitelisted_guilds: Dict[str, Dict[str, Any]] = {}
        self.premium_users: Dict[str, Dict[str, Any]] = {}
        self.pricing_plans: List[Dict[str, Any]] = []
        self.server_managers: Dict[str, List[str]] = {}
        self._sync_lock = asyncio.Lock()

    def get_mongo_db(self):
        client = getattr(self.bot, "mongo_client", None)
        if client:
            try:
                return client["rtmbot"]
            except Exception:
                pass
        return None

    async def initialize(self):
        await self.load_local_fallback()
        await self.sync_from_mongodb()

    async def load_local_fallback(self):
        try:
            if os.path.exists(LICENSE_DATA_PATH):
                with open(LICENSE_DATA_PATH, "r", encoding="utf-8") as f:
                    ldata = json.load(f)
                    self.paywall_enabled = bool(ldata.get("system_settings", {}).get("paywall_enabled", False))
                    self.whitelisted_guilds = ldata.get("whitelisted_guilds", {})
                    self.premium_users = ldata.get("premium_users", {})
        except Exception as e:
            print(f"[LICENSING] Gagal memuat fallback license_data.json: {e}")

        try:
            if os.path.exists(PRICING_CONFIG_PATH):
                with open(PRICING_CONFIG_PATH, "r", encoding="utf-8") as f:
                    pdata = json.load(f)
                    self.pricing_plans = pdata.get("plans", [])
        except Exception as e:
            print(f"[LICENSING] Gagal memuat fallback pricing_config.json: {e}")

        try:
            if os.path.exists(MANAGERS_DATA_PATH):
                with open(MANAGERS_DATA_PATH, "r", encoding="utf-8") as f:
                    self.server_managers = json.load(f)
        except Exception as e:
            print(f"[LICENSING] Gagal memuat fallback server_managers.json: {e}")

    async def sync_from_mongodb(self):
        async with self._sync_lock:
            db = self.get_mongo_db()
            if db is None:
                return

            def _query():
                settings_col = db["system_settings"]
                licenses_col = db["bot_licenses"]
                pricing_col = db["bot_pricing"]
                managers_col = db["server_managers"]

                settings_doc = settings_col.find_one({"_id": "monetization_config"})
                licenses_cursor = list(licenses_col.find({}))
                pricing_cursor = list(pricing_col.find({"is_active": True}))
                managers_cursor = list(managers_col.find({}))

                return settings_doc, licenses_cursor, pricing_cursor, managers_cursor

            try:
                settings_doc, licenses_docs, pricing_docs, managers_docs = await asyncio.to_thread(_query)

                if settings_doc:
                    self.paywall_enabled = bool(settings_doc.get("paywall_enabled", False))

                now_ts = datetime.now(timezone.utc).timestamp()
                new_guilds = {}
                new_users = {}

                for doc in licenses_docs:
                    etype = doc.get("entity_type")
                    eid = str(doc.get("entity_id", ""))
                    if not eid:
                        continue
                    item = {
                        "tier": doc.get("tier", "premium"),
                        "activated_at": doc.get("activated_at"),
                        "expires_at": doc.get("expires_at"),
                        "notes": doc.get("notes", ""),
                        "bound_guild_id": doc.get("bound_guild_id"),
                        "bound_guild_name": doc.get("bound_guild_name"),
                        "last_checked": now_ts
                    }
                    if etype == "guild":
                        new_guilds[eid] = item
                    elif etype == "user":
                        new_users[eid] = item

                if new_guilds or not self.whitelisted_guilds:
                    self.whitelisted_guilds = new_guilds
                if new_users or not self.premium_users:
                    self.premium_users = new_users

                if pricing_docs:
                    self.pricing_plans = [
                        {
                            "id": str(p.get("plan_id", p.get("_id"))),
                            "type": p.get("type", "single"),
                            "name": p.get("name", "Paket"),
                            "price_idr": int(p.get("price_idr", 0)),
                            "discount_percent": int(p.get("discount_percent", 0)),
                            "description": p.get("description", ""),
                            "is_active": True
                        }
                        for p in pricing_docs
                    ]

                if managers_docs:
                    self.server_managers = {
                        str(m.get("guild_id", m.get("_id"))): list(m.get("managers", []))
                        for m in managers_docs
                    }

                await self.save_local_cache()
            except Exception as e:
                print(f"[LICENSING] MongoDB sync failed: {e}")

    async def save_local_cache(self):
        def _write():
            atomic_save_json(LICENSE_DATA_PATH, {
                "system_settings": {
                    "paywall_enabled": self.paywall_enabled,
                    "updated_at": datetime.now(timezone.utc).isoformat()
                },
                "whitelisted_guilds": self.whitelisted_guilds,
                "premium_users": self.premium_users
            })
            atomic_save_json(PRICING_CONFIG_PATH, {"plans": self.pricing_plans})
            atomic_save_json(MANAGERS_DATA_PATH, self.server_managers)

        await asyncio.to_thread(_write)

    async def set_paywall_status(self, enabled: bool, updated_by: str) -> bool:
        self.paywall_enabled = enabled
        db = self.get_mongo_db()
        now_iso = datetime.now(timezone.utc).isoformat()
        if db is not None:
            def _update():
                db["system_settings"].update_one(
                    {"_id": "monetization_config"},
                    {"$set": {
                        "paywall_enabled": enabled,
                        "updated_at": now_iso,
                        "updated_by": str(updated_by)
                    }},
                    upsert=True
                )
            try:
                await asyncio.to_thread(_update)
            except Exception as e:
                print(f"[LICENSING] Failed updating paywall status to MongoDB: {e}")

        await self.save_local_cache()
        return self.paywall_enabled

    async def whitelist_guild(self, guild_id: int, days: Optional[int] = None, notes: str = "", tier: str = "premium") -> Dict[str, Any]:
        gid = str(guild_id)
        now = datetime.now(timezone.utc)
        expires_at = (now + timedelta(days=days)).isoformat() if days and days > 0 else None
        now_ts = now.timestamp()

        record = {
            "tier": tier,
            "activated_at": now.isoformat(),
            "expires_at": expires_at,
            "notes": notes,
            "last_checked": now_ts
        }
        self.whitelisted_guilds[gid] = record

        db = self.get_mongo_db()
        if db is not None:
            def _save():
                db["bot_licenses"].update_one(
                    {"entity_type": "guild", "entity_id": gid},
                    {"$set": {
                        "entity_type": "guild",
                        "entity_id": gid,
                        "tier": tier,
                        "activated_at": now.isoformat(),
                        "expires_at": expires_at,
                        "notes": notes
                    }},
                    upsert=True
                )
            try:
                await asyncio.to_thread(_save)
            except Exception as e:
                print(f"[LICENSING] MongoDB whitelist_guild error: {e}")

        await self.save_local_cache()
        return record

    async def remove_guild_license(self, guild_id: int) -> bool:
        gid = str(guild_id)
        self.whitelisted_guilds.pop(gid, None)
        db = self.get_mongo_db()
        if db is not None:
            def _delete():
                db["bot_licenses"].delete_one({"entity_type": "guild", "entity_id": gid})
            try:
                await asyncio.to_thread(_delete)
            except Exception as e:
                print(f"[LICENSING] MongoDB remove_guild_license error: {e}")

        await self.save_local_cache()
        return True

    async def set_user_premium(self, user_id: int, days: Optional[int] = None, notes: str = "", tier: str = "vip") -> Dict[str, Any]:
        uid = str(user_id)
        now = datetime.now(timezone.utc)
        expires_at = (now + timedelta(days=days)).isoformat() if days and days > 0 else None
        now_ts = now.timestamp()

        existing = self.premium_users.get(uid, {})
        record = {
            "tier": tier,
            "activated_at": now.isoformat(),
            "expires_at": expires_at,
            "notes": notes,
            "bound_guild_id": existing.get("bound_guild_id"),
            "bound_guild_name": existing.get("bound_guild_name"),
            "last_checked": now_ts
        }
        self.premium_users[uid] = record

        db = self.get_mongo_db()
        if db is not None:
            def _save():
                db["bot_licenses"].update_one(
                    {"entity_type": "user", "entity_id": uid},
                    {"$set": {
                        "entity_type": "user",
                        "entity_id": uid,
                        "tier": tier,
                        "activated_at": now.isoformat(),
                        "expires_at": expires_at,
                        "notes": notes
                    }},
                    upsert=True
                )
            try:
                await asyncio.to_thread(_save)
            except Exception as e:
                print(f"[LICENSING] MongoDB set_user_premium error: {e}")

        await self.save_local_cache()
        return record

    async def remove_user_premium(self, user_id: int) -> bool:
        uid = str(user_id)
        self.premium_users.pop(uid, None)
        db = self.get_mongo_db()
        if db is not None:
            def _delete():
                db["bot_licenses"].delete_one({"entity_type": "user", "entity_id": uid})
            try:
                await asyncio.to_thread(_delete)
            except Exception as e:
                print(f"[LICENSING] MongoDB remove_user_premium error: {e}")

        await self.save_local_cache()
        return True

    async def bind_user_vip_guild(self, user_id: int, guild_id: int, guild_name: str) -> Tuple[bool, str]:
        uid = str(user_id)
        gid = str(guild_id)

        is_vip, user_info = await self.check_user_premium(user_id)
        if not is_vip:
            return False, "Anda belum memiliki status User VIP aktif."

        user_info["bound_guild_id"] = gid
        user_info["bound_guild_name"] = guild_name
        self.premium_users[uid] = user_info

        db = self.get_mongo_db()
        if db is not None:
            def _update():
                db["bot_licenses"].update_one(
                    {"entity_type": "user", "entity_id": uid},
                    {"$set": {
                        "bound_guild_id": gid,
                        "bound_guild_name": guild_name
                    }}
                )
            try:
                await asyncio.to_thread(_update)
            except Exception as e:
                print(f"[LICENSING] MongoDB bind_user_vip_guild error: {e}")

        await self.save_local_cache()
        return True, f"Server **{guild_name}** (`{gid}`) berhasil didaftarkan sebagai Server Premium dari kuota User VIP Anda!"

    async def check_guild_licensed(self, guild_id: int) -> Tuple[bool, Optional[Dict[str, Any]]]:
        gid = str(guild_id)
        now = datetime.now(timezone.utc)
        now_ts = now.timestamp()

        if gid in self.whitelisted_guilds:
            cached = self.whitelisted_guilds[gid]
            last_checked = cached.get("last_checked", 0)
            expires_at_str = cached.get("expires_at")

            if expires_at_str:
                try:
                    exp_dt = datetime.fromisoformat(expires_at_str.replace("Z", "+00:00"))
                    if now > exp_dt:
                        self.whitelisted_guilds.pop(gid, None)
                        await self.remove_guild_license(guild_id)
                        cached = None
                except Exception:
                    pass

            if cached and (now_ts - last_checked) < 86400:
                return True, cached

        for uid, u_info in list(self.premium_users.items()):
            if u_info.get("bound_guild_id") == gid:
                exp_u_str = u_info.get("expires_at")
                if exp_u_str:
                    try:
                        exp_u_dt = datetime.fromisoformat(exp_u_str.replace("Z", "+00:00"))
                        if now > exp_u_dt:
                            continue
                    except Exception:
                        pass
                return True, {
                    "tier": "user_vip_slot",
                    "bound_by": uid,
                    "expires_at": u_info.get("expires_at"),
                    "notes": f"Lisensi aktif via User VIP {uid}"
                }

        db = self.get_mongo_db()
        if db is not None:
            def _fetch():
                g_doc = db["bot_licenses"].find_one({"entity_type": "guild", "entity_id": gid})
                vip_slot_doc = db["bot_licenses"].find_one({"entity_type": "user", "bound_guild_id": gid})
                return g_doc, vip_slot_doc

            try:
                g_doc, vip_slot_doc = await asyncio.to_thread(_fetch)
                if g_doc:
                    exp_str = g_doc.get("expires_at")
                    if exp_str:
                        exp_dt = datetime.fromisoformat(exp_str.replace("Z", "+00:00"))
                        if now > exp_dt:
                            return False, None

                    item = {
                        "tier": g_doc.get("tier", "premium"),
                        "activated_at": g_doc.get("activated_at"),
                        "expires_at": g_doc.get("expires_at"),
                        "notes": g_doc.get("notes", ""),
                        "last_checked": now_ts
                    }
                    self.whitelisted_guilds[gid] = item
                    return True, item

                if vip_slot_doc:
                    exp_v = vip_slot_doc.get("expires_at")
                    if exp_v:
                        exp_v_dt = datetime.fromisoformat(exp_v.replace("Z", "+00:00"))
                        if now > exp_v_dt:
                            return False, None

                    v_item = {
                        "tier": "user_vip_slot",
                        "bound_by": str(vip_slot_doc.get("entity_id")),
                        "expires_at": vip_slot_doc.get("expires_at"),
                        "notes": f"Lisensi aktif via User VIP {vip_slot_doc.get('entity_id')}"
                    }
                    return True, v_item
            except Exception as e:
                print(f"[LICENSING] check_guild_licensed DB query error: {e}")

        return False, None

    async def check_user_premium(self, user_id: int) -> Tuple[bool, Optional[Dict[str, Any]]]:
        uid = str(user_id)
        now = datetime.now(timezone.utc)
        now_ts = now.timestamp()

        if uid in self.premium_users:
            cached = self.premium_users[uid]
            last_checked = cached.get("last_checked", 0)
            expires_at_str = cached.get("expires_at")

            if expires_at_str:
                try:
                    exp_dt = datetime.fromisoformat(expires_at_str.replace("Z", "+00:00"))
                    if now > exp_dt:
                        self.premium_users.pop(uid, None)
                        await self.remove_user_premium(user_id)
                        return False, None
                except Exception:
                    pass

            if (now_ts - last_checked) < 86400:
                return True, cached

        db = self.get_mongo_db()
        if db is not None:
            def _fetch():
                return db["bot_licenses"].find_one({"entity_type": "user", "entity_id": uid})
            try:
                doc = await asyncio.to_thread(_fetch)
                if doc:
                    exp_str = doc.get("expires_at")
                    if exp_str:
                        exp_dt = datetime.fromisoformat(exp_str.replace("Z", "+00:00"))
                        if now > exp_dt:
                            return False, None

                    item = {
                        "tier": doc.get("tier", "vip"),
                        "activated_at": doc.get("activated_at"),
                        "expires_at": doc.get("expires_at"),
                        "notes": doc.get("notes", ""),
                        "bound_guild_id": doc.get("bound_guild_id"),
                        "bound_guild_name": doc.get("bound_guild_name"),
                        "last_checked": now_ts
                    }
                    self.premium_users[uid] = item
                    return True, item
            except Exception as e:
                print(f"[LICENSING] check_user_premium DB query error: {e}")

        return False, None

    def get_server_managers(self, guild_id: int) -> List[str]:
        return list(self.server_managers.get(str(guild_id), []))

    async def add_server_manager(self, guild_id: int, user_id: int) -> Tuple[bool, str]:
        gid = str(guild_id)
        uid = str(user_id)
        current = self.server_managers.get(gid, [])
        if uid in current:
            return False, "Pengguna sudah terdaftar sebagai pengelola bot di server ini."
        if len(current) >= 8:
            return False, "Kuota maksimal 8 administrator pengelola bot telah penuh."

        current.append(uid)
        self.server_managers[gid] = current

        db = self.get_mongo_db()
        if db is not None:
            def _save():
                db["server_managers"].update_one(
                    {"guild_id": gid},
                    {"$set": {"guild_id": gid, "managers": current}},
                    upsert=True
                )
            try:
                await asyncio.to_thread(_save)
            except Exception as e:
                print(f"[LICENSING] add_server_manager MongoDB error: {e}")

        await self.save_local_cache()
        return True, "Berhasil ditambahkan ke daftar pengelola server."

    async def remove_server_manager(self, guild_id: int, user_id: int) -> Tuple[bool, str]:
        gid = str(guild_id)
        uid = str(user_id)
        current = self.server_managers.get(gid, [])
        if uid not in current:
            return False, "Pengguna tidak ditemukan dalam daftar pengelola server."

        current.remove(uid)
        self.server_managers[gid] = current

        db = self.get_mongo_db()
        if db is not None:
            def _save():
                db["server_managers"].update_one(
                    {"guild_id": gid},
                    {"$set": {"guild_id": gid, "managers": current}},
                    upsert=True
                )
            try:
                await asyncio.to_thread(_save)
            except Exception as e:
                print(f"[LICENSING] remove_server_manager MongoDB error: {e}")

        await self.save_local_cache()
        return True, "Berhasil dihapus dari daftar pengelola server."

    async def save_pricing_plan(self, plan: Dict[str, Any]) -> bool:
        pid = plan.get("id")
        existing_idx = next((i for i, p in enumerate(self.pricing_plans) if p.get("id") == pid), -1)
        if existing_idx >= 0:
            self.pricing_plans[existing_idx] = plan
        else:
            self.pricing_plans.append(plan)

        db = self.get_mongo_db()
        if db is not None:
            def _save():
                db["bot_pricing"].update_one(
                    {"plan_id": pid},
                    {"$set": {
                        "plan_id": pid,
                        "type": plan.get("type", "single"),
                        "name": plan.get("name", "Paket"),
                        "price_idr": int(plan.get("price_idr", 0)),
                        "discount_percent": int(plan.get("discount_percent", 0)),
                        "description": plan.get("description", ""),
                        "is_active": plan.get("is_active", True)
                    }},
                    upsert=True
                )
            try:
                await asyncio.to_thread(_save)
            except Exception as e:
                print(f"[LICENSING] save_pricing_plan MongoDB error: {e}")

        await self.save_local_cache()
        return True

    async def remove_pricing_plan(self, plan_id: str) -> bool:
        self.pricing_plans = [p for p in self.pricing_plans if p.get("id") != plan_id]
        db = self.get_mongo_db()
        if db is not None:
            def _delete():
                db["bot_pricing"].delete_one({"plan_id": plan_id})
            try:
                await asyncio.to_thread(_delete)
            except Exception as e:
                print(f"[LICENSING] remove_pricing_plan MongoDB error: {e}")

        await self.save_local_cache()
        return True

    def get_donation_buttons(self) -> List[Dict[str, str]]:
        if os.path.exists(DONATION_BUTTONS_PATH):
            try:
                with open(DONATION_BUTTONS_PATH, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, list) and len(data) > 0:
                        return data
            except Exception:
                pass
        return [
            {"label": "Dukung via Bagi-Bagi!", "url": "https://bagibagi.co/Rh7155"},
            {"label": "Donasi via Saweria!", "url": "https://saweria.co/RH7155"},
            {"label": "Donasi via SociaBuzz", "url": "https://sociabuzz.com/abogoboga7155/tribe"}
        ]

    async def save_support_ticket(self, ticket_data: Dict[str, Any]) -> str:
        tid = ticket_data.get("_id") or f"TKT-{uuid.uuid4().hex[:8].upper()}"
        ticket_data["_id"] = tid
        ticket_data["created_at"] = datetime.now(timezone.utc).isoformat()
        ticket_data["status"] = "open"

        db = self.get_mongo_db()
        if db is not None:
            def _insert():
                db["support_tickets"].insert_one(ticket_data)
            try:
                await asyncio.to_thread(_insert)
            except Exception as e:
                print(f"[LICENSING] save_support_ticket MongoDB error: {e}")

        return tid
