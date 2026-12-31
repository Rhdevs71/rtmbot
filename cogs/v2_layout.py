import discord
import json
import logging
import mimetypes
import os

log = logging.getLogger(__name__)

_ATTACHMENT_MIME_MAP = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".mp4": "video/mp4",
    ".mov": "video/quicktime",
    ".webm": "video/webm",
}


def _guess_attachment_content_type(filename: str) -> str:
    ext = os.path.splitext(str(filename or "").strip().lower())[1]
    if ext in _ATTACHMENT_MIME_MAP:
        return _ATTACHMENT_MIME_MAP[ext]
    guessed, _ = mimetypes.guess_type(str(filename or ""))
    return guessed or "application/octet-stream"


def build_v2_card(title: str = None, description: str = None, fields: list = None, color: int = None, buttons: list = None, footer: str = None, media_url: str = None, attachment_filename: str = None, attachment_filenames: list = None, media_position: str = None):
    text_components = []
    media_components = []

    content_text = ""
    if title:
        content_text += f"# {title}\n"
    if description:
        content_text += f"{description}\n\n"

    if fields:
        for field in fields:
            name = field.get("name", "")
            value = field.get("value", "")
            content_text += f"**{name}**\n{value}\n\n"

    all_attachments = []
    if attachment_filenames:
        all_attachments.extend([str(fn) for fn in attachment_filenames if fn])
    elif attachment_filename is not None:
        all_attachments.append(str(attachment_filename))

    has_media = bool(media_url or all_attachments)

    if not has_media and footer:
        content_text += f"*{footer}*"

    if content_text.strip():
        stripped = content_text.strip()
        if len(stripped) <= 4000:
            text_components.append({
                "type": 10,
                "content": stripped
            })
        else:
            cut_limit = 3920
            cut_pos = stripped.rfind("\n", 0, cut_limit)
            if cut_pos < 3000:
                cut_pos = stripped.rfind(" ", 0, cut_limit)
            if cut_pos < 3000:
                cut_pos = cut_limit
            safe_text = stripped[:cut_pos].rstrip() + "\n\n*(Teks terpotong agar sesuai batas Discord)*"
            text_components.append({
                "type": 10,
                "content": safe_text
            })

    if has_media:
        if all_attachments:
            chunk_size = 4
            for c_idx in range(0, len(all_attachments), chunk_size):
                chunk = all_attachments[c_idx:c_idx + chunk_size]
                media_items = [{"media": {"url": f"attachment://{fn}"}, "spoiler": False} for fn in chunk]
                media_components.append({
                    "type": 12,
                    "items": media_items
                })
        elif media_url:
            media_components.append({
                "type": 12,
                "items": [{
                    "media": {"url": media_url},
                    "spoiler": False
                }]
            })

        if footer:
            media_components.append({
                "type": 10,
                "content": f"*{footer}*"[:4000]
            })

    if media_position == "top":
        card_components = media_components + text_components
    else:
        card_components = text_components + media_components

    if not card_components:
        card_components.append({
            "type": 10,
            "content": "​"
        })

    if buttons:
        card_components.append({
            "type": 14,
            "spacing": 1,
            "divider": True
        })

        for row_idx in range(0, len(buttons), 5):
            button_chunk = buttons[row_idx:row_idx + 5]
            button_components = []
            for i, btn in enumerate(button_chunk):
                b = {
                    "type": 2,
                    "style": btn.get("style", 1),
                    "label": btn.get("label", "Button")
                }
                if "custom_id" in btn:
                    b["custom_id"] = btn["custom_id"]
                if "url" in btn:
                    b["url"] = btn["url"]
                if "emoji" in btn:
                    b["emoji"] = {"name": btn["emoji"]} if isinstance(btn["emoji"], str) else btn["emoji"]
                if "disabled" in btn:
                    b["disabled"] = bool(btn["disabled"])
                button_components.append(b)

            card_components.append({
                "type": 1,
                "components": button_components
            })

    main_card = {
        "type": 17,
        "spoiler": False,
        "components": card_components
    }
    if color is not None:
        main_card["accent_color"] = color

    return main_card


