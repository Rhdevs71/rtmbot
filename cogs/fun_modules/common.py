import discord

from discord.ext import commands, tasks

from discord import app_commands

import random

import re

import time

from datetime import datetime

import asyncio

import json

import logging

from pathlib import Path

from cogs.ai_assistant import generate_smart_response
from cogs import secret_store

from cogs.v2_layout import build_v2_card, send_v2_interaction, update_v2_interaction, send_v2_message, edit_v2_message

TAROT_DECK_FILE = Path(__file__).parent.parent.parent / "data" / "tarot_deck.json"

try:
    with open(TAROT_DECK_FILE, "r", encoding="utf-8") as _f:
        TAROT_DECK_DATA = json.load(_f)
except Exception:
    TAROT_DECK_DATA = []

TAROT_CARDS = {
    c.get("name", ""): c.get("upright", {}).get("meaning", "")
    for c in TAROT_DECK_DATA
} if TAROT_DECK_DATA else {
    "The Fool": "Spontanitas, awal baru, kepolosan, petualangan, potensi besar.",
    "The Magician": "Kekuatan kehendak, manifestasi, konsentrasi, kecakapan, aksi terarah.",
    "The High Priestess": "Intuisi, misteri, ketidaksadaran, suara hati, kebijaksanaan feminin.",
    "The Empress": "Kelimpahan, kreativitas, keibuan, alam, kesuburan, kenyamanan.",
    "The Emperor": "Otoritas, struktur, kontrol, stabilitas, perlindungan, figur ayah.",
    "The Hierophant": "Tradisi, konformitas, institusi, keyakinan spiritual, bimbingan.",
    "The Lovers": "Pilihan penting, keselarasan, kemitraan, cinta, nilai-nilai pribadi.",
    "The Chariot": "Tekad, kemenangan melalui usaha, kontrol diri, fokus, mengatasi rintangan.",
    "Strength": "Keberanian, kesabaran, kekuatan batin, kelembutan yang menaklukkan.",
    "The Hermit": "Introspeksi, pencarian jiwa, kesendirian, bimbingan batin, kedewasaan.",
    "Wheel of Fortune": "Perubahan nasib, siklus kehidupan, takdir, keberuntungan, peluang baru.",
    "Justice": "Keadilan, kebenaran, hukum sebab-akibat, integritas, keputusan jujur.",
    "The Hanged Man": "Perspektif baru, pengorbanan, melepaskan kontrol, menunggu dengan sabar.",
    "Death": "Transformasi besar, akhir dari suatu siklus, transisi, melepaskan yang lama.",
    "Temperance": "Keseimbangan, moderasi, kesabaran, kombinasi harmonis, kedamaian.",
    "The Devil": "Keterikatan, kecanduan, bayangan diri, materialisme berlebih, ilusi keterbatasan.",
    "The Tower": "Perubahan mendadak, kehancuran ilusi, wahyu, krisis yang membersihkan.",
    "The Star": "Harapan, pemulihan, inspirasi spiritual, kedamaian pikiran, optimisme.",
    "The Moon": "Ilusi, ketakutan batin, kecemasan, kebingungan, mimpi, intuisi tajam.",
    "The Sun": "Keceriaan, sukses, kejelasan, energi positif, vitalitas, pencapaian.",
    "Judgement": "Panggilan jiwa, evaluasi diri, kebangkitan, pengampunan, keputusan matang.",
    "The World": "Penyelesaian, integrasi, pencapaian tujuan, kebebasan, pemenuhan spiritual."
}

TAROT_THREE_POSITIONS = [
    {
        "title": "Masa Lalu (Past)",
        "desc": "Akar persoalan & fondasi energi yang membentuk situasimu saat ini"
    },
    {
        "title": "Masa Kini (Present)",
        "desc": "Kondisi nyata, tantangan aktif, dan ujian yang sedang kamu hadapi hari ini"
    },
    {
        "title": "Masa Depan (Future)",
        "desc": "Arah perkembangan energi, potensi hasil, & panduan langkah selanjutnya"
    }
]

