import discord
from discord.ext import commands, tasks
from discord import app_commands
import discord.ui as ui
import aiohttp
import base64
import logging
import os
import sys

os.environ.setdefault("MALLOC_ARENA_MAX", "2")
os.environ.setdefault("PYTHONUNBUFFERED", "1")
import gc
import io
import asyncio
import json
from io import BytesIO
from pymongo import MongoClient, errors as pymongo_errors
from dotenv import load_dotenv
from datetime import datetime, timezone, timedelta
import re
import zipfile
import time 
import difflib

base_dir = os.path.dirname(os.path.abspath(sys.argv[0]))

if base_dir:
    os.chdir(base_dir)

load_dotenv()

class WebhookHandler(logging.Handler):
    def __init__(self, webhook_url=None):
        super().__init__()
        self.webhook_url = webhook_url

    def emit(self, record):
        msg = record.getMessage()
        if "Attempting a reconnect" in msg or "WSServerHandshakeError" in msg:
            return
        if record.exc_info and record.exc_info[1]:
            exc = record.exc_info[1]
            if isinstance(exc, aiohttp.WSServerHandshakeError):
                return
            exc_str = str(exc)
            if "WSServerHandshakeError" in exc_str or ("503" in exc_str and "gateway" in exc_str):
                return
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(self.send_log(record))
        except RuntimeError:
            print(self.format(record))
            
    async def send_log(self, record):
        url = _infra_webhook_url("log") or self.webhook_url
        if not url:
            return

        async with aiohttp.ClientSession() as session:
            try:
                log_entry = self.format(record)
                if len(log_entry) > 1900:
                    log_entry = log_entry[:1900] + "..."

                embed = {
                    "title": f"🚨 Bot Error: {record.levelname}",
                    "description": f"```python\n{log_entry}\n```",
                    "color": 0xFF0000,
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }
                payload = {"embeds": [embed], "username": "Bot Logger"}
                
                _expect_webhook(url)
                async with session.post(url, json=payload) as response:
                    if not response.ok:
                        print(f"Gagal mengirim log ke webhook: Status {response.status}")
            except Exception as e:
                print(f"Terjadi error saat mengirim log (di WebhookHandler): {e}")

class GatewayReconnectFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if "Attempting a reconnect" in record.getMessage():
            record.levelno = logging.WARNING
            record.levelname = "WARNING"
        return True

logging.getLogger("discord.client").addFilter(GatewayReconnectFilter())

_orig_ws_connect = discord.http.HTTPClient.ws_connect

async def _resilient_ws_connect(self, url: str, **kwargs):
    try:
        return await _orig_ws_connect(self, url, **kwargs)
    except aiohttp.WSServerHandshakeError as e:
        if e.status in (502, 503, 504) and "gateway-" in url:
            fallback_url = re.sub(r"wss://gateway-[^/]+", "wss://gateway.discord.gg", url)
            logging.getLogger("discord.gateway").warning(
                f"Gateway resume node gagal (HTTP {e.status}). Mengalihkan ke default gateway: {fallback_url}"
            )
            return await _orig_ws_connect(self, fallback_url, **kwargs)
        raise

discord.http.HTTPClient.ws_connect = _resilient_ws_connect

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
log = logging.getLogger(__name__)

def _get_moderation_cog():
    return bot.get_cog("SentinelGuard") or bot.get_cog("Moderation") or bot.get_cog("Sentinel Moderation")

async def _refresh_all_modpanels_now(clear_watchdog_flag: bool = False):
    if clear_watchdog_flag and not bot.is_bot_offline() and client is not None:
        try:
            await asyncio.to_thread(
                lambda: client["reSwan"]["moderation_status"].update_one(
                    {"_id": "data/status.json"},
                    {"$set": {"watchdog_offline": False}},
                )
            )
        except Exception:
            pass
    mod_cog = _get_moderation_cog()
    if mod_cog is not None and hasattr(mod_cog, "update_panel"):
        for g in list(getattr(bot, "guilds", []) or []):
            try:
                await mod_cog.update_panel(g)
            except Exception as e:
                log.warning(f"⚠️ [MOD_PANEL] Gagal refresh panel saat startup untuk guild {getattr(g, 'id', '?')}: {e}")

def _schedule_modpanel_sync_on_leader():
    existing = getattr(bot, "_modpanel_leader_waiter", None)
    if existing and not existing.done():
        return

    async def _worker():
        try:
            for _ in range(60):
                if bot.is_closed() or bot.is_bot_offline():
                    return
                lm = getattr(bot, "leader_manager", None)
                if lm is None or getattr(lm, "is_leader", False):
                    if not bot.is_bot_offline():
                        await _refresh_all_modpanels_now(clear_watchdog_flag=True)
                    return
                await asyncio.sleep(2)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            log.warning(f"⚠️ [MOD_PANEL] Leader waiter gagal refresh ModPanel: {e}")
        finally:
            bot._modpanel_leader_waiter = None

    bot._modpanel_leader_waiter = asyncio.create_task(_worker())

def _infra_webhook_url(service):
    env_names = {
        "log": "LOG_WEBHOOK_URL",
        "join": "JOIN_WEBHOOK_URL",
        "backup": "BACKUP_WEBHOOK_URL",
        "action_log": "ACTION_LOG_WEBHOOK_URL",
    }
    try:
        mod_cog = _get_moderation_cog()
        if mod_cog and getattr(mod_cog, "infra_webhooks", None):
            services = mod_cog.infra_webhooks.get("services", {})
            entry = services.get(service) or {}
            url = entry.get("url")
            if url:
                return url
            if service in ("action_log", "join") and services.get("log", {}).get("url"):
                return services["log"]["url"]
    except Exception:
        pass

    try:
        mongo_c = getattr(bot, "mongo_client", None) or globals().get("client")
        if mongo_c:
            doc = mongo_c["reSwan"]["settings"].find_one({"_id": "data/system_webhooks.json"})
            if doc and isinstance(doc.get("data"), dict):
                services = doc["data"].get("services") or {}
                entry = services.get(service) or {}
                url = entry.get("url")
                if isinstance(url, str) and url:
                    if url.startswith("enc:v1:"):
                        from cogs import secret_store
                        try:
                            url = secret_store.decrypt_secret(url, "infra:" + service)
                        except Exception:
                            url = ""
                    if url:
                        return url
                if service in ("action_log", "join") and services.get("log", {}).get("url"):
                    l_url = services["log"]["url"]
                    if isinstance(l_url, str) and l_url.startswith("enc:v1:"):
                        from cogs import secret_store
                        try:
                            l_url = secret_store.decrypt_secret(l_url, "infra:log")
                        except Exception:
                            l_url = ""
                    if l_url:
                        return l_url
    except Exception:
        pass

    try:
        path = "data/system_webhooks.json"
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as handle:
                raw = json.load(handle)
            services = raw.get("services") or {}
            entry = services.get(service) or {}
            url = entry.get("url")
            if isinstance(url, str) and url.startswith("enc:v1:"):
                from cogs import secret_store
                try:
                    url = secret_store.decrypt_secret(url, "infra:" + service)
                except Exception:
                    url = ""
            if url:
                return url
            if service in ("action_log", "join") and services.get("log", {}).get("url"):
                l_url = services["log"]["url"]
                if isinstance(l_url, str) and l_url.startswith("enc:v1:"):
                    from cogs import secret_store
                    try:
                        l_url = secret_store.decrypt_secret(l_url, "infra:log")
                    except Exception:
                        l_url = ""
                if l_url:
                    return l_url
    except Exception:
        pass

    target_env = os.getenv(env_names.get(service, ""))
    if target_env:
        return target_env

    if service == "action_log":
        return os.getenv("ACTION_LOG_WEBHOOK_URL") or os.getenv("LOG_WEBHOOK_URL") or os.getenv("JOIN_WEBHOOK_URL")
    elif service == "join":
        return os.getenv("JOIN_WEBHOOK_URL") or os.getenv("ACTION_LOG_WEBHOOK_URL") or os.getenv("LOG_WEBHOOK_URL")
    elif service == "log":
        return os.getenv("LOG_WEBHOOK_URL") or os.getenv("ACTION_LOG_WEBHOOK_URL")
    return None

def _expect_webhook(url):
    try:
        from cogs import webhook_registry
        match = re.search(r"/api/webhooks/(\d+)", url or "")
        if match:
            webhook_registry.expect_message(match.group(1))
    except Exception:
        pass

WEBHOOK_URL = _infra_webhook_url("log")
webhook_handler_error = WebhookHandler(WEBHOOK_URL)
webhook_handler_error.setLevel(logging.ERROR)
root_logger = logging.getLogger()
root_logger.addHandler(webhook_handler_error)
log.info("✅ Webhook logger untuk error kritikal telah aktif.")

def save_cookies_from_env():
    if os.path.exists("cookies.txt") and os.path.getsize("cookies.txt") > 0:
        log.info("ℹ️ Local cookies.txt already exists. Skipping creation from environment variable.")
        return

    encoded = os.getenv("COOKIES_BASE64")
    if not encoded:
        log.warning("Environment variable COOKIES_BASE64 not found. Skipping cookies.txt creation.")
        return

    try:
        decoded = base64.b64decode(encoded)
        with open("cookies.txt", "wb") as f:
            f.write(decoded)
        log.info("✅ File cookies.txt successfully created from environment variable.")
    except Exception as e:
        log.error(f"❌ Failed to decode or save cookies: {e}")

mongo_uri = os.getenv("MONGODB_URI")
if not mongo_uri:
    log.critical("Environment variable MONGODB_URI not found. Bot cannot connect to MongoDB.")
    raise ValueError("Environment variable MONGODB_URI not found. Please set it up.")

client = None
db = None
collection = None

MAX_RETRIES = 3
RETRY_DELAY = 5 

for attempt in range(MAX_RETRIES):
    try:
        log.info(f"Attempting to connect to MongoDB... (Percobaan {attempt + 1}/{MAX_RETRIES})")
        client = MongoClient(mongo_uri, serverSelectionTimeoutMS=5000, connectTimeoutMS=5000, socketTimeoutMS=5000)
        db = client["reSwan"]
        collection = db["Data collection"]
        client.admin.command('ping') 
        log.info("✅ Successfully connected to MongoDB!")
        break
    except pymongo_errors.ServerSelectionTimeoutError as err:
        log.critical(f"❌ MongoDB Server Selection Timeout: {err}. Mencoba lagi dalam {RETRY_DELAY}s.")
    except pymongo_errors.ConfigurationError as err:
        log.critical(f"❌ MongoDB Configuration Error: {err}. Mencoba lagi dalam {RETRY_DELAY}s.")
    except Exception as e:
        log.critical(f"❌ An unexpected error occurred during MongoDB connection: {e}. Mencoba lagi dalam {RETRY_DELAY}s.")
    
    if attempt == MAX_RETRIES - 1:
        raise Exception("MongoDB connection failed after multiple retries.") from e

    time.sleep(RETRY_DELAY) 

leader_manager = None
try:
    from core.leader_election import LeaderElectionManager
    from keep_alive import keep_alive, set_diagnostic_provider
    leader_manager = LeaderElectionManager(mongo_client=client)
    leader_manager.start()
    set_diagnostic_provider(leader_manager.get_diagnostics)
    keep_alive()
    log.info("✅ `keep_alive.py` and `LeaderElectionManager` initiated.")
except ImportError:
    try:
        from keep_alive import keep_alive
        keep_alive()
        log.info("✅ `keep_alive.py` found and initiated.")
    except Exception:
        pass
except Exception as e:
    log.error(f"❌ Error calling keep_alive or leader election: {e}", exc_info=True)