async def send_v2_message(bot, channel_id: int, components: list, files: list = None, content: str = None, view: discord.ui.View = None, allowed_mentions: dict = None):
    route = discord.http.Route('POST', '/channels/{channel_id}/messages', channel_id=channel_id)

    comp_list = list(components)
    card_has_buttons = any(
        isinstance(c, dict) and any(
            isinstance(child, dict) and child.get("type") == 1 for child in c.get("components", [])
        )
        for c in comp_list if isinstance(c, dict) and c.get("type") == 17
    )
    if view and not card_has_buttons:
        comp_list.extend(view.to_components())
    if content and str(content).strip():
        comp_list.insert(0, {
            "type": 10,
            "content": str(content).strip()[:4000]
        })

    payload = {
        "components": comp_list,
        "flags": 32768,
        "allowed_mentions": allowed_mentions if allowed_mentions is not None else {
            "parse": ["users", "roles", "everyone"]
        }
    }

    try:
        resp = None
        if files:
            payload["attachments"] = [f.to_dict(i) if hasattr(f, 'to_dict') else {"id": i, "filename": f.filename} for i, f in enumerate(files)]
            for file in files:
                if hasattr(file, 'fp') and hasattr(file.fp, 'seek'):
                    try:
                        file.fp.seek(0)
                    except Exception:
                        pass
            multipart = [{'name': 'payload_json', 'value': discord.utils._to_json(payload)}]
            for i, file in enumerate(files):
                multipart.append({
                    'name': f'files[{i}]',
                    'value': file.fp,
                    'filename': file.filename,
                    'content_type': _guess_attachment_content_type(getattr(file, 'filename', ''))
                })
            params = discord.http.MultipartParameters(payload=None, multipart=multipart, files=files)
            resp = await bot.http.send_message(channel_id, params=params)
        else:
            resp = await bot.http.request(route, json=payload)

        if view and not view.is_finished():
            msg_id = None
            if isinstance(resp, dict) and "id" in resp:
                msg_id = int(resp["id"])
            elif hasattr(resp, "id"):
                msg_id = resp.id
            register_view(bot, view, message_id=msg_id)
        return resp
    except Exception as e:
        print(f"[V2_LAYOUT] Failed to send V2 layout to channel {channel_id}: {e}")
        return {"error_msg": str(e)}


async def edit_v2_message(bot, channel_id: int, message_id: int, components: list, files: list = None, content: str = None, view: discord.ui.View = None, allowed_mentions: dict = None):
    route = discord.http.Route('PATCH', '/channels/{channel_id}/messages/{message_id}', channel_id=channel_id, message_id=message_id)
    comp_list = list(components)
    card_has_buttons = any(
        isinstance(c, dict) and any(
            isinstance(child, dict) and child.get("type") == 1 for child in c.get("components", [])
        )
        for c in comp_list if isinstance(c, dict) and c.get("type") == 17
    )
    if view and not card_has_buttons:
        comp_list.extend(view.to_components())
    if content and str(content).strip():
        comp_list.insert(0, {
            "type": 10,
            "content": str(content).strip()[:4000]
        })
    payload = {
        "components": comp_list,
        "flags": 32768,
        "allowed_mentions": allowed_mentions if allowed_mentions is not None else {
            "parse": ["users", "roles", "everyone"]
        }
    }
    try:
        resp = None
        if files:
            payload["attachments"] = [
                f.to_dict(index) if hasattr(f, "to_dict") else {"id": index, "filename": f.filename}
                for index, f in enumerate(files)
            ]
            for file in files:
                if hasattr(file, "fp") and hasattr(file.fp, "seek"):
                    try:
                        file.fp.seek(0)
                    except Exception:
                        pass
            multipart = [{"name": "payload_json", "value": discord.utils._to_json(payload)}]
            for index, file in enumerate(files):
                multipart.append({
                    "name": f"files[{index}]",
                    "value": file.fp,
                    "filename": file.filename,
                    "content_type": _guess_attachment_content_type(getattr(file, "filename", ""))
                })
            params = discord.http.MultipartParameters(payload=None, multipart=multipart, files=files)
            resp = await bot.http.edit_message(channel_id, message_id, params=params)
        else:
            resp = await bot.http.request(route, json=payload)
        if view and not view.is_finished():
            register_view(bot, view, message_id=message_id)
        return resp
    except Exception as e:
        log.exception("Gagal mengedit pesan V2 %s di channel %s: %s", message_id, channel_id, e)
        return {"error_msg": str(e)}


async def send_v2_webhook(bot, webhook, components: list, content: str = "", username: str = None, avatar_url: str = None):
    comp_list = list(components)
    if content and str(content).strip():
        comp_list.insert(0, {
            "type": 10,
            "content": str(content).strip()[:4000]
        })

    payload = {
        "components": comp_list,
        "flags": 32768,
        "allowed_mentions": {
            "parse": ["users", "roles", "everyone"]
        }
    }
    if username:
        payload["username"] = username
    if avatar_url:
        payload["avatar_url"] = avatar_url

    route = discord.http.Route('POST', f'/webhooks/{webhook.id}/{webhook.token}')
    return await bot.http.request(route, json=payload)


def register_view(bot, view: discord.ui.View, message_id: int = None):
    if not view or view.is_finished():
        return
    try:
        if view.is_persistent():
            bot.add_view(view, message_id=message_id)
        else:
            bot._connection.store_view(view, message_id)
    except Exception:
        try:
            bot._connection.store_view(view, message_id)
        except Exception:
            pass