TAROT_ROMAN = ["I", "II", "III", "IV", "V", "VI"]

TAROT_SESSION_FILE = Path(__file__).parent.parent.parent / "data" / "tarot_sessions.json"

TAROT_SESSION_TTL = 3600

PERSONALITY_DATA_FILE = Path(__file__).parent.parent.parent / "data" / "personality_questions.json"
PERSONALITY_SESSION_FILE = Path(__file__).parent.parent.parent / "data" / "personality_sessions.json"
PERSONALITY_HISTORY_FILE = Path(__file__).parent.parent.parent / "data" / "personality_history.json"
PERSONALITY_SESSION_TTL = 3600
PERSONALITY_DIM_ORDER = ("O", "C", "E", "A", "S")

log = logging.getLogger(__name__)


def _load_json_dict(path: Path) -> dict:
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_json_dict(path: Path, payload: dict) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        with open(temporary, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        temporary.replace(path)
    except Exception:
        pass


def load_tarot_sessions():
    return _load_json_dict(TAROT_SESSION_FILE)


def save_tarot_sessions(sessions):
    _save_json_dict(TAROT_SESSION_FILE, sessions)


def load_personality_bank() -> dict:
    return _load_json_dict(PERSONALITY_DATA_FILE)


def load_personality_sessions() -> dict:
    return _load_json_dict(PERSONALITY_SESSION_FILE)


def save_personality_sessions(sessions: dict) -> None:
    _save_json_dict(PERSONALITY_SESSION_FILE, sessions)


def load_personality_history() -> dict:
    return _load_json_dict(PERSONALITY_HISTORY_FILE)


def save_personality_history(history: dict) -> None:
    _save_json_dict(PERSONALITY_HISTORY_FILE, history)


def _personality_mongo_col(bot):
    client = getattr(bot, "mongo_client", None)
    if client is None:
        return None
    try:
        return client["reSwan"]["personality_profiles"]
    except Exception:
        return None


def pick_lang_text(value, lang: str = "id", fallback: str = "") -> str:
    if isinstance(value, dict):
        chosen = value.get(lang)
        if chosen is not None and str(chosen).strip():
            return str(chosen)
        alt = value.get("id") or value.get("en")
        if alt is not None:
            return str(alt)
        return fallback
    if value is None:
        return fallback
    return str(value)


def save_encrypted_personality_profile(bot, user_id: int, profile_data: dict) -> dict:
    uid = str(user_id)
    serialized = json.dumps(profile_data, ensure_ascii=False, separators=(",", ":"))
    if secret_store.is_key_configured():
        record = {
            "_id": uid,
            "encrypted": True,
            "payload": secret_store.encrypt_secret(serialized, context=f"personality:{uid}"),
            "updated_at": time.time(),
        }
    else:
        log.warning("WEBHOOK_KEY belum diatur; profil kepribadian sementara disimpan tanpa enkripsi.")
        record = {
            "_id": uid,
            "encrypted": False,
            "payload": profile_data,
            "updated_at": time.time(),
        }

    history = load_personality_history()
    history[uid] = record
    save_personality_history(history)

    col = _personality_mongo_col(bot)
    if col is not None:
        try:
            col.replace_one({"_id": uid}, dict(record), upsert=True)
        except Exception as err:
            log.warning("Gagal menyimpan profil kepribadian ke MongoDB: %s", err)

    return record


def load_encrypted_personality_profile(bot, user_id: int) -> dict | None:
    uid = str(user_id)
    record = None

    col = _personality_mongo_col(bot)
    if col is not None:
        try:
            doc = col.find_one({"_id": uid})
            if isinstance(doc, dict):
                record = doc
        except Exception as err:
            log.warning("Gagal membaca profil kepribadian dari MongoDB: %s", err)

    if not record:
        history = load_personality_history()
        candidate = history.get(uid)
        if isinstance(candidate, dict):
            record = candidate

    if not record:
        return None

    if "payload" not in record and ("archetype" in record or "dimensions" in record):
        return record

    payload = record.get("payload")
    if record.get("encrypted") or (isinstance(payload, str) and secret_store.is_encrypted(payload)):
        try:
            plaintext = secret_store.decrypt_secret(payload, context=f"personality:{uid}")
            parsed = json.loads(plaintext)
            return parsed if isinstance(parsed, dict) else None
        except (
            secret_store.SecretKeyMissing,
            secret_store.SecretDecryptError,
            secret_store.SecretContextMismatch,
            ValueError,
            TypeError,
        ) as err:
            log.warning("Gagal mendekripsi profil kepribadian user %s: %s", uid, err)
            return None

    return payload if isinstance(payload, dict) else None


def delete_personality_profile(bot, user_id: int) -> bool:
    uid = str(user_id)
    existed = False

    history = load_personality_history()
    if uid in history:
        history.pop(uid, None)
        save_personality_history(history)
        existed = True

    col = _personality_mongo_col(bot)
    if col is not None:
        try:
            res = col.delete_one({"_id": uid})
            if getattr(res, "deleted_count", 0) > 0:
                existed = True
        except Exception as err:
            log.warning("Gagal menghapus profil kepribadian dari MongoDB: %s", err)

    return existed


def build_tarot_buttons(pool, chosen_cards, finished=False):
    buttons = []
    for index, card in enumerate(pool):
        picked = next((item for item in chosen_cards if item.get("index") == index), None)
        if picked:
            buttons.append({
                "custom_id": f"tarot:pick:{index}",
                "label": ("✓ " + str(card.get("name", "Kartu")))[:80],
                "style": 3,
                "emoji": "🎴",
                "disabled": True
            })
        else:
            buttons.append({
                "custom_id": f"tarot:pick:{index}",
                "label": "Kartu " + TAROT_ROMAN[index],
                "style": 2,
                "emoji": "🎴",
                "disabled": bool(finished) or len(chosen_cards) >= 3
            })
    return buttons


def build_tarot_v2_card(author, pertanyaan, chosen_cards, pool, next_pos=None, loading=False, raka_text=None, bot_name="Bot"):
    lines = [author.mention]
    clean_q = (pertanyaan or "").strip()
    if clean_q:
        lines.append(f"🎯 **Fokus Pertanyaan:** \"{clean_q}\"")

    if loading:
        lines.append("")
        lines.append("⏳ **Raka sedang menelaah simbol tebaran dan menyusun tafsir untukmu...**")
    elif next_pos:
        step_num = len(chosen_cards) + 1
        pos_title = next_pos.get("title", "")
        lines.append("")
        lines.append(f"🎴 **Langkah {step_num} dari 3:** Pilih kartu tertutup di bawah untuk membuka **{pos_title}**.")
    elif not raka_text:
        lines.append("")
        lines.append("🔮 **Panduan Tebaran Tiga Kartu**")
        lines.append("Tenangkan pikiranmu sejenak, tarik napas perlahan, dan pusatkan perhatianmu pada hal yang sedang kamu jalani.")
        lines.append("")
        lines.append("📋 **Struktur Tebaran:**")
        lines.append("• 🏛️ **Kartu I** : Masa Lalu / Akar Fondasi Masalah")
        lines.append("• ⚡ **Kartu II** : Masa Kini / Dinamika & Rintangan Saat Ini")
        lines.append("• 🌟 **Kartu III** : Masa Depan / Potensi Peluang & Nasihat Bijak")
        lines.append("")
        lines.append("👉 **Langkah 1 dari 3:** Tekan salah satu kartu tertutup di bawah untuk membuka **Kartu I (Masa Lalu / Fondasi)**.")

    for position, item in enumerate(chosen_cards):
        card = item["card"]
        lines.append("")
        lines.append(f"## Kartu {TAROT_ROMAN[position]} — {item['pos_title']}")
        display_name = str(card.get("name", ""))
        if card.get("name_id"):
            display_name += " · " + str(card["name_id"])
        lines.append(f"### {display_name}")

        meta_parts = [item["orientation_str"]]
        arcana = card.get("arcana")
        if arcana:
            meta_parts.append(str(arcana))
        if card.get("arcana") == "Major Arcana" and card.get("number") is not None:
            meta_parts.append(f"Kartu {card['number']}")
        if card.get("suit"):
            meta_parts.append(str(card["suit"]))
        element = card.get("element")
        if element in {"Api", "Air", "Udara", "Tanah"}:
            meta_parts.append(f"Elemen {element}")
        lines.append(" · ".join(meta_parts))

        if card.get("visual"):
            lines.append(f"Simbol: {card['visual']}")
        if item.get("keywords"):
            lines.append("Kata kunci: " + " · ".join(item["keywords"]))
        if not raka_text:
            if item.get("meaning"):
                label = "Tafsir (terbalik)" if item["is_reversed"] else "Tafsir"
                lines.append(f"{label}: {item['meaning']}")
            if item.get("advice_or_warning"):
                guide_label = "Peringatan" if item["is_reversed"] else "Nasihat"
                lines.append(f"{guide_label}: {item['advice_or_warning']}")

    if raka_text:
        lines.append("")
        lines.append("## Tafsir")
        lines.append(raka_text)

    attachments = [f"slot{index + 1}.webp" for index in range(len(chosen_cards))]
    return build_v2_card(
        title="Meja Tarot",
        description="\n".join(lines),
        buttons=build_tarot_buttons(pool, chosen_cards, finished=bool(raka_text) or loading),
        attachment_filenames=attachments or None,
        media_position="top" if attachments else None,
        color=None
    )


def format_personality_bar(percent: int, width: int = 10) -> str:
    clamped = max(0, min(100, int(percent)))
    filled = round((clamped / 100) * width)
    return f"`{'█' * filled}{'░' * (width - filled)}` **{clamped}%**"


def _v2_action_button(custom_id: str, label: str, style: int = 2, emoji: str = None, disabled: bool = False) -> dict:
    payload = {
        "type": 2,
        "style": style,
        "label": str(label)[:80],
        "custom_id": custom_id,
        "disabled": bool(disabled),
    }
    if emoji:
        payload["emoji"] = {"name": emoji}
    return payload


def _attach_v2_button_rows(card: dict, rows: list) -> dict:
    valid_rows = [row for row in rows if row]
    if not valid_rows:
        return card
    components = card.setdefault("components", [])
    components.append({
        "type": 14,
        "spacing": 1,
        "divider": True,
    })
    for row in valid_rows:
        components.append({
            "type": 1,
            "components": row[:5],
        })
    return card


_PERSONALITY_UI = {
    "id": {
        "lang_title": "Asesmen Kepribadian · Pilih Bahasa",
        "lang_desc": (
            "Sebelum memulai **20 pertanyaan asesmen**, silakan pilih bahasa yang ingin kamu gunakan.\n\n"
            "• Seluruh pertanyaan, pilihan jawaban, hingga hasil analisis **Raka AI** akan menyesuaikan bahasa pilihanmu.\n"
            "• Hasil akhir akan memetakan tipe energimu (**Introvert / Ambivert / Extrovert**), profil **4-Huruf**, serta **Big Five (OCEAN)**.\n"
            "• Data hasil pribadimu disimpan **terenkripsi** dan dapat kamu hapus kapan saja."
        ),
        "lang_footer": "Klik salah satu bahasa di bawah untuk memulai asesmen.",
        "quiz_title": "Asesmen Kepribadian",
        "progress_label": "Progres",
        "selected_mark": " ✅ *(Dipilih sebelumnya)*",
        "back": "Sebelumnya",
        "cancel": "Batalkan",
        "quiz_footer": "Pilih jawaban yang paling mendekati dirimu dalam keseharian.",
        "refl_title": "Tahap Akhir · Siap Dianalisis Raka AI",
        "refl_body": (
            "Seluruh **{total} pertanyaan asesmen** telah kamu selesaikan dengan baik.\n\n"
            "Sebelum **Raka AI** menyusun evaluasi pribadimu, kamu bisa menambahkan **1 catatan refleksi singkat** *(opsional)* — misalnya tentang situasi yang sedang kamu hadapi, arah hidup, atau sisi diri yang ingin kamu pahami lebih jauh."
        ),
        "refl_note_label": "**Catatan Refleksimu:**",
        "refl_footer": "Catatan refleksi membantu Raka AI memberi analisis yang lebih personal.",
        "refl_add": "Tambah Refleksi",
        "refl_edit": "Ubah Refleksi",
        "finish": "Mulai Penilaian Raka AI",
        "loading_title": "Menyusun Profil Kepribadian…",
        "loading_body": "⏳ **Raka AI sedang menganalisis pola jawabanmu dan memetakan tipe kepribadianmu…**\nMohon tunggu beberapa detik.",
        "cancelled_title": "Asesmen Dibatalkan",
        "cancelled_body": "Sesi asesmen kepribadian dibatalkan. Kamu dapat memulai ulang kapan saja dengan perintah `/psikotes`.",
        "deleted_title": "Data Kepribadian Dihapus",
        "deleted_body": "🗑️ Seluruh riwayat hasil kepribadianmu telah dihapus secara permanen dari penyimpanan lokal maupun database.",
        "result_title": "Profil Kepribadian",
        "social_heading": "Tipe Energi Sosial",
        "mbti_heading": "Tipe Kepribadian",
        "ocean_heading": "Peta 5 Dimensi (Big Five)",
        "raka_heading": "Evaluasi Mendalam Raka AI",
        "result_footer": "Disusun sebagai bahan refleksi pengembangan diri bersama Raka AI (data tersimpan terenkripsi, bukan diagnosis klinis).",
        "dm_btn": "Kirim Salinan ke DM",
        "retry_btn": "Tes Ulang",
        "delete_btn": "Hapus Data Saya",
    },
    "en": {
        "lang_title": "Personality Assessment · Choose Language",
        "lang_desc": (
            "Before starting the **20 assessment questions**, please choose your preferred language.\n\n"
            "• All questions, answer choices, and **Raka AI's** final evaluation will follow the language you pick.\n"
            "• Your report will reveal your social energy type (**Introvert / Ambivert / Extrovert**), **4-Letter Profile**, and **Big Five (OCEAN)**.\n"
            "• Saved profiles are **encrypted** per account and can be deleted by you anytime."
        ),
        "lang_footer": "Select a language below to begin your assessment.",
        "quiz_title": "Personality Assessment",
        "progress_label": "Progress",
        "selected_mark": " ✅ *(Previously selected)*",
        "back": "Back",
        "cancel": "Cancel",
        "quiz_footer": "Pick the option that feels closest to how you naturally act day to day.",
        "refl_title": "Final Step · Ready for Raka AI Review",
        "refl_body": (
            "You have completed all **{total} assessment questions**.\n\n"
            "Before **Raka AI** writes your personal evaluation, you may add **1 short reflection note** *(optional)* — such as a current challenge, life goal, or something about yourself you want clearer insight on."
        ),
        "refl_note_label": "**Your Reflection Note:**",
        "refl_footer": "Adding a reflection note helps Raka AI tailor your evaluation.",
        "refl_add": "Add Reflection",
        "refl_edit": "Edit Reflection",
        "finish": "Start Raka AI Assessment",
        "loading_title": "Building Personality Profile…",
        "loading_body": "⏳ **Raka AI is analyzing your response patterns and mapping your personality profile…**\nPlease wait a few seconds.",
        "cancelled_title": "Assessment Cancelled",
        "cancelled_body": "Your personality assessment session was cancelled. Run `/psikotes` anytime to start fresh.",
        "deleted_title": "Personality Data Deleted",
        "deleted_body": "🗑️ Your saved personality profile has been permanently erased from both local cache and database.",
        "result_title": "Personality Profile",
        "social_heading": "Social Energy Type",
        "mbti_heading": "Personality Type",
        "ocean_heading": "5-Dimension Map (Big Five)",
        "raka_heading": "Raka AI Deep Evaluation",
        "result_footer": "Created for personal self-reflection with Raka AI (encrypted storage, not a clinical diagnosis).",
        "dm_btn": "Send Copy to DM",
        "retry_btn": "Retake Test",
        "delete_btn": "Delete My Data",
    },
}


def build_personality_v2_card(
    author,
    stage: str,
    lang: str = "id",
    total_questions: int = 20,
    current_index: int = 0,
    question_data: dict = None,
    selected_option: str = None,
    reflection_text: str = "",
    result_data: dict = None,
    for_dm: bool = False,
    has_history: bool = False,
) -> dict:
    active_lang = lang if lang in ("id", "en") else "id"
    ui = _PERSONALITY_UI[active_lang]
    mention_line = author.mention if (author and not for_dm) else f"**{getattr(author, 'display_name', 'User')}**"

    if stage == "language":
        lines = [mention_line, "", ui["lang_desc"]]
        card = build_v2_card(
            title=ui["lang_title"],
            description="\n".join(lines),
            footer=ui["lang_footer"],
            color=0x5865F2,
        )
        lang_row = [
            _v2_action_button("personality:lang:id", "Bahasa Indonesia", style=1, emoji="🇮🇩"),
            _v2_action_button("personality:lang:en", "English", style=1, emoji="🇬🇧"),
        ]
        if has_history:
            lang_row.append(
                _v2_action_button("personality:history", "Hasil Terakhir", style=2, emoji="📊")
            )
        lang_row.append(_v2_action_button("personality:cancel", "Batal / Cancel", style=4, emoji="✖️"))
        return _attach_v2_button_rows(card, [lang_row])

    if stage == "question" and question_data:
        step = current_index + 1
        filled = round((step / max(1, total_questions)) * 10)
        progress_bar = f"`{'█' * filled}{'░' * (10 - filled)}` **{step}/{total_questions}**"
        domain_text = pick_lang_text(question_data.get("domain"), active_lang)
        prompt_text = pick_lang_text(question_data.get("prompt"), active_lang)
        lines = [
            mention_line,
            "",
            f"**{ui['progress_label']}:** {progress_bar} · *{domain_text}*",
            "",
            f"### {step}. {prompt_text}",
            "",
        ]
        option_buttons = []
        for opt_key in ("A", "B", "C", "D"):
            opt = question_data.get("options", {}).get(opt_key)
            if not opt:
                continue
            marker = ui["selected_mark"] if selected_option == opt_key else ""
            opt_text = pick_lang_text(opt.get("text"), active_lang)
            opt_label = pick_lang_text(opt.get("label"), active_lang, opt_key)
            lines.append(f"**{opt_key}.** {opt_text}{marker}")
            option_buttons.append(
                _v2_action_button(
                    custom_id=f"personality:opt:{opt_key}",
                    label=opt_label,
                    style=3 if selected_option == opt_key else 1,
                )
            )
        nav_buttons = [
            _v2_action_button(
                custom_id="personality:back",
                label=ui["back"],
                style=2,
                emoji="⬅️",
                disabled=(current_index <= 0),
            ),
            _v2_action_button(
                custom_id="personality:cancel",
                label=ui["cancel"],
                style=4,
                emoji="✖️",
            ),
        ]
        card = build_v2_card(
            title=ui["quiz_title"],
            description="\n".join(lines),
            footer=ui["quiz_footer"],
            color=0x5865F2,
        )
        return _attach_v2_button_rows(card, [option_buttons, nav_buttons])

    if stage == "reflection":
        lines = [
            mention_line,
            "",
            ui["refl_body"].format(total=total_questions),
        ]
        if reflection_text:
            lines.extend(["", f"{ui['refl_note_label']}\n> {reflection_text}"])
        card = build_v2_card(
            title=ui["refl_title"],
            description="\n".join(lines),
            footer=ui["refl_footer"],
            color=0x5865F2,
        )
        row_main = [
            _v2_action_button(
                custom_id="personality:reflect",
                label=ui["refl_edit"] if reflection_text else ui["refl_add"],
                style=2,
                emoji="✍️",
            ),
            _v2_action_button(
                custom_id="personality:finish",
                label=ui["finish"],
                style=3,
                emoji="✨",
            ),
            _v2_action_button(
                custom_id="personality:back",
                label=ui["back"],
                style=2,
                emoji="⬅️",
            ),
            _v2_action_button(
                custom_id="personality:cancel",
                label=ui["cancel"],
                style=4,
                emoji="✖️",
            ),
        ]
        return _attach_v2_button_rows(card, [row_main])

    if stage == "loading":
        return build_v2_card(
            title=ui["loading_title"],
            description="\n".join([mention_line, "", ui["loading_body"]]),
            color=0xFEE75C,
        )

    if stage == "cancelled":
        return build_v2_card(
            title=ui["cancelled_title"],
            description="\n".join([mention_line, "", ui["cancelled_body"]]),
            color=0xED4245,
        )

    if stage == "deleted":
        return build_v2_card(
            title=ui["deleted_title"],
            description="\n".join([mention_line, "", ui["deleted_body"]]),
            color=0x95A5A6,
        )

    data = result_data or {}
    saved_lang = data.get("lang")
    if saved_lang in ("id", "en") and lang == "id":
        active_lang = saved_lang
        ui = _PERSONALITY_UI[active_lang]

    social = data.get("social_type", {})
    mbti = data.get("mbti", {})
    archetype = data.get("archetype", {})
    dimensions = data.get("dimensions", {})
    raka_text = str(data.get("raka_analysis", "")).strip()
    display_name = getattr(author, "display_name", data.get("user_name", "User"))

    lines = []
    if not for_dm and author:
        lines.append(author.mention)
        lines.append("")

    if social:
        s_name = pick_lang_text(social.get("name"), active_lang, "Ambivert")
        e_pct = social.get("extro_pct", 50)
        i_pct = social.get("intro_pct", 50)
        s_desc = pick_lang_text(social.get("desc"), active_lang)
        lines.append(f"### {ui['social_heading']}: **{s_name}** (`{i_pct}% Introvert · {e_pct}% Extrovert`)")
        if s_desc:
            lines.append(f"*{s_desc}*")
        lines.append("")

    if mbti and mbti.get("code"):
        m_title = pick_lang_text(mbti.get("title"), active_lang, mbti.get("code", ""))
        m_tag = pick_lang_text(mbti.get("tagline"), active_lang)
        lines.append(f"### {ui['mbti_heading']}: **{m_title}**")
        if m_tag:
            lines.append(f"*{m_tag}*")
        lines.append("")

    arch_name = pick_lang_text(archetype.get("name"), active_lang)
    arch_tag = pick_lang_text(archetype.get("tagline"), active_lang)
    if arch_name:
        lines.append(f"**{arch_name}**" + (f" — *{arch_tag}*" if arch_tag else ""))
        lines.append("")

    lines.append(f"### {ui['ocean_heading']}")
    for dim_key in PERSONALITY_DIM_ORDER:
        dim = dimensions.get(dim_key)
        if not dim:
            continue
        d_short = pick_lang_text(dim.get("short"), active_lang, dim_key)
        d_level = pick_lang_text(dim.get("level_label"), active_lang, "")
        lines.append(f"**{d_short}** ({d_level}) · {format_personality_bar(dim.get('percent', 50))}")

    if raka_text:
        lines.append("")
        lines.append(f"### {ui['raka_heading']}")
        lines.append(raka_text)

    card = build_v2_card(
        title=f"{ui['result_title']} · {display_name}",
        description="\n".join(lines),
        footer=ui["result_footer"],
        color=0x57F287,
    )
    if for_dm:
        return card
    row_result = [
        _v2_action_button("personality:dm", ui["dm_btn"], style=1, emoji="📩"),
        _v2_action_button("personality:retry", ui["retry_btn"], style=2, emoji="🔄"),
        _v2_action_button("personality:delete", ui["delete_btn"], style=4, emoji="🗑️"),
    ]
    return _attach_v2_button_rows(card, [row_result])