class CogBackupView(ui.View):
    def __init__(self, ctx, files, webhook_url, log_obj):
        super().__init__(timeout=180)
        self.ctx = ctx
        self.files = files
        self.webhook_url = webhook_url
        self.log = log_obj
        self.selected_file = None
        self.message = None
        
        options = [
            discord.SelectOption(label=file, value=file, description=f"Backup file {file}")
            for file in files
        ]
        
        if len(options) > 25:
             options = options[:25]
             self.log.warning("Lebih dari 25 file .py ditemukan, hanya 25 file pertama yang ditampilkan.")

        self.file_select = ui.Select(
            placeholder="Pilih file .py untuk di-backup...",
            options=options,
            min_values=1,
            max_values=1
        )
        self.file_select.callback = self.select_callback
        self.add_item(self.file_select)
        
        self.process_button = ui.Button(
            label="Proses Backup", 
            style=discord.ButtonStyle.green, 
            disabled=True
        )
        self.process_button.callback = self.process_backup_callback
        self.add_item(self.process_button)

    async def on_timeout(self):
        if self.message:
            for item in self.children:
                item.disabled = True
            try:
                await self.message.edit(content="❌ Waktu interaksi habis (3 menit). Backup dibatalkan.", view=self)
            except:
                pass

    async def select_callback(self, interaction: discord.Interaction):
        if interaction.user != self.ctx.author:
            await interaction.response.send_message("❌ Ini bukan menu untukmu.", ephemeral=True)
            return

        self.selected_file = interaction.data['values'][0]
        self.process_button.disabled = False
        self.file_select.placeholder = f"Dipilih: {self.selected_file}"
        
        await interaction.response.edit_message(content=f"Pilih file: **{self.selected_file}**. Klik **Proses Backup** untuk melanjutkan.", view=self)

    async def process_backup_callback(self, interaction: discord.Interaction):
        if interaction.user != self.ctx.author:
            await interaction.response.send_message("❌ Ini bukan tombol untukmu.", ephemeral=True)
            return

        if not self.selected_file:
            await interaction.response.send_message("❌ Harap pilih file terlebih dahulu.", ephemeral=True)
            return
        
        for item in self.children:
            item.disabled = True
        await interaction.response.edit_message(content=f"⚙️ Memproses backup file: **{self.selected_file}**...", view=self)
        
        file_path = os.path.join("cogs", self.selected_file)
        
        try:
            with open(file_path, 'rb') as f:
                file_content = f.read()
            
            success = await self.send_file_to_webhook(self.selected_file, file_content)
            
            if success:
                await self.message.edit(content=f"✅ Backup file **{self.selected_file}** berhasil dan telah dikirim ke webhook!", view=self)
            else:
                await self.message.edit(content=f"❌ Gagal mengirim backup file **{self.selected_file}** ke webhook. Cek log bot.", view=self)
                
        except FileNotFoundError:
            await self.message.edit(content=f"❌ File **{self.selected_file}** tidak ditemukan di folder `cogs/`.", view=self)
            self.log.error(f"File {file_path} tidak ditemukan saat backup.")
        except Exception as e:
            await self.message.edit(content=f"❌ Terjadi error saat memproses backup: {e}", view=self)
            self.log.error(f"Error saat backup {file_path}: {e}", exc_info=True)
            
        self.stop()

    async def send_file_to_webhook(self, filename, content):
        if not self.webhook_url:
            self.log.warning("Variabel BACKUP_WEBHOOK_URL tidak ditemukan. Backup ke webhook dilewati.")
            return False

        file_obj = discord.File(io.BytesIO(content), filename=filename)
        
        embed = discord.Embed(
            title="💾 Backup File Cog",
            description=f"File **`{filename}`** berhasil di-backup.",
            color=discord.Color.blue(),
            timestamp=datetime.now(timezone.utc)
        )
        embed.add_field(name="Diinisiasi oleh", value=f"{self.ctx.author.name} (`{self.ctx.author.id}`)", inline=False)
        
        async with aiohttp.ClientSession() as session:
            webhook = discord.Webhook.from_url(self.webhook_url, session=session)
            try:
                _expect_webhook(self.webhook_url)
                await webhook.send(
                    content="**Backup File Cog (.py)**", 
                    file=file_obj, 
                    embed=embed,
                    username="Cog Backup Notifier"
                )
                self.log.info(f"✅ File backup {filename} berhasil dikirim ke webhook.")
                return True
            except Exception as e:
                self.log.error(f"❌ Gagal mengirim file backup ke webhook: {e}", exc_info=True)
                return False

intents = discord.Intents.default()
intents.messages = True
intents.message_content = True
intents.guilds = True
intents.members = True
intents.voice_states = True

member_cache_flags = discord.MemberCacheFlags(voice=True)

class RTMBot(commands.Bot):
    def dispatch(self, event_name: str, /, *args, **kwargs):
        handler = getattr(self, "_offline_dispatch_handler", None)
        if callable(handler):
            return handler(event_name, *args, **kwargs)
        return super().dispatch(event_name, *args, **kwargs)

    async def add_cog(self, cog, /, *args, **kwargs):
        await super().add_cog(cog, *args, **kwargs)
        wrapper = globals().get("_wrap_cog_tasks_for_offline")
        if callable(wrapper):
            wrapper(cog)


bot = RTMBot(
    command_prefix=("!", "?"),
    intents=intents,
    member_cache_flags=member_cache_flags,
    chunk_guilds_at_startup=False,
    help_command=None,
    max_messages=None,
)
bot.mongo_client = client
bot.leader_manager = leader_manager
bot._bot_offline_mode = False
_BOT_TOGGLE_COMMANDS = {"toggle_status", "botstatus", "setoffline", "setonline"}
_BOT_MAINTENANCE_COMMANDS = _BOT_TOGGLE_COMMANDS | {"act", "setact", "statusbot"}
_BOT_MAINTENANCE_CUSTOM_IDS = {"act_select", "act_custom_modal"}
_BOT_OFFLINE_LIFECYCLE_EVENTS = {
    "connect", "ready", "resumed", "disconnect",
    "shard_connect", "shard_ready", "shard_resumed",
    "error", "socket_raw_receive", "socket_raw_send",
}

def _is_bot_owner_user(user) -> bool:
    if not user:
        return False
    owner_env = os.getenv("BOT_OWNER_ID") or os.getenv("OWNER_ID") or "1000737066822410311"
    uid = getattr(user, "id", user)
    if str(uid) == str(owner_env):
        return True
    app_owner = getattr(bot, "owner_id", None)
    if app_owner and uid == app_owner:
        return True
    app_owners = getattr(bot, "owner_ids", None)
    if app_owners and uid in app_owners:
        return True
    return False

def is_bot_offline() -> bool:
    lm = getattr(bot, "leader_manager", None)
    lm_mode = getattr(lm, "maintenance_mode", None)
    if lm_mode is not None:
        return bool(lm_mode)
    return bool(getattr(bot, "_bot_offline_mode", False))

def _cancel_background_cog_tasks():
    mod_cog = _get_moderation_cog()
    if mod_cog is not None:
        for pending_task in list((getattr(mod_cog, "_panel_debounce_tasks", None) or {}).values()):
            try:
                if pending_task and not pending_task.done():
                    pending_task.cancel()
            except Exception:
                pass
        if hasattr(mod_cog, "_panel_dirty_guilds") and isinstance(mod_cog._panel_dirty_guilds, set):
            mod_cog._panel_dirty_guilds.clear()

    social_cog = bot.get_cog("SocialChecker")
    if social_cog is not None:
        p_tasks = getattr(social_cog, "_platform_tasks", None)
        if isinstance(p_tasks, dict):
            for key, task in list(p_tasks.items()):
                try:
                    if task and not task.done():
                        task.cancel()
                except Exception:
                    pass
                p_tasks.pop(key, None)

def load_bot_offline_state_from_db() -> bool:
    raw_status = None
    mongo_ok = False
    if client is not None:
        try:
            doc = client["reSwan"]["moderation_status"].find_one({"_id": "data/status.json"})
            if doc and isinstance(doc.get("data"), dict):
                raw_status = str(doc["data"].get("status", "online")).strip().lower()
                mongo_ok = True
        except Exception as e:
            log.warning(f"[OFFLINE_MODE] Gagal membaca status dari MongoDB: {e}")

    if not mongo_ok:
        try:
            if os.path.exists("data/status.json"):
                with open("data/status.json", "r", encoding="utf-8") as f:
                    local_data = json.load(f)
                    if isinstance(local_data, dict):
                        raw_status = str(local_data.get("status", "online")).strip().lower()
        except Exception:
            pass

    if raw_status is None:
        raw_status = "online"

    is_off = raw_status in ("dnd", "offline")
    bot._bot_offline_mode = is_off
    lm = getattr(bot, "leader_manager", None)
    if lm is not None:
        lm.maintenance_mode = is_off
    if mongo_ok:
        try:
            os.makedirs("data", exist_ok=True)
            with open("data/status.json", "w", encoding="utf-8") as f:
                json.dump({"status": "dnd" if is_off else "online"}, f, indent=4)
        except Exception:
            pass
    log.info(f"[OFFLINE_MODE] Initial status ({'MongoDB' if mongo_ok else 'local fallback'}): {'MAINTENANCE' if is_off else 'ONLINE'}")
    return is_off

async def _apply_bot_presence_for_state(offline: bool) -> bool:
    act_obj = None
    try:
        from cogs.activity import load_activity
        data = load_activity() or {}
        act_type = data.get("type", "watching")
        act_name = data.get("name", "Kestabilan Server")
        if act_type == "watching":
            act_obj = discord.Activity(type=discord.ActivityType.watching, name=act_name)
        elif act_type == "listening":
            act_obj = discord.Activity(type=discord.ActivityType.listening, name=act_name)
        else:
            act_obj = discord.Game(name=act_name)
    except Exception:
        act_obj = discord.Activity(type=discord.ActivityType.watching, name="Kestabilan Server")

    try:
        await bot.change_presence(status=discord.Status.online, activity=act_obj)
        return True
    except Exception as e:
        log.warning(f"[OFFLINE_MODE] Gagal set presence online: {e}")
        return False