async def send_v2_interaction(bot, interaction: discord.Interaction, card: dict, view: discord.ui.View = None, ephemeral: bool = True):
    components = [card]
    card_has_buttons = any(
        isinstance(child, dict) and child.get("type") == 1 for child in card.get("components", [])
    ) if isinstance(card, dict) and card.get("type") == 17 else False
    if view and not card_has_buttons:
        components.extend(view.to_components())

    if interaction.response.is_done():
        payload = {
            "flags": 32768 | (64 if ephemeral else 0),
            "components": components
        }
        app_id = getattr(bot, "application_id", None) or (bot.user.id if bot.user else None)
        if app_id:
            route = discord.http.Route(
                'POST',
                '/webhooks/{application_id}/{interaction_token}',
                application_id=app_id,
                interaction_token=interaction.token
            )
            try:
                resp = await bot.http.request(route, json=payload)
                if view and not view.is_finished():
                    register_view(bot, view, message_id=int(resp["id"]) if resp and "id" in resp else None)
                return resp
            except Exception as e:
                print(f"Failed to send layout followup: {e}")

        desc = ""
        for c in card.get("components", []):
            if c.get("type") == 10:
                desc += c.get("content", "")
        embed = discord.Embed(description=desc, color=card.get("accent_color", 0x3498db))
        try:
            if view:
                return await interaction.followup.send(embed=embed, view=view, ephemeral=ephemeral)
            else:
                return await interaction.followup.send(embed=embed, ephemeral=ephemeral)
        except Exception as e:
            print(f"Fallback followup.send failed: {e}")
            return None

    payload = {
        "type": 4,
        "data": {
            "flags": 32768 | (64 if ephemeral else 0),
            "components": components
        }
    }
    route = discord.http.Route(
        'POST',
        '/interactions/{interaction_id}/{interaction_token}/callback',
        interaction_id=interaction.id,
        interaction_token=interaction.token
    )

    request_success = False
    resp = None
    try:
        resp = await bot.http.request(route, json=payload)
        request_success = True
    except Exception as e:
        print(f"Failed to send layout interaction via HTTP: {e}")

    if request_success:
        try:
            interaction.response._response_type = discord.InteractionResponseType.channel_message
        except Exception:
            pass
        if view and not view.is_finished():
            try:
                register_view(bot, view)
            except Exception:
                pass
        return resp

    if not interaction.response.is_done():
        desc = ""
        for c in card.get("components", []):
            if c.get("type") == 10:
                desc += c.get("content", "")
        embed = discord.Embed(description=desc, color=card.get("accent_color", 0x3498db))
        try:
            if view:
                return await interaction.response.send_message(embed=embed, view=view, ephemeral=ephemeral)
            else:
                return await interaction.response.send_message(embed=embed, ephemeral=ephemeral)
        except Exception as e:
            print(f"Fallback send_message failed: {e}")
            return None


async def update_v2_interaction(bot, interaction: discord.Interaction, card: dict, view: discord.ui.View = None):
    components = [card]
    card_has_buttons = any(
        isinstance(child, dict) and child.get("type") == 1 for child in card.get("components", [])
    ) if isinstance(card, dict) and card.get("type") == 17 else False
    if view and not card_has_buttons:
        components.extend(view.to_components())

    if not interaction.response.is_done():
        payload = {
            "type": 7,
            "data": {
                "components": components
            }
        }
        route = discord.http.Route(
            'POST',
            '/interactions/{interaction_id}/{interaction_token}/callback',
            interaction_id=interaction.id,
            interaction_token=interaction.token
        )
        try:
            resp = await bot.http.request(route, json=payload)
            try:
                interaction.response._response_type = discord.InteractionResponseType.deferred_message_update
            except Exception:
                pass
            if view and not view.is_finished():
                msg_id = interaction.message.id if interaction.message else None
                register_view(bot, view, message_id=msg_id)
            return resp
        except Exception as e:
            print(f"[V2_LAYOUT] update_v2_interaction callback failed: {e}")

    app_id = getattr(bot, "application_id", None) or (bot.user.id if bot.user else None)
    if app_id:
        route = discord.http.Route(
            'PATCH',
            '/webhooks/{application_id}/{interaction_token}/messages/@original',
            application_id=app_id,
            interaction_token=interaction.token
        )
        try:
            resp = await bot.http.request(route, json={"components": components})
            if view and not view.is_finished():
                msg_id = interaction.message.id if interaction.message else None
                register_view(bot, view, message_id=msg_id)
            return resp
        except Exception as e:
            print(f"[V2_LAYOUT] update_v2_interaction patch failed: {e}")

    try:
        if interaction.message:
            return await edit_v2_message(bot, interaction.message.channel.id, interaction.message.id, components, view=view)
    except Exception as e:
        print(f"[V2_LAYOUT] update_v2_interaction edit message fallback failed: {e}")

    return None


async def setup(bot):
    pass