async def set_bot_offline_mode(offline: bool, actor=None) -> dict:
    status_val = "dnd" if offline else "online"
    payload = {"status": status_val}

    def _write_local_status():
        os.makedirs("data", exist_ok=True)
        with open("data/status.json", "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=4)

    if client is not None:
        try:
            await asyncio.to_thread(
                lambda: client["reSwan"]["moderation_status"].replace_one(
                    {"_id": "data/status.json"},
                    {"_id": "data/status.json", "data": payload},
                    upsert=True,
                )
            )
        except Exception as e:
            log.warning(f"[OFFLINE_MODE] Gagal menyimpan status ke MongoDB, perubahan dibatalkan: {e}")
            return {"ok": False, "offline": is_bot_offline(), "presence_ok": False, "error": str(e)}
        try:
            _write_local_status()
        except Exception as e:
            log.warning(f"[OFFLINE_MODE] Gagal menulis cermin status lokal: {e}")
    else:
        try:
            _write_local_status()
        except Exception as e:
            log.warning(f"[OFFLINE_MODE] Gagal menyimpan status lokal, perubahan dibatalkan: {e}")
            return {"ok": False, "offline": is_bot_offline(), "presence_ok": False, "error": str(e)}

    bot._bot_offline_mode = bool(offline)
    lm = getattr(bot, "leader_manager", None)
    if lm is not None:
        lm.maintenance_mode = bool(offline)

    mod_cog = _get_moderation_cog()
    if mod_cog is not None:
        mod_cog.status = dict(payload)
    if offline:
        _cancel_background_cog_tasks()

    if offline:
        for vc in list(getattr(bot, "voice_clients", []) or []):
            try:
                await vc.disconnect(force=True)
            except Exception:
                pass

    presence_ok = await _apply_bot_presence_for_state(bool(offline))

    if mod_cog is not None and hasattr(mod_cog, "update_panel"):
        for g in list(getattr(bot, "guilds", []) or []):
            try:
                await mod_cog.update_panel(g, force=True)
            except TypeError:
                try:
                    await mod_cog.update_panel(g)
                except Exception:
                    pass
            except Exception:
                pass

    who = getattr(actor, "id", actor) or "System"
    log.info(f"[OFFLINE_MODE] Status bot diubah menjadi {'MAINTENANCE (tampil online, fitur nonaktif)' if offline else 'ONLINE'} oleh {who}.")
    return {"ok": True, "offline": bool(offline), "presence_ok": bool(presence_ok), "error": None}

bot.is_bot_owner = _is_bot_owner_user
bot.is_bot_offline = is_bot_offline
bot.load_bot_offline_state_from_db = load_bot_offline_state_from_db
bot.set_bot_offline_mode = set_bot_offline_mode

def _orig_bot_dispatch(event_name: str, *args, **kwargs):
    return commands.Bot.dispatch(bot, event_name, *args, **kwargs)

def _extract_message_command_name(content: str) -> str:
    txt = (content or "").strip()
    for pfx in ("!", "?"):
        if txt.startswith(pfx):
            body = txt[len(pfx):].strip()
            return body.split()[0].lower() if body else ""
    return ""

async def _send_offline_interaction_notice(interaction: discord.Interaction):
    try:
        if hasattr(interaction, "response") and not interaction.response.is_done():
            await interaction.response.send_message(
                "🟡 Bot sedang dalam mode **Maintenance** oleh Owner. Bot tampil online, tapi semua fitur dinonaktifkan sementara.",
                ephemeral=True,
            )
    except Exception:
        pass

def _is_cluster_leader() -> bool:
    lm = getattr(bot, "leader_manager", None)
    return lm is None or bool(getattr(lm, "is_leader", False))

def _offline_guarded_dispatch(event_name: str, *args, **kwargs):
    if not _is_cluster_leader() and event_name not in _BOT_OFFLINE_LIFECYCLE_EVENTS:
        return None

    if bot.is_bot_offline() and event_name not in _BOT_OFFLINE_LIFECYCLE_EVENTS:
        if event_name == "message" and args:
            msg = args[0]
            if (
                not getattr(getattr(msg, "author", None), "bot", True)
                and _is_bot_owner_user(getattr(msg, "author", None))
                and _extract_message_command_name(getattr(msg, "content", "")) in _BOT_MAINTENANCE_COMMANDS
            ):
                try:
                    loop = asyncio.get_running_loop()
                    loop.create_task(bot.process_commands(msg))
                    return None
                except RuntimeError:
                    return _orig_bot_dispatch(event_name, *args, **kwargs)
            return None

        if event_name == "interaction" and args:
            inter = args[0]
            data = getattr(inter, "data", None) or {}
            target_id = str(data.get("custom_id") or data.get("name") or "").strip().lower()
            if _is_bot_owner_user(getattr(inter, "user", None)) and target_id in (_BOT_MAINTENANCE_COMMANDS | _BOT_MAINTENANCE_CUSTOM_IDS):
                return _orig_bot_dispatch(event_name, *args, **kwargs)
            try:
                loop = asyncio.get_running_loop()
                loop.create_task(_send_offline_interaction_notice(inter))
            except RuntimeError:
                pass
            return None

        return None

    return _orig_bot_dispatch(event_name, *args, **kwargs)

bot._offline_dispatch_handler = _offline_guarded_dispatch
if getattr(bot, "_connection", None) is not None:
    bot._connection.dispatch = bot.dispatch
    _orig_parse_interaction_create = bot._connection.parse_interaction_create

    def _offline_guarded_parse_interaction_create(data):
        if not _is_cluster_leader():
            return None
        if bot.is_bot_offline() and isinstance(data, dict):
            inner_data = data.get("data") or {}
            target_id = str(inner_data.get("custom_id") or inner_data.get("name") or "").strip().lower()
            user_obj = (data.get("member") or {}).get("user") or data.get("user") or {}
            uid = user_obj.get("id")
            if _is_bot_owner_user(uid) and target_id in (_BOT_MAINTENANCE_COMMANDS | _BOT_MAINTENANCE_CUSTOM_IDS):
                return _orig_parse_interaction_create(data)
            try:
                inter = discord.Interaction(data=data, state=bot._connection)
                loop = asyncio.get_running_loop()
                loop.create_task(_send_offline_interaction_notice(inter))
            except Exception:
                pass
            return None
        return _orig_parse_interaction_create(data)

    bot._connection.parse_interaction_create = _offline_guarded_parse_interaction_create
    if isinstance(getattr(bot._connection, "parsers", None), dict):
        bot._connection.parsers["INTERACTION_CREATE"] = _offline_guarded_parse_interaction_create

async def _global_interaction_gate(interaction: discord.Interaction) -> bool:
    if hasattr(bot, "leader_manager") and bot.leader_manager and not bot.leader_manager.is_leader:
        return False
    return True

bot.tree.interaction_check = _global_interaction_gate

@bot.event
async def on_resumed():
    log.info("🌐 Koneksi Discord berhasil dilanjutkan.")

@bot.event
async def on_error(event, *args, **kwargs):
    if event == "on_socket_raw_receive":
        return
    log.error(f"❌ Terjadi error Discord generik pada event {event}:", exc_info=True)
    if event == "on_interaction" and args:
        inter = args[0]
        if isinstance(inter, discord.Interaction):
            try:
                target_name = "Unknown"
                if inter.data:
                    target_name = inter.data.get("name") or inter.data.get("custom_id") or "Unknown"
                log.error(f"❌ Detail interaksi: type={inter.type}, target={target_name}, user={inter.user} ({inter.user.id})")
                if not inter.response.is_done():
                    await inter.response.send_message("❌ Terjadi kendala saat memproses interaksi ini.", ephemeral=True)
                else:
                    await inter.followup.send("❌ Terjadi kendala saat memproses interaksi ini.", ephemeral=True)
            except Exception:
                pass 

@bot.event
async def on_message(message):
    if hasattr(bot, "leader_manager") and bot.leader_manager and not bot.leader_manager.is_leader:
        return
    if message.author.bot:
        return
    if not message.guild:
        lower = message.content.strip().lower()
        if lower.startswith(("!clear", "!cleardm", "!purge", "!reset", "!hapus", "clear", "cleardm")):
            return
    gemini_cog = bot.get_cog("AIAssistant") or bot.get_cog("Cyber Defense & AI Raka")
    if gemini_cog and hasattr(gemini_cog, "is_ai_trigger") and gemini_cog.is_ai_trigger(message):
        engine = getattr(bot, "licensing_engine", None)
        if engine and engine.paywall_enabled:
            owner_env = os.getenv("BOT_OWNER_ID") or os.getenv("OWNER_ID") or "1000737066822410311"
            if str(message.author.id) != str(owner_env):
                from cogs.licensing import build_license_reject_card
                from cogs.v2_layout import send_v2_message
                if message.guild:
                    is_g_lic, _ = await engine.check_guild_licensed(message.guild.id)
                    if not is_g_lic:
                        card, view = await build_license_reject_card(bot, message.author, message.guild, engine)
                        try:
                            await send_v2_message(bot, message.channel.id, [card], view=view)
                        except Exception:
                            pass
                        return
                else:
                    is_u_lic, _ = await engine.check_user_premium(message.author.id)
                    if not is_u_lic:
                        card, view = await build_license_reject_card(bot, message.author, None, engine)
                        try:
                            await send_v2_message(bot, message.channel.id, [card], view=view)
                        except Exception:
                            pass
                        return
        return
    await bot.process_commands(message)

@bot.check
async def bot_global_command_check(ctx):
    if bot.is_bot_offline():
        cmd_name = ctx.command.name.lower() if ctx.command else ""
        if _is_bot_owner_user(ctx.author) and cmd_name in _BOT_MAINTENANCE_COMMANDS:
            return True
        return False
    try:
        from cogs.licensing import global_check_command_access
        return await global_check_command_access(ctx)
    except ImportError:
        return True

async def _clear_guild_command_overrides(guilds) -> int:
    cleared = 0
    for g in list(guilds):
        try:
            bot.tree.clear_commands(guild=g)
            await bot.tree.sync(guild=g)
            cleared += 1
            await asyncio.sleep(0.25)
        except Exception as e:
            log.warning(f"[AUTO-SYNC] Gagal membersihkan command guild '{getattr(g, 'name', g)}': {e}")
    return cleared

async def _sync_guild_only_commands(guilds) -> tuple:
    guild_count = 0
    last_count = 0
    for g in list(guilds):
        try:
            bot.tree.clear_commands(guild=g)
            bot.tree.copy_global_to(guild=g)
            synced = await bot.tree.sync(guild=g)
            guild_count += 1
            last_count = len(synced)
            await asyncio.sleep(0.25)
        except Exception as e:
            log.warning(f"[AUTO-SYNC] Gagal sync command ke guild '{getattr(g, 'name', g)}': {e}")
    return guild_count, last_count

async def _clear_global_commands_registry() -> bool:
    app_id = getattr(bot, "application_id", None) or (bot.user.id if bot.user else None)
    if not app_id:
        return False
    try:
        await bot.http.bulk_upsert_global_commands(app_id, [])
        return True
    except Exception as e:
        log.warning(f"[AUTO-SYNC] Gagal membersihkan Global Slash Commands: {e}")
        return False

@bot.event
async def on_ready():
    log.info(f"Bot {bot.user} is now online and ready!")
    log.info(f"Total server: {len(bot.guilds)}")
    await _apply_bot_presence_for_state(bot.is_bot_offline())
    if bot.is_bot_offline():
        log.info("[OFFLINE_MODE] Bot aktif dalam mode Maintenance: tampil online dengan activity, semua panel & fitur dibekukan (status dibaca dari MongoDB).")
    else:
        lm = getattr(bot, "leader_manager", None)
        if lm is None or getattr(lm, "is_leader", False):
            await _refresh_all_modpanels_now(clear_watchdog_flag=True)
        else:
            log.info("[MOD_PANEL] Leader lease belum diperoleh saat on_ready; menjadwalkan refresh ModPanel setelah menjadi leader.")
            _schedule_modpanel_sync_on_leader()
    try:
        if not _is_cluster_leader():
            log.info("[AUTO-SYNC] Melewati sinkronisasi command tree karena instance berada pada mode standby.")
        elif bot.guilds:
            guild_count, cmd_count = await _sync_guild_only_commands(bot.guilds)
            global_cleared = False
            if guild_count > 0:
                if not getattr(bot, "_global_cmds_cleared", False):
                    global_cleared = await _clear_global_commands_registry()
                    if global_cleared:
                        bot._global_cmds_cleared = True
                else:
                    global_cleared = True
            log.info(f"[AUTO-SYNC] Berhasil menyinkronkan {cmd_count} Slash Commands secara instan ke {guild_count} server (global_cleared={global_cleared}).")
        else:
            synced = await bot.tree.sync()
            log.info(f"[AUTO-SYNC] Berhasil menyinkronkan {len(synced)} Slash Commands ke Discord!")
    except Exception as e:
        log.warning(f"[AUTO-SYNC] Gagal sinkronisasi command tree: {e}")

@bot.event
async def on_guild_join(guild):
    if hasattr(bot, "leader_manager") and bot.leader_manager and not bot.leader_manager.is_leader:
        return
    try:
        await _sync_guild_only_commands([guild])
    except Exception:
        pass
    JOIN_WEBHOOK_URL = _infra_webhook_url("join") or _infra_webhook_url("action_log") or _infra_webhook_url("log")
    if not JOIN_WEBHOOK_URL:
        log.warning(f"Bot joined '{guild.name}' but JOIN_WEBHOOK_URL is not set. Skipping notification.")
        return

    invite_link = "Tidak dapat membuat invite (kurang izin)."
    for channel in guild.text_channels:
        if channel.permissions_for(guild.me).create_instant_invite:
            try:
                invite = await channel.create_invite(max_age=0, max_uses=0, reason="Notifikasi Bot Join")
                invite_link = invite.url
                break
            except Exception as e:
                log.error(f"Gagal membuat invite untuk server {guild.name}: {e}")
                break

    embed = discord.Embed(
        title="🎉 Bot Bergabung ke Server Baru!",
        description=f"Bot telah ditambahkan ke server **{guild.name}**.",
        color=0x00FF00,
        timestamp=datetime.now(timezone.utc)
    )

    if guild.icon:
        embed.set_thumbnail(url=guild.icon.url)

    embed.add_field(name="👑 Pemilik Server", value=f"{guild.owner.mention} (`{guild.owner.id}`)", inline=False)
    embed.add_field(name="👥 Jumlah Anggota", value=str(guild.member_count), inline=True)
    embed.add_field(name="🆔 ID Server", value=f"`{guild.id}`", inline=True)
    embed.add_field(name="🔗 Link Invite", value=invite_link, inline=False)
    embed.set_footer(text=f"Total server saat ini: {len(bot.guilds)}")

    payload = {"embeds": [embed.to_dict()], "username": "Notifikasi Server"}
    async with aiohttp.ClientSession() as session:
        try:
            _expect_webhook(JOIN_WEBHOOK_URL)
            async with session.post(JOIN_WEBHOOK_URL, json=payload) as response:
                if not response.ok:
                    log.error(f"Gagal mengirim notifikasi join server ke webhook: Status {response.status}")
                else:
                    log.info(f"Notifikasi join server '{guild.name}' berhasil dikirim.")
        except Exception as e:
            log.error(f"Terjadi error saat mengirim notifikasi join server: {e}")

@bot.event
async def on_guild_remove(guild):
    if hasattr(bot, "leader_manager") and bot.leader_manager and not bot.leader_manager.is_leader:
        return
    JOIN_WEBHOOK_URL = _infra_webhook_url("join") or _infra_webhook_url("action_log") or _infra_webhook_url("log")
    if not JOIN_WEBHOOK_URL:
        log.warning(f"Bot was removed from '{guild.name}' but JOIN_WEBHOOK_URL is not set. Skipping notification.")
        return

    embed = discord.Embed(
        title="💔 Bot Dikeluarkan dari Server",
        description=f"Bot telah dikeluarkan dari server **{guild.name}**.",
        color=0xFF0000, 
        timestamp=datetime.now(timezone.utc)
    )

    if guild.icon:
        embed.set_thumbnail(url=guild.icon.url)
    
    owner_info = f"{guild.owner.mention} (`{guild.owner.id}`)" if guild.owner else "Tidak diketahui"
    embed.add_field(name="👑 Pemilik Server", value=owner_info, inline=False)
    embed.add_field(name="👥 Jumlah Anggota", value=str(guild.member_count), inline=True)
    embed.add_field(name="🆔 ID Server", value=f"`{guild.id}`", inline=True)
    embed.set_footer(text=f"Total server saat ini: {len(bot.guilds)}")

    payload = {"embeds": [embed.to_dict()], "username": "Notifikasi Server"}
    async with aiohttp.ClientSession() as session:
        try:
            _expect_webhook(JOIN_WEBHOOK_URL)
            async with session.post(JOIN_WEBHOOK_URL, json=payload) as response:
                if not response.ok:
                    log.error(f"Gagal mengirim notifikasi keluar server ke webhook: Status {response.status}")
                else:
                    log.info(f"Notifikasi keluar server '{guild.name}' berhasil dikirim.")
        except Exception as e:
            log.error(f"Terjadi error saat mengirim notifikasi keluar server: {e}")


async def push_to_github(file_path, content_str):
    token = os.getenv("GITHUB_TOKEN")
    repo = os.getenv("GITHUB_REPO")
    branch = os.getenv("GITHUB_BRANCH", "main")
    
    if not token or not repo:
        return False, "GITHUB_TOKEN atau GITHUB_REPO tidak diatur di .env"
        
    url = f"https://api.github.com/repos/{repo}/contents/{file_path}"
    headers = {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github.v3+json"
    }
    
    async with aiohttp.ClientSession() as session:
        sha = None
        async with session.get(url, headers=headers) as resp:
            if resp.status == 200:
                data = await resp.json()
                sha = data['sha']
                
        encoded_content = base64.b64encode(content_str.encode('utf-8')).decode('utf-8')
        payload = {
            "message": f"Auto-backup: Update {file_path} via Bot",
            "content": encoded_content,
            "branch": branch
        }
        if sha:
            payload["sha"] = sha
            
        async with session.put(url, headers=headers, json=payload) as resp:
            if resp.status in [200, 201]:
                return True, "Berhasil push ke GitHub"
            else:
                err_text = await resp.text()
                return False, f"HTTP {resp.status}: {err_text}"

async def send_backup_to_webhook(backup_data):
    BACKUP_WEBHOOK_URL = _infra_webhook_url("backup")
    if not BACKUP_WEBHOOK_URL:
        log.warning("Variabel BACKUP_WEBHOOK_URL tidak ditemukan. Backup ke webhook dilewati.")
        return False

    try:
        payload = {
            "content": f"✅ Backup database berhasil dikirim pada <t:{int(datetime.now(timezone.utc).timestamp())}:F>."
        }
        
        zip_buffer = io.BytesIO()
        with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
            for file_path, content in backup_data.items():
                filename = os.path.basename(file_path)
                string_content = json.dumps(content, indent=4, ensure_ascii=False)
                zip_file.writestr(filename, string_content)
        
        zip_buffer.seek(0)
        
        async with aiohttp.ClientSession() as session:
            form = aiohttp.FormData()
            form.add_field(
                'file',
                zip_buffer,
                filename='backup.zip',
                content_type='application/zip'
            )
            
            form.add_field('payload_json', json.dumps(payload), content_type='application/json')
            
            _expect_webhook(BACKUP_WEBHOOK_URL)
            async with session.post(BACKUP_WEBHOOK_URL, data=form) as response:
                if not response.ok:
                    log.error(f"Gagal mengirim backup ke webhook: Status {response.status}, Respon: {await response.text()}")
                    return False
                log.info("✅ Backup berhasil dikirim ke webhook.")
                return True
    except Exception as e:
        log.error(f"❌ Terjadi error saat mengirim backup ke webhook: {e}", exc_info=True)
        return False

@bot.command()
@commands.is_owner()
async def backupnow(ctx):
    from cogs import secret_store

    await ctx.send("⚙️ Memulai proses backup ke MongoDB dan sinkronisasi ke GitHub...")
    backup_data = {}

    if not client:
        await ctx.send("❌ MongoDB client tidak aktif. Backup dibatalkan.", ephemeral=True)
        log.error("MongoDB client is None, cannot perform backupnow.")
        return

    try:
        client.admin.command('ping')
    except Exception as e:
        await ctx.send(f"❌ Gagal terhubung ke MongoDB untuk backup: {e}", ephemeral=True)
        log.error(f"MongoDB ping failed for backupnow command: {e}", exc_info=True)
        return

    directories_to_scan = ['.', 'data/', 'config/']
    github_success_count = 0
    github_fail_count = 0

    for directory in directories_to_scan:
        if not os.path.isdir(directory):
            log.warning(f"Direktori '{directory}' tidak ditemukan, dilewati.")
            continue
        
        for filename in os.listdir(directory):
            file_path = os.path.join(directory, filename)
            if filename.endswith('.json') and os.path.isfile(file_path):
                try:
                    with open(file_path, 'r', encoding='utf-8') as f:
                        json_data = json.load(f)
                        if os.path.basename(file_path) == "settings.json":
                            if secret_store.is_key_configured():
                                json_data, sealed_count = secret_store.seal_settings(json_data)
                                if sealed_count:
                                    log.info(f"{sealed_count} webhook disegel sebelum upload {file_path}")
                            elif secret_store.count_plaintext_webhooks(json_data):
                                log.warning(f"Backup {file_path} dilewati: WEBHOOK_KEY belum diatur dan webhook masih plaintext.")
                                continue
                        backup_data[file_path] = json_data
                        
                        json_str = json.dumps(json_data, indent=4, ensure_ascii=False)
                        
                        github_path = file_path.replace('\\', '/')
                        if github_path.startswith('./'):
                            github_path = github_path[2:]
                            
                        success, msg = await push_to_github(github_path, json_str)
                        if success:
                            github_success_count += 1
                        else:
                            github_fail_count += 1
                            log.error(f"GitHub push failed for {github_path}: {msg}")
                            
                        log.info(f"✅ File '{file_path}' berhasil dibaca dan diproses untuk backup.")
                except Exception as e:
                    await ctx.send(f"❌ Gagal membaca/push file `{file_path}`: {e}")
                    log.error(f"❌ Gagal membaca/push file `{file_path}`: {e}", exc_info=True)

    if backup_data:
        try:
            collection.update_one(
                {"_id": "latest_backup"},
                {"$set": {
                    "backup": backup_data,
                    "timestamp": datetime.now(timezone.utc)
                }},
                upsert=True
            )
            log.info("✅ Data backup berhasil disimpan ke MongoDB.")
            
            summary_msg = f"✅ **Proses Backup Selesai!**\n"
            summary_msg += f"📦 Tersimpan di MongoDB: **{len(backup_data)}** file.\n"
            summary_msg += f"🐙 Berhasil push ke GitHub: **{github_success_count}** file.\n"
            if github_fail_count > 0:
                summary_msg += f"⚠️ Gagal push ke GitHub: **{github_fail_count}** file (cek console log)."
                
            await ctx.send(summary_msg)
        except Exception as e:
            await ctx.send(f"❌ Gagal menyimpan data ke MongoDB: {e}")
            log.error(f"❌ Gagal menyimpan data ke MongoDB: {e}", exc_info=True)
    else:
        await ctx.send("🤷 Tidak ada file .json yang ditemukan untuk di-backup.")
        log.warning("Tidak ada file .json ditemukan untuk di-backup.")

@bot.command()
@commands.is_owner()
async def sendbackup(ctx):
    if not client:
        await ctx.send("❌ MongoDB client tidak aktif.", ephemeral=True)
        log.error("MongoDB client is None, cannot perform sendbackup.")
        return

    try:
        client.admin.command('ping')
    except Exception as e:
        await ctx.send(f"❌ Gagal terhubung ke MongoDB: {e}", ephemeral=True)
        log.error(f"MongoDB ping failed for sendbackup command: {e}", exc_info=True)
        return

    try:
        stored_data = collection.find_one({"_id": "latest_backup"})
        if not stored_data or 'backup' not in stored_data:
            await ctx.send("❌ Tidak ada data backup yang tersedia.")
            log.warning("Tidak ada data backup di MongoDB.")
            return

        backup_data = stored_data["backup"]
        
        await ctx.send("🌐 Mengirim file backup ke webhook...")
        webhook_sent = await send_backup_to_webhook(backup_data)
        
        if webhook_sent:
            await ctx.send("✅ File backup berhasil dikirim ke webhook!")
            log.info("File backup berhasil dikirim ke webhook.")
        else:
            await ctx.send("❌ Gagal mengirim file backup ke webhook.")

    except Exception as e:
        await ctx.send(f"❌ Terjadi error saat mengambil data backup: {e}")
        log.error(f"❌ Terjadi error saat mengambil data backup: {e}", exc_info=True)


@bot.hybrid_command(name="sync", description="Sinkronkan perintah slash (hybrid command) bot ke Discord")
@app_commands.describe(scope="Pilih cakupan: 'guild' (instan bebas duplikat), 'all' (semua server), atau 'global'")
@commands.is_owner()
async def sync_commands(ctx: commands.Context, scope: str = "guild"):
    await ctx.defer(ephemeral=True)
    try:
        mode = (scope or "guild").strip().lower()
        if mode == "global":
            synced = await bot.tree.sync()
            bot._global_cmds_cleared = False
            target_guilds = bot.guilds or ([ctx.guild] if ctx.guild else [])
            cleared = await _clear_guild_command_overrides(target_guilds)
            msg = f"🌐 Berhasil menyinkronkan **{len(synced)}** Slash Commands secara global dan membersihkan duplikat guild di **{cleared}** server!"
        else:
            sync_all = mode in ("all", "clean", "dedupe") or (not getattr(bot, "_global_cmds_cleared", False) and bool(bot.guilds))
            if sync_all:
                target_guilds = list(bot.guilds) or ([ctx.guild] if ctx.guild else [])
            else:
                target_guilds = [ctx.guild] if ctx.guild else list(bot.guilds)
            guild_count, cmd_count = await _sync_guild_only_commands(target_guilds)
            global_cleared = False
            if guild_count > 0:
                if not getattr(bot, "_global_cmds_cleared", False) or mode in ("all", "clean", "dedupe"):
                    global_cleared = await _clear_global_commands_registry()
                    if global_cleared:
                        bot._global_cmds_cleared = True
                else:
                    global_cleared = True
            target_label = ctx.guild.name if (ctx.guild and len(target_guilds) == 1) else f"{guild_count} server"
            suffix = " (Global registry bersih tanpa duplikat)!" if global_cleared else "!"
            msg = f"⚡ Berhasil menyinkronkan **{cmd_count}** Slash Commands secara instan ke **{target_label}**{suffix}"
        await ctx.send(msg, ephemeral=True)
        log.info(msg)
    except Exception as e:
        await ctx.send(f"❌ Gagal melakukan sinkronisasi: {e}", ephemeral=True)
        log.error(f"Sync error: {e}")


@bot.command(name="reload")
@commands.is_owner()
async def reload_cog(ctx: commands.Context, cog_name: str):
    clean_name = cog_name.strip().lower()
    full_name = f"cogs.{clean_name}" if not clean_name.startswith("cogs.") else clean_name
    try:
        await bot.reload_extension(full_name)
        await ctx.send(f"✅ Cog `{full_name}` berhasil di-reload.")
        log.info(f"Cog {full_name} reloaded by {ctx.author}.")
    except Exception as e:
        await ctx.send(f"❌ Gagal me-reload cog `{full_name}`: {e}")
        log.error(f"Failed to reload {full_name}: {e}", exc_info=True)


@bot.command(name="cogbackup")
@commands.is_owner()
async def cog_backup(ctx):
    BACKUP_WEBHOOK_URL = _infra_webhook_url("backup")
    if not BACKUP_WEBHOOK_URL:
        await ctx.send("❌ Variabel **BACKUP_WEBHOOK_URL** belum diatur. Backup dibatalkan.", ephemeral=True)
        log.error("BACKUP_WEBHOOK_URL tidak ditemukan untuk cog backup.")
        return
        
    cogs_dir = "cogs"
    if not os.path.isdir(cogs_dir):
        await ctx.send(f"❌ Direktori `{cogs_dir}` tidak ditemukan. Pastikan folder 'cogs' ada di direktori kerja bot.", ephemeral=True)
        log.error(f"Direktori {cogs_dir} tidak ditemukan.")
        return

    all_files = os.listdir(cogs_dir)
    py_files = sorted([f for f in all_files if f.endswith(".py") and os.path.isfile(os.path.join(cogs_dir, f))])

    if not py_files:
        await ctx.send(f"🤷 Tidak ada file **.py** yang ditemukan di folder `{cogs_dir}`.")
        return
    
    view = CogBackupView(ctx, py_files, BACKUP_WEBHOOK_URL, log)
    
    embed = discord.Embed(
        title="📂 Backup File Cogs",
        description=f"Ditemukan **{len(py_files)}** file `.py` di folder `cogs/`. Silakan pilih file yang ingin Anda backup menggunakan menu di bawah ini. Waktu interaksi 3 menit.",
        color=discord.Color.orange()
    )
    
    message = await ctx.send(embed=embed, view=view)
    view.message = message

@cog_backup.error
async def cog_backup_error(ctx, error):
    if isinstance(error, commands.NotOwner):
        await ctx.send("❌ Command ini hanya bisa digunakan oleh Owner Bot.", ephemeral=True)
    elif isinstance(error, commands.CommandInvokeError):
        await ctx.send(f"❌ Terjadi error saat menjalankan backup: {error.original}", ephemeral=True)
        log.error(f"Error pada !cogbackup: {error.original}", exc_info=True)
    else:
        await ctx.send(f"❌ Error yang tidak terduga terjadi: {error}", ephemeral=True)
        log.error(f"Error tak terduga pada !cogbackup: {error}", exc_info=True)

@bot.event
async def on_command_error(ctx, error):
    if hasattr(ctx.command, 'on_error') or getattr(ctx, "_error_handled", False):
        return

    error = getattr(error, 'original', error)

    if isinstance(error, commands.CheckFailure):
        return

    if isinstance(error, commands.CommandNotFound):
        invoked = (ctx.invoked_with or "").lower()
        if not invoked:
            return
        gemini_cog = ctx.bot.get_cog("AIAssistant") or ctx.bot.get_cog("Cyber Defense & AI Raka")
        if gemini_cog and hasattr(gemini_cog, "is_ai_trigger") and gemini_cog.is_ai_trigger(ctx.message):
            return
        try:
            from cogs.ai_assistant_modules.conversation_context import CONVERSATIONAL_STARTERS
        except Exception:
            CONVERSATIONAL_STARTERS = {"ini", "itu", "apa", "apakah", "siapa", "siapakah", "kenapa", "mengapa", "bagaimana", "gimana", "kapan", "dimana", "kemana", "dari", "bisa", "tolong", "coba", "halo", "hai", "woi", "bro", "bang", "min", "kak", "kamu", "lu", "lo", "gue", "gw", "saya", "aku", "ada", "mau", "lagi", "udah", "sudah", "belum", "jangan", "kok", "masa", "bener", "tau", "tahu", "cerita", "jelaskan", "buatkan", "tuliskan", "berikan", "kasih", "carikan", "bikinin", "rekomendasi", "saran", "how", "what", "why", "when", "who", "where", "can", "could", "is", "are", "tell", "explain", "ai", "tanya", "gemini", "chat", "ask"}
        body_words = (ctx.message.content or "")[len(ctx.prefix or ""):].strip().split()
        if invoked in CONVERSATIONAL_STARTERS or len(invoked) <= 2 or len(body_words) >= 3:
            return
        all_cmds = set()
        for cmd in ctx.bot.commands:
            if not cmd.hidden:
                all_cmds.add(cmd.name.lower())
                for alias in cmd.aliases:
                    all_cmds.add(alias.lower())
        matches = difflib.get_close_matches(invoked, list(all_cmds), n=3, cutoff=0.70)
        embed = discord.Embed(
            title="🔍 Perintah Tidak Ditemukan",
            color=discord.Color.orange()
        )
        if matches:
            suggestions = ", ".join(f"`{ctx.prefix}{m}`" for m in matches)
            embed.description = f"Perintah `{ctx.prefix}{invoked}` tidak terdaftar di sistem.\n\nApakah maksud kamu:\n👉 {suggestions}"
        else:
            embed.description = f"Perintah `{ctx.prefix}{invoked}` tidak terdaftar di sistem.\nGunakan `{ctx.prefix}help` untuk melihat daftar perintah yang tersedia."
        try:
            await ctx.send(embed=embed, delete_after=15)
        except Exception:
            pass
        return

    embed = discord.Embed(color=discord.Color.red())

    if isinstance(error, commands.MissingPermissions):
        perms = ", ".join(f"`{p}`" for p in error.missing_permissions)
        embed.title = "🚫 Izin Tidak Cukup"
        embed.description = f"Kamu tidak memiliki izin yang diperlukan untuk perintah ini:\n{perms}"
        try: await ctx.send(embed=embed, delete_after=10)
        except: pass

    elif isinstance(error, commands.BotMissingPermissions):
        perms = ", ".join(f"`{p}`" for p in error.missing_permissions)
        embed.title = "⚠️ Izin Bot Kurang"
        embed.description = f"Bot membutuhkan izin berikut di channel ini untuk menjalankan perintah:\n{perms}"
        try: await ctx.send(embed=embed, delete_after=10)
        except: pass

    elif isinstance(error, commands.MissingRequiredArgument):
        embed.title = "📝 Parameter Kurang"
        embed.description = f"Argumen `{error.param.name}` wajib diisi!\nContoh format: `{ctx.prefix}{ctx.command.name} {ctx.command.signature}`"
        try: await ctx.send(embed=embed, delete_after=10)
        except: pass

    elif isinstance(error, (commands.MemberNotFound, commands.UserNotFound, app_commands.TransformerError)):
        ctx._error_handled = True
        embed.title = "❌ Target Tidak Ditemukan"
        embed.description = f"Member atau user yang dimaksud tidak ditemukan di server (atau sudah keluar):\n`{str(error)[:200]}`"
        try:
            if getattr(ctx, "interaction", None):
                await ctx.send(embed=embed, ephemeral=True)
            else:
                await ctx.send(embed=embed, delete_after=10)
        except Exception:
            pass
        return

    elif isinstance(error, commands.BadArgument):
        embed.title = "❌ Format Data Salah"
        embed.description = f"Data yang kamu masukkan tidak valid:\n`{str(error)}`"
        try: await ctx.send(embed=embed, delete_after=10)
        except: pass

    elif isinstance(error, commands.CommandOnCooldown):
        embed.title = "⏳ Sedang Cooldown"
        embed.description = f"Perintah ini sedang dalam jeda waktu. Coba lagi dalam **{round(error.retry_after, 1)} detik**."
        try: await ctx.send(embed=embed, delete_after=5)
        except: pass

    elif isinstance(error, commands.NotOwner):
        embed.title = "🔒 Khusus Pemilik Bot"
        embed.description = "Perintah ini hanya dapat dijalankan oleh Developer / Owner bot."
        try: await ctx.send(embed=embed, delete_after=10)
        except: pass

    elif isinstance(error, commands.NoPrivateMessage):
        try: await ctx.send("❌ Perintah ini hanya bisa digunakan di dalam server Discord.", delete_after=10)
        except: pass

    else:
        log.error(
            f"Unhandled command error in '{ctx.command}': {error}",
            exc_info=(type(error), error, error.__traceback__),
        )
        embed.title = "⚠️ Terjadi Kesalahan"
        embed.description = f"Terjadi kesalahan saat memproses perintah:\n`{str(error)[:200]}`"
        try: await ctx.send(embed=embed, delete_after=10)
        except: pass

    ctx._error_handled = True
    guild_name = ctx.guild.name if ctx.guild else "Direct Message"
    raw_cmd = getattr(getattr(ctx, "message", None), "clean_content", None) or f"/{getattr(ctx.command, 'qualified_name', 'unknown')}"
    fields = [
        {"name": "🌐 Server", "value": f"**{guild_name}** (`{getattr(ctx.guild, 'id', 'DM')}`)", "inline": True},
        {"name": "👤 Pengguna", "value": f"{ctx.author.mention} (`{ctx.author.id}`)", "inline": True},
        {"name": "⌨️ Perintah", "value": f"`{raw_cmd[:150]}`", "inline": False},
        {"name": "❌ Detail Error", "value": f"```{str(error)[:500]}```", "inline": False}
    ]
    await send_global_action_log(
        title="🚨 Command Error Detected",
        description=f"Terjadi kesalahan saat memproses perintah di server **{guild_name}**.",
        fields=fields,
        color=0xE74C3C
    )

async def send_global_action_log(title: str, description: str, fields: list = None, color: int = 0x3498DB):
    url = _infra_webhook_url("action_log") or _infra_webhook_url("log")
    if not url:
        return
    embed = {
        "title": title,
        "description": description,
        "color": color,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "footer": {"text": "RTM Bot Global Monitor • Audit Lintas Server"}
    }
    if fields:
        embed["fields"] = fields
    payload = {
        "embeds": [embed],
        "username": "RTM Bot Action Monitor"
    }
    try:
        _expect_webhook(url)
        session = getattr(bot, "session", None)
        if not session or session.closed:
            async with aiohttp.ClientSession() as s:
                await s.post(url, json=payload)
        else:
            await session.post(url, json=payload)
    except Exception as e:
        log.debug(f"[GLOBAL_ACTION_LOG_FAIL] {e}")

bot.send_global_action_log = send_global_action_log

async def send_notification_dispatch_log(source: str, platform: str, title: str, url: str, content_id: str, channel_name: str, guild_name: str = "N/A"):
    fields = [
        {"name": "📦 Pengirim (Duluan)", "value": f"**{source}**", "inline": True},
        {"name": "🌐 Platform", "value": f"`{str(platform).upper()}`", "inline": True},
        {"name": "🆔 ID Konten", "value": f"`{content_id}`", "inline": True},
        {"name": "📍 Channel Tujuan", "value": f"#{channel_name} ({guild_name})", "inline": True},
        {"name": "🔗 Judul / Tautan", "value": f"[{str(title)[:80] or url}]({url})", "inline": False},
    ]
    color = 0x2ECC71 if "notif" in str(source).lower() else 0x9B59B6
    await send_global_action_log(
        title=f"📢 Notifikasi Dipublikasikan • {source}",
        description=f"Konten baru berhasil dipublikasikan ke Discord oleh **{source}**.",
        fields=fields,
        color=color
    )

bot.send_notification_dispatch_log = send_notification_dispatch_log

@bot.event
async def on_command_completion(ctx):
    owner_id_env = os.getenv("BOT_OWNER_ID") or os.getenv("OWNER_ID") or "1000737066822410311"
    is_owner_user = (str(ctx.author.id) == str(owner_id_env))
    if not is_owner_user:
        try:
            is_owner_user = await bot.is_owner(ctx.author)
        except Exception:
            pass
    if is_owner_user:
        return

    guild_name = ctx.guild.name if ctx.guild else "Direct Message"
    guild_id = getattr(ctx.guild, 'id', 'DM')
    channel_name = getattr(ctx.channel, 'name', 'DM')
    cmd_name = f"{ctx.prefix}{ctx.command.qualified_name}"
    
    fields = [
        {"name": "🌐 Server", "value": f"**{guild_name}** (`{guild_id}`)", "inline": True},
        {"name": "📍 Channel", "value": f"#{channel_name}", "inline": True},
        {"name": "👤 Pengguna", "value": f"{ctx.author.mention} (`{ctx.author.id}`)", "inline": True},
        {"name": "⌨️ Perintah", "value": f"`{cmd_name}`", "inline": True},
        {"name": "💬 Pesan", "value": f"```{ctx.message.clean_content[:300]}```", "inline": False}
    ]
    await send_global_action_log(
        title="⚡ Command Executed",
        description=f"Perintah **{cmd_name}** berhasil dijalankan oleh {ctx.author.mention}.",
        fields=fields,
        color=0x2ECC71
    )

async def on_app_command_error_handler(interaction: discord.Interaction, error: discord.app_commands.AppCommandError):
    """Merekap setiap error Slash Command ke Webhook terpusat."""
    inner_err = getattr(error, "original", error)
    if isinstance(inner_err, app_commands.TransformerError):
        msg = f"❌ Target tidak ditemukan di server atau sudah keluar (`{str(inner_err)[:150]}`)."
        try:
            if not interaction.response.is_done():
                await interaction.response.send_message(msg, ephemeral=True)
            else:
                await interaction.followup.send(msg, ephemeral=True)
        except Exception:
            pass
        return

    guild_name = interaction.guild.name if interaction.guild else "Direct Message"
    cmd_name = interaction.command.name if interaction.command else "Unknown"
    fields = [
        {"name": "🌐 Server", "value": f"**{guild_name}** (`{getattr(interaction.guild, 'id', 'DM')}`)", "inline": True},
        {"name": "👤 Pengguna", "value": f"{interaction.user.mention} (`{interaction.user.id}`)", "inline": True},
        {"name": "⌨️ Slash Command", "value": f"`/{cmd_name}`", "inline": True},
        {"name": "❌ Error", "value": f"```{str(error)[:500]}```", "inline": False}
    ]
    await send_global_action_log(
        title="🚨 Slash Command Error",
        description=f"Error pada slash command **/{cmd_name}** di server **{guild_name}**.",
        fields=fields,
        color=0xE74C3C
    )
    try:
        if not interaction.response.is_done():
            await interaction.response.send_message(f"❌ Terjadi kesalahan: `{str(error)[:150]}`", ephemeral=True)
        else:
            await interaction.followup.send(f"❌ Terjadi kesalahan: `{str(error)[:150]}`", ephemeral=True)
    except Exception:
        pass

bot.tree.on_error = on_app_command_error_handler

async def bot_global_interaction_check(interaction: discord.Interaction) -> bool:
    if hasattr(bot, "leader_manager") and bot.leader_manager and not bot.leader_manager.is_leader:
        return False
    if bot.is_bot_offline():
        cmd_name = interaction.command.name.lower() if interaction.command else ""
        if _is_bot_owner_user(interaction.user) and cmd_name in _BOT_MAINTENANCE_COMMANDS:
            return True
        await _send_offline_interaction_notice(interaction)
        return False
    try:
        from cogs.licensing import global_check_interaction_access
        return await global_check_interaction_access(interaction)
    except ImportError:
        return True

bot.tree.interaction_check = bot_global_interaction_check

_web_queue_last_error_state = False
_web_queue_consecutive_errors = 0

@tasks.loop(seconds=10.0)
async def process_web_command_queue():
    global _web_queue_last_error_state, _web_queue_consecutive_errors
    if not _is_cluster_leader():
        return
    if bot.is_bot_offline():
        return
    if not client:
        return
    try:
        col = client["rtmbot"]["bot_commands"]
        pending = await asyncio.to_thread(lambda: list(col.find({"status": "pending"}).sort("created_at", 1).limit(5)))
        if _web_queue_last_error_state:
            _web_queue_last_error_state = False
            _web_queue_consecutive_errors = 0
            log.info("✅ [WEB_QUEUE] Koneksi MongoDB pulih. Pemrosesan antrean perintah web kembali aktif.")
        for item in pending:
            doc_id = item["_id"]
            cmd_str = (item.get("command") or "").strip()
            channel_id = item.get("channel_id")
            guild_id = item.get("guild_id")
            issuer = item.get("issuer") or "Web Panel"

            if not cmd_str:
                await asyncio.to_thread(lambda: col.update_one({"_id": doc_id}, {"$set": {"status": "failed", "output": "Perintah kosong", "executed_at": datetime.now(timezone.utc).isoformat()}}))
                continue

            target_channel = None
            if channel_id:
                try:
                    target_channel = bot.get_channel(int(channel_id)) or await bot.fetch_channel(int(channel_id))
                except Exception:
                    pass

            if not target_channel and guild_id:
                try:
                    g = bot.get_guild(int(guild_id)) or await bot.fetch_guild(int(guild_id))
                    if g:
                        target_channel = g.system_channel
                        if not target_channel:
                            for ch in g.text_channels:
                                if ch.permissions_for(g.me).send_messages:
                                    target_channel = ch
                                    break
                except Exception:
                    pass

            status = "completed"
            output_lines = []
            clean_cmd = cmd_str.lstrip("!?").strip()
            parts = clean_cmd.split()
            action = item.get("action") or (parts[0].lower() if parts else "")
            args = parts[1:] if len(parts) > 1 else []

            # -------------------------------------------------------------
            # TELINGA BOT: Sinkronisasi Konfigurasi & Event-Driven Actions
            # -------------------------------------------------------------
            if action == "sync_role_panel":
                try:
                    p_guild_id = guild_id or item.get("guild_id")
                    p_msg_id = item.get("message_id") or (args[1] if len(args) > 1 else None)
                    p_chan_id = channel_id or item.get("channel_id")
                    p_data = item.get("panel_data")
                    
                    g = bot.get_guild(int(p_guild_id)) if p_guild_id else None
                    if not g and p_guild_id:
                        try: g = await bot.fetch_guild(int(p_guild_id))
                        except Exception: pass
                    
                    mod_cog = bot.get_cog("Sentinel Moderation")
                    if not mod_cog:
                        status = "failed"
                        output_lines.append("Modul Sentinel Moderation tidak ditemukan di bot.")
                    elif not g:
                        status = "failed"
                        output_lines.append(f"Guild {p_guild_id} tidak ditemukan.")
                    else:
                        try:
                            mod_cog.settings = mod_cog.load_data_from_mongo(mod_cog.settings_col, mod_cog.settings_file)
                        except Exception: pass
                        
                        if not p_data and p_msg_id:
                            g_settings = mod_cog.settings.get(str(g.id), {})
                            p_data = g_settings.get("role_panels", {}).get(str(p_msg_id))
                        
                        if not p_data or not p_msg_id:
                            status = "failed"
                            output_lines.append(f"Data panel role untuk Message ID {p_msg_id} tidak ditemukan di database.")
                        else:
                            ok = await mod_cog._sync_role_panel_message(g, p_data, str(p_msg_id))
                            if ok:
                                output_lines.append(f"Panel Role {p_msg_id} berhasil disinkronkan ke Discord.")
                            else:
                                status = "failed"
                                output_lines.append(f"Gagal memperbarui pesan panel {p_msg_id} di kanal Discord.")
                except Exception as e:
                    status = "failed"
                    output_lines.append(f"Kesalahan sinkronisasi panel role: {e}")

            elif action == "create_role_panel":
                try:
                    p_guild_id = guild_id or item.get("guild_id")
                    p_chan_id = channel_id or item.get("channel_id")
                    p_data = item.get("panel_data") or {}
                    
                    g = bot.get_guild(int(p_guild_id)) if p_guild_id else None
                    if not g and p_guild_id:
                        try: g = await bot.fetch_guild(int(p_guild_id))
                        except Exception: pass
                    
                    target_ch = None
                    if p_chan_id:
                        target_ch = bot.get_channel(int(p_chan_id))
                        if not target_ch:
                            try: target_ch = await bot.fetch_channel(int(p_chan_id))
                            except Exception: pass
                    
                    mod_cog = bot.get_cog("Sentinel Moderation")
                    if not mod_cog or not g or not target_ch or not p_data:
                        status = "failed"
                        output_lines.append("Parameter create_role_panel tidak lengkap.")
                    else:
                        from cogs.v2_layout import send_v2_message
                        card, fallback_embed, initial_view = mod_cog._build_role_panel_render(g, p_data, "temp_id")
                        new_msg_id = None
                        try:
                            components = [card, *initial_view.to_components()]
                            resp = await send_v2_message(bot, target_ch.id, components)
                            if resp and resp.get("id"):
                                new_msg_id = str(resp["id"])
                        except Exception:
                            pass
                        
                        if not new_msg_id:
                            m = await target_ch.send(embed=fallback_embed, view=initial_view)
                            new_msg_id = str(m.id)
                        
                        p_data["channel_id"] = int(target_ch.id)
                        g_str = str(g.id)
                        if g_str not in mod_cog.settings:
                            mod_cog.settings[g_str] = {}
                        if "role_panels" not in mod_cog.settings[g_str]:
                            mod_cog.settings[g_str]["role_panels"] = {}
                        mod_cog.settings[g_str]["role_panels"][new_msg_id] = p_data
                        mod_cog.save_settings()
                        await mod_cog._sync_role_panel_message(g, p_data, new_msg_id)
                        
                        for db_target in ["reSwan", "rtmbot"]:
                            try:
                                dbt = client[db_target]
                                dbt["moderation_settings"].update_one(
                                    {"_id": "data/settings.json"},
                                    {"$set": {f"data.{g_str}.role_panels.{new_msg_id}": p_data}},
                                    upsert=True
                                )
                                dbt["guild_settings"].update_one(
                                    {"guild_id": g_str},
                                    {"$set": {f"role_panels.{new_msg_id}": p_data}},
                                    upsert=True
                                )
                            except Exception: pass
                        
                        output_lines.append(f"Panel Role baru berhasil dipublikasikan ke #{target_ch.name} (Message ID: {new_msg_id}).")
                except Exception as e:
                    status = "failed"
                    output_lines.append(f"Gagal membuat panel role: {e}")

            elif action == "delete_role_panel":
                try:
                    p_guild_id = guild_id or item.get("guild_id")
                    p_chan_id = channel_id or item.get("channel_id")
                    p_msg_id = item.get("message_id") or (args[1] if len(args) > 1 else None)
                    
                    if p_chan_id and p_msg_id:
                        try:
                            ch = bot.get_channel(int(p_chan_id)) or await bot.fetch_channel(int(p_chan_id))
                            if ch:
                                m = await ch.fetch_message(int(p_msg_id))
                                if m: await m.delete()
                        except Exception: pass
                    
                    mod_cog = bot.get_cog("Sentinel Moderation")
                    if mod_cog and p_guild_id and p_msg_id:
                        g_str = str(p_guild_id)
                        if g_str in mod_cog.settings and "role_panels" in mod_cog.settings[g_str]:
                            mod_cog.settings[g_str]["role_panels"].pop(str(p_msg_id), None)
                            mod_cog.save_settings()
                    
                    for db_target in ["reSwan", "rtmbot"]:
                        try:
                            dbt = client[db_target]
                            dbt["moderation_settings"].update_one(
                                {"_id": "data/settings.json"},
                                {"$unset": {f"data.{p_guild_id}.role_panels.{p_msg_id}": ""}}
                            )
                            dbt["guild_settings"].update_one(
                                {"guild_id": str(p_guild_id)},
                                {"$unset": {f"role_panels.{p_msg_id}": ""}}
                            )
                        except Exception: pass
                    
                    output_lines.append(f"Panel Role {p_msg_id} berhasil dihapus dari Discord & database.")
                except Exception as e:
                    status = "failed"
                    output_lines.append(f"Gagal menghapus panel role: {e}")

            elif action in ("sync_channel_rules", "sync_moderation"):
                try:
                    mod_cog = bot.get_cog("Sentinel Moderation")
                    if mod_cog:
                        mod_cog.settings = mod_cog.load_data_from_mongo(mod_cog.settings_col, mod_cog.settings_file)
                        output_lines.append("Pengaturan moderasi dan aturan kanal berhasil dimuat ulang ke memori bot.")
                    else:
                        status = "failed"
                        output_lines.append("Modul Sentinel Moderation tidak ditemukan di bot.")
                except Exception as e:
                    status = "failed"
                    output_lines.append(f"Gagal memuat ulang aturan moderasi: {e}")

            elif action == "sync_leveling_config":
                try:
                    prog_cog = bot.get_cog("Progression & Economy")
                    if prog_cog:
                        prog_cog.load_data_from_mongo()
                        output_lines.append("Pengaturan Leveling & Ekonomi berhasil dimuat ulang ke memori bot.")
                    else:
                        status = "failed"
                        output_lines.append("Modul Progression & Economy tidak ditemukan di bot.")
                except Exception as e:
                    status = "failed"
                    output_lines.append(f"Gagal memuat ulang config leveling: {e}")

            elif action == "sync_game_channels":
                try:
                    game_cog = bot.get_cog("Arcade Mini-Games")
                    if game_cog:
                        from cogs.minigames import load_json_from_root
                        game_cog.allowed_channels = load_json_from_root('data/game_channels.json')
                        output_lines.append("Pengaturan kanal mini-games berhasil dimuat ulang ke memori bot.")
                    else:
                        status = "failed"
                        output_lines.append("Modul Arcade Mini-Games tidak ditemukan di bot.")
                except Exception as e:
                    status = "failed"
                    output_lines.append(f"Gagal memuat ulang kanal mini-games: {e}")

            elif not target_channel:
                status = "failed"
                output_lines.append(f"Kanal Discord tujuan tidak ditemukan untuk Guild '{guild_id}' / Channel '{channel_id}'.")
            else:
                try:

                    if action in ("clear", "purge"):
                        amount = 10
                        if args and args[0].isdigit():
                            amount = min(max(int(args[0]), 1), 100)
                        deleted = await target_channel.purge(limit=amount)
                        output_lines.append(f"Berhasil menghapus {len(deleted)} pesan di #{target_channel.name} ({target_channel.guild.name}).")
                    elif action == "slowmode":
                        sec = 0
                        if args and args[0].isdigit():
                            sec = min(max(int(args[0]), 0), 21600)
                        await target_channel.edit(slowmode_delay=sec)
                        output_lines.append(f"Slowmode #{target_channel.name} berhasil diatur ke {sec} detik.")
                    elif action == "lock":
                        overwrite = target_channel.overwrites_for(target_channel.guild.default_role)
                        overwrite.send_messages = False
                        await target_channel.set_permissions(target_channel.guild.default_role, overwrite=overwrite)
                        output_lines.append(f"Kanal #{target_channel.name} berhasil dikunci.")
                    elif action == "unlock":
                        overwrite = target_channel.overwrites_for(target_channel.guild.default_role)
                        overwrite.send_messages = None
                        await target_channel.set_permissions(target_channel.guild.default_role, overwrite=overwrite)
                        output_lines.append(f"Kanal #{target_channel.name} berhasil dibuka kembali.")
                    elif action == "say":
                        text_to_send = " ".join(args)
                        if text_to_send:
                            await target_channel.send(text_to_send)
                            output_lines.append(f"Pesan teks berhasil dikirim ke #{target_channel.name}.")
                        else:
                            status = "failed"
                            output_lines.append("Isi pesan teks kosong.")
                    elif action == "announce":
                        raw_text = " ".join(args)
                        if not raw_text:
                            status = "failed"
                            output_lines.append("Isi pengumuman tidak boleh kosong.")
                        else:
                            if "|" in raw_text:
                                a_title, a_desc = raw_text.split("|", 1)
                            else:
                                a_title, a_desc = "Pengumuman Server", raw_text
                            emb = discord.Embed(
                                title=a_title.strip(),
                                description=a_desc.strip(),
                                color=0x5865F2,
                                timestamp=datetime.now(timezone.utc)
                            )
                            if target_channel.guild.icon:
                                emb.set_thumbnail(url=target_channel.guild.icon.url)
                            emb.set_footer(text=f"Diumumkan oleh {issuer}")
                            await target_channel.send(embed=emb)
                            output_lines.append(f"Pengumuman berhasil disiarkan ke #{target_channel.name}.")
                    elif action == "poll" or "poll_data" in item:
                        p_data = item.get("poll_data") or {}
                        q = p_data.get("question") or " ".join(args) or "Jajak Pendapat Komunitas"
                        opts = p_data.get("options") or ["Setuju", "Tidak Setuju"]
                        d_days = int(p_data.get("duration_days") or 1)
                        is_multi = bool(p_data.get("multiple", False))
                        
                        from datetime import timedelta
                        poll_obj = discord.Poll(question=q, duration=timedelta(days=d_days), multiple=is_multi)
                        valid_count = 0
                        for opt in opts[:10]:
                            s_opt = str(opt).strip()
                            if s_opt:
                                poll_obj.add_answer(text=s_opt)
                                valid_count += 1
                        if valid_count >= 2:
                            await target_channel.send(poll=poll_obj)
                            output_lines.append(f"Polling '{q}' berhasil dipublikasikan ke #{target_channel.name} ({valid_count} opsi).")
                        else:
                            status = "failed"
                            output_lines.append("Polling membutuhkan minimal 2 opsi pilihan jawaban.")

                    elif action in ("broadcast", "swh", "send_webhook") or "broadcast_data" in item:
                        b_data = item.get("broadcast_data") or {}
                        b_mode = b_data.get("mode", "card")
                        outer_content = b_data.get("content") or None
                        pin_msg = bool(b_data.get("pin", False))
                        lock_ch = bool(b_data.get("lock", False))
                        auto_del = int(b_data.get("auto_delete", 0))

                        sent_msg = None
                        if b_mode == "plain_text":
                            if outer_content:
                                sent_msg = await target_channel.send(outer_content)
                                output_lines.append(f"Pesan teks berhasil disiarkan ke #{target_channel.name}.")
                            else:
                                status = "failed"
                                output_lines.append("Isi pesan teks siaran kosong.")
                        elif b_mode == "media_only":
                            m_url = b_data.get("media_url")
                            if m_url:
                                emb = discord.Embed(color=0x2b2d31)
                                emb.set_image(url=m_url)
                                sent_msg = await target_channel.send(content=outer_content, embed=emb)
                                output_lines.append(f"Media siaran berhasil dikirim ke #{target_channel.name}.")
                            else:
                                status = "failed"
                                output_lines.append("URL media tidak boleh kosong.")
                        else:
                            # Rich Card (Type 17 / Custom Embed)
                            color_val = b_data.get("color")
                            title = b_data.get("title")
                            desc = b_data.get("description")
                            media_url = b_data.get("media_url")
                            author_name = b_data.get("author")
                            author_avatar = b_data.get("avatar")
                            fields = b_data.get("fields", [])
                            buttons = b_data.get("buttons", [])

                            c_int = None
                            if color_val and str(color_val).lower() not in ("none", "transparent", ""):
                                try:
                                    c_int = int(str(color_val).lstrip("#"), 16)
                                except Exception:
                                    c_int = None

                            try:
                                from cogs.v2_layout import build_v2_card, send_v2_message
                                card = build_v2_card(
                                    title=title, description=desc, fields=fields,
                                    color=c_int, buttons=buttons, media_url=media_url
                                )
                                resp = await send_v2_message(bot, target_channel.id, [card], content=outer_content)
                                if resp:
                                    output_lines.append(f"Kartu siaran berhasil dikirim ke #{target_channel.name}.")
                                    msg_id = int(resp.get('id', 0))
                                    if pin_msg and msg_id:
                                        try:
                                            m = await target_channel.fetch_message(msg_id)
                                            await m.pin()
                                        except Exception: pass
                                    if auto_del > 0 and msg_id:
                                        async def _del_later(ch_id, m_id, sec):
                                            await asyncio.sleep(sec)
                                            try:
                                                ch = bot.get_channel(ch_id)
                                                if ch:
                                                    m = await ch.fetch_message(m_id)
                                                    await m.delete()
                                            except Exception: pass
                                        asyncio.create_task(_del_later(target_channel.id, msg_id, auto_del))
                                else:
                                    raise Exception("V2 layout send failed")
                            except Exception:
                                # Fallback standard embed
                                emb = discord.Embed(
                                    title=title, description=desc,
                                    color=c_int,
                                    timestamp=datetime.now(timezone.utc)
                                )
                                if author_name:
                                    emb.set_author(name=author_name, icon_url=author_avatar if author_avatar else None)
                                if media_url:
                                    emb.set_image(url=media_url)
                                for fld in fields:
                                    if fld.get("name") and fld.get("value"):
                                        emb.add_field(name=fld["name"], value=fld["value"], inline=bool(fld.get("inline", False)))
                                sent_msg = await target_channel.send(content=outer_content, embed=emb)
                                output_lines.append(f"Pesan siaran berhasil dikirim ke #{target_channel.name}.")
                                if pin_msg and sent_msg:
                                    try: await sent_msg.pin()
                                    except Exception: pass
                                if auto_del > 0 and sent_msg:
                                    async def _del_msg(m, sec):
                                        await asyncio.sleep(sec)
                                        try: await m.delete()
                                        except Exception: pass
                                    asyncio.create_task(_del_msg(sent_msg, auto_del))

                        if lock_ch:
                            try:
                                overwrite = target_channel.overwrites_for(target_channel.guild.default_role)
                                overwrite.send_messages = False
                                await target_channel.set_permissions(target_channel.guild.default_role, overwrite=overwrite)
                                output_lines.append(f"Kanal #{target_channel.name} berhasil dikunci.")
                            except Exception: pass

                    elif action == "ping":
                        latency_ms = round(bot.latency * 1000)
                        output_lines.append(f"Pong! Latensi bot adalah {latency_ms} ms.")
                    elif action == "kick":
                        if not args:
                            status = "failed"
                            output_lines.append("Format: kick <user_id> [alasan]")
                        else:
                            raw_uid = re.sub(r'\D', '', args[0])
                            if not raw_uid:
                                status = "failed"
                                output_lines.append("Target ID pengguna tidak valid.")
                            else:
                                reason = " ".join(args[1:]) if len(args) > 1 else "Dikeluarkan via Web Console"
                                target_member = target_channel.guild.get_member(int(raw_uid))
                                if not target_member:
                                    try:
                                        target_member = await target_channel.guild.fetch_member(int(raw_uid))
                                    except Exception:
                                        target_member = None
                                if target_member:
                                    await target_member.kick(reason=reason)
                                    output_lines.append(f"Anggota {target_member.display_name} ({target_member.id}) berhasil dikeluarkan.")
                                else:
                                    status = "failed"
                                    output_lines.append(f"Member ID {raw_uid} tidak ditemukan di server.")
                    elif action == "ban":
                        if not args:
                            status = "failed"
                            output_lines.append("Format: ban <user_id> [alasan]")
                        else:
                            raw_uid = re.sub(r'\D', '', args[0])
                            if not raw_uid:
                                status = "failed"
                                output_lines.append("Target ID pengguna tidak valid.")
                            else:
                                reason = " ".join(args[1:]) if len(args) > 1 else "Diblokir via Web Console"
                                await target_channel.guild.ban(discord.Object(id=int(raw_uid)), reason=reason)
                                output_lines.append(f"Pengguna ID {raw_uid} berhasil diblokir dari server.")
                    elif action == "unban":
                        if not args:
                            status = "failed"
                            output_lines.append("Format: unban <user_id>")
                        else:
                            raw_uid = re.sub(r'\D', '', args[0])
                            await target_channel.guild.unban(discord.Object(id=int(raw_uid)))
                            output_lines.append(f"Blokir pengguna ID {raw_uid} berhasil dicabut.")
                    elif action == "timeout":
                        if not args:
                            status = "failed"
                            output_lines.append("Format: timeout <user_id> [durasi_menit] [alasan]")
                        else:
                            raw_uid = re.sub(r'\D', '', args[0])
                            duration_mins = int(args[1]) if len(args) > 1 and args[1].isdigit() else 10
                            reason = " ".join(args[2:]) if len(args) > 2 else "Timeout via Web Console"
                            target_member = target_channel.guild.get_member(int(raw_uid))
                            if not target_member:
                                try:
                                    target_member = await target_channel.guild.fetch_member(int(raw_uid))
                                except Exception:
                                    target_member = None
                            if target_member:
                                await target_member.timeout(timedelta(minutes=duration_mins), reason=reason)
                                mod_cog = bot.get_cog("Sentinel Moderation")
                                if mod_cog and hasattr(mod_cog, "increment_timeout_counter"):
                                    await mod_cog.increment_timeout_counter()
                                output_lines.append(f"Member {target_member.display_name} berhasil dibungkam {duration_mins} menit.")
                            else:
                                status = "failed"
                                output_lines.append(f"Member ID {raw_uid} tidak ditemukan di server.")
                    elif action == "voice_disconnect":
                        if not args:
                            status = "failed"
                            output_lines.append("Format: voice_disconnect <user_id>")
                        else:
                            raw_uid = re.sub(r'\D', '', args[0])
                            target_member = target_channel.guild.get_member(int(raw_uid))
                            if target_member and target_member.voice:
                                await target_member.move_to(None)
                                output_lines.append(f"Koneksi voice {target_member.display_name} berhasil diputus.")
                            else:
                                status = "failed"
                                output_lines.append(f"Member ID {raw_uid} tidak sedang berada di kanal suara.")
                    elif action == "voicepanel":
                        leveling_cog = bot.get_cog("ProgressionSystem")
                        if leveling_cog and hasattr(leveling_cog, "build_voice_panel_card"):
                            from cogs.v2_layout import send_v2_message
                            if hasattr(leveling_cog, "_resolve_panel_member_names") and hasattr(leveling_cog, "_collect_top_voice_uids"):
                                await leveling_cog._resolve_panel_member_names(
                                    target_channel.guild,
                                    leveling_cog._collect_top_voice_uids(target_channel.guild),
                                )
                            card = leveling_cog.build_voice_panel_card(target_channel.guild)
                            await send_v2_message(bot, target_channel.id, [card])
                            output_lines.append(f"Panel Voice Leaderboard berhasil dikirim ke #{target_channel.name}.")
                        else:
                            status = "failed"
                            output_lines.append("Modul leveling & voice tidak aktif.")
                    elif action == "botinfo":
                        g_count = len(bot.guilds)
                        u_count = sum(len(g.members) for g in bot.guilds)
                        latency_ms = round(bot.latency * 1000)
                        bot_name = bot.user.display_name if bot.user else "Bot"
                        output_lines.append(f"{bot_name}: {g_count} server, sekitar {u_count} anggota, latensi {latency_ms} ms.")
                    elif action == "serverinfo":
                        g = target_channel.guild
                        output_lines.append(f"Server Info: {g.name} (ID: {g.id}) | {len(g.members)} Anggota, {len(g.channels)} Kanal.")
                    else:
                        if cmd_str.startswith(("!", "?", "/")):
                            sent_msg = await target_channel.send(cmd_str)
                            ctx = await bot.get_context(sent_msg)
                            try:
                                await sent_msg.delete()
                            except Exception:
                                pass
                            if ctx.valid:
                                await bot.invoke(ctx)
                                output_lines.append(f"Perintah `{ctx.command.qualified_name}` berhasil diproses.")
                            else:
                                output_lines.append(f"Pesan dikirim ke #{target_channel.name}.")
                        else:
                            await target_channel.send(cmd_str)
                            output_lines.append(f"Pesan berhasil diposting ke #{target_channel.name}.")
                except Exception as ex:
                    status = "failed"
                    output_lines.append(f"Terjadi kesalahan saat eksekusi: {str(ex)}")

            executed_at = datetime.now(timezone.utc).isoformat()
            output_text = "\n".join(output_lines)
            await asyncio.to_thread(lambda: col.update_one(
                {"_id": doc_id},
                {"$set": {
                    "status": status,
                    "output": output_text,
                    "executed_at": executed_at
                }}
            ))
            log.info(f"⚡ [WEB_QUEUE] {cmd_str} -> {status}")
    except Exception as e:
        _web_queue_consecutive_errors += 1
        if not _web_queue_last_error_state:
            _web_queue_last_error_state = True
            log.warning(f"⚠️ [WEB_QUEUE] Koneksi MongoDB tidak tersedia / timeout: {e}. Polling akan tetap berjalan di background secara tenang.")
        elif _web_queue_consecutive_errors % 30 == 0:
            log.warning(f"⚠️ [WEB_QUEUE] Status MongoDB masih belum terhubung (gagal {_web_queue_consecutive_errors}x): {e}")
        await asyncio.sleep(20)

@process_web_command_queue.before_loop
async def before_process_web_command_queue():
    await bot.wait_until_ready()

@process_web_command_queue.error
async def on_process_web_command_queue_error(error):
    log.warning(f"⚠️ [WEB_QUEUE] Task loop error tertangkap: {error}")

def _get_process_rss_mb() -> float:
    try:
        with open("/proc/self/statm", "r") as f:
            fields = f.read().split()
            if len(fields) >= 2:
                pages = int(fields[1])
                return (pages * os.sysconf("SC_PAGE_SIZE")) / (1024 * 1024)
    except Exception:
        pass
    return 0.0

@tasks.loop(minutes=20.0)
async def auto_memory_cleanup():
    try:
        if hasattr(bot, "_connection"):
            if hasattr(bot._connection, "_messages") and bot._connection._messages:
                try:
                    bot._connection._messages.clear()
                except Exception:
                    pass

        try:
            from cogs.leveling_modules.common import invalidate_cache
            invalidate_cache()
        except Exception:
            pass

        try:
            from cogs.fun_modules.tarot_art import _cache as tarot_cache
            tarot_cache.clear()
        except Exception:
            pass

        try:
            from cogs.card_generator_modules.common import _CMAP_CACHE
            _CMAP_CACHE.clear()
        except Exception:
            pass

        collected = gc.collect()
        trimmed = False
        try:
            import ctypes
            ctypes.CDLL("libc.so.6").malloc_trim(0)
            trimmed = True
        except Exception:
            pass

        rss_mb = _get_process_rss_mb()
        log.info(f"🧹 [MEM_CLEANUP] Siklus RAM: {collected} objek dilepas (trim={trimmed}, RSS={rss_mb:.1f}MB).")

        if rss_mb > 470.0:
            log.error(f"🚨 [OOM_PREVENTION] RAM mendekati limit 512MB ({rss_mb:.1f}MB). Melakukan graceful rotation...")
            if hasattr(bot, "leader_manager") and bot.leader_manager:
                try:
                    bot.leader_manager.release_lock()
                except Exception:
                    pass
            os._exit(0)
    except Exception as e:
        log.warning(f"⚠️ [MEM_CLEANUP] Kendala saat pembersihan memori: {e}")

@auto_memory_cleanup.before_loop
async def before_auto_memory_cleanup():
    await bot.wait_until_ready()

def _wrap_cog_tasks_for_offline(cog):
    for attr_name in dir(cog):
        if attr_name.startswith("__"):
            continue
        try:
            attr_val = getattr(cog, attr_name)
        except Exception:
            continue
        if isinstance(attr_val, tasks.Loop) and not getattr(attr_val, "_offline_wrapped", False):
            orig_coro = attr_val.coro
            async def _guarded_loop_coro(*args, __orig=orig_coro, **kwargs):
                if not _is_cluster_leader() or bot.is_bot_offline():
                    return None
                return await __orig(*args, **kwargs)
            attr_val.coro = _guarded_loop_coro
            attr_val._offline_wrapped = True

async def load_cogs():
    initial_extensions = [
        "cogs.licensing",
        "cogs.leveling", "cogs.moderation", "cogs.minigames",
        "cogs.webhook", "cogs.notif", "cogs.activity", "cogs.info", "cogs.ai_assistant", "cogs.party_games", "cogs.temp_voice", "cogs.fun",
        "cogs.social_checker",
    ]
    for extension in initial_extensions:
        try:
            await bot.load_extension(extension)
            for cog_obj in bot.cogs.values():
                _wrap_cog_tasks_for_offline(cog_obj)
            log.info(f"✅ Cog berhasil dimuat: {extension}")
        except Exception as e:
            log.error(f"❌ Cog gagal dimuat: {extension}: {e}", exc_info=True)

@tasks.loop(seconds=10.0)
async def sync_maintenance_state_loop():
    """Sinkronkan status Maintenance dari MongoDB antar-instance dan hentikan task in-flight."""
    if client is None:
        return
    try:
        doc = await asyncio.to_thread(
            lambda: client["reSwan"]["moderation_status"].find_one({"_id": "data/status.json"})
        )
    except Exception:
        return
    if not (doc and isinstance(doc.get("data"), dict)):
        return
    raw_status = str(doc["data"].get("status", "online")).strip().lower()
    db_offline = raw_status in ("dnd", "offline")
    prev_offline = bool(getattr(bot, "_bot_offline_mode", False))
    lm = getattr(bot, "leader_manager", None)
    if lm is not None:
        lm.maintenance_mode = db_offline
    if db_offline == prev_offline:
        return

    bot._bot_offline_mode = db_offline
    mod_cog = _get_moderation_cog()
    if mod_cog is not None:
        mod_cog.status = {"status": "dnd" if db_offline else "online"}
    if db_offline:
        _cancel_background_cog_tasks()
        for vc in list(getattr(bot, "voice_clients", []) or []):
            try:
                await vc.disconnect(force=True)
            except Exception:
                pass
    await _apply_bot_presence_for_state(db_offline)
    log.info(f"[OFFLINE_MODE] Sinkronisasi MongoDB lintas-instance: {'MAINTENANCE' if db_offline else 'ONLINE'}.")

@sync_maintenance_state_loop.before_loop
async def before_sync_maintenance_state_loop():
    await bot.wait_until_ready()

@bot.event
async def setup_hook():
    log.info("🚀 Memulai setup_hook dan memuat cogs...")
    await asyncio.to_thread(load_bot_offline_state_from_db)
    bot.session = aiohttp.ClientSession()
    await load_cogs()
    if not sync_maintenance_state_loop.is_running():
        sync_maintenance_state_loop.start()
        log.info("✅ Maintenance state DB sync aktif (interval 10 detik).")
    if not process_web_command_queue.is_running():
        process_web_command_queue.start()
        log.info("✅ Web command queue processor aktif.")
    if not auto_memory_cleanup.is_running():
        auto_memory_cleanup.start()
        log.info("✅ Auto memory cleanup processor aktif (interval 20 menit).")
    log.info("✅ setup_hook selesai.")

if __name__ == "__main__":
    save_cookies_from_env()
    bot.run(os.getenv("DISCORD_TOKEN"))
