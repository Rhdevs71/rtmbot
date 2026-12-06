from .common import *
from .views import *


class MemberEventsMixin:

    @commands.Cog.listener()
    async def on_raw_member_remove(self, payload: discord.RawMemberRemoveEvent):
        if hasattr(self.bot, "leader_manager") and self.bot.leader_manager and not self.bot.leader_manager.is_leader:
            return

        user = payload.user
        if not user or (self.bot.user and user.id == self.bot.user.id):
            return

        guild = self.bot.get_guild(payload.guild_id)
        if not guild:
            return

        if hasattr(self, "_sync_bot_count_on_remove"):
            self._sync_bot_count_on_remove(guild, user)

        if not user.bot:
            try:
                dm_title = f"👋 Sampai Jumpa, {user.display_name}!"
                dm_message = (
                    f"Kami dari **{guild.name}** sangat menyayangkan kepergian Anda. "
                    f"Terima kasih banyak atas waktu dan kontribusi Anda selama berada di komunitas kami. "
                    f"Semoga kita bisa bertemu lagi di masa depan! "
                    f"\n\nJika ada masalah yang membuat Anda keluar, kami mohon maaf dan berharap Anda baik-baik saja."
                )

                dm_embed = self._create_embed(
                    title=dm_title,
                    description=dm_message,
                    color=self.color_info
                )
                await user.send(embed=dm_embed)
            except discord.Forbidden:
                pass
            except Exception as e:
                log.debug(f"[GOODBYE] Gagal mengirim DM perpisahan ke {user.id}: {e}")

        guild_settings = self.get_guild_settings(guild.id)
        welcome_channel_id = guild_settings.get("welcome_channel_id")
        channel = None
        if welcome_channel_id:
            try:
                ch_id = int(welcome_channel_id)
                channel = guild.get_channel(ch_id) or await self.bot.fetch_channel(ch_id)
            except Exception as e:
                log.warning(f"[GOODBYE] Channel welcome/goodbye ({welcome_channel_id}) tidak ditemukan di {guild.name}: {e}")

        if channel and hasattr(channel, "send"):
            perms = channel.permissions_for(guild.me) if guild.me else None
            if perms and not perms.send_messages:
                log.warning(f"[GOODBYE] Bot tidak memiliki izin Send Messages di #{channel.name} ({channel.id}) pada server {guild.name}.")
            else:
                goodbye_message_content = guild_settings.get("goodbye_message", "Selamat tinggal, **{user}**. Sampai jumpa lagi! 👋")
                goodbye_title = "💔 KEHILANGAN SEORANG ANGGOTA"
                try:
                    formatted_desc = goodbye_message_content.format(user=user.display_name, guild_name=guild.name)
                except Exception:
                    formatted_desc = goodbye_message_content

                content_text = f"Sampai jumpa lagi, **{user.display_name}**..."
                member_count = guild.member_count if guild.member_count is not None else len(guild.members)
                footer_text = f"Tersisa {member_count} anggota di {guild.name}"

                can_attach = (perms is None) or perms.attach_files
                card_bytes = None
                file = None
                welcome_banner_url = (guild_settings.get("goodbye_banner_url") or guild_settings.get("welcome_banner_url") or "").strip() or None
                if not welcome_banner_url and can_attach:
                    try:
                        card_buffer = await self._create_goodbye_card(user, "SELAMAT TINGGAL!", guild=guild)
                        if card_buffer:
                            card_bytes = card_buffer.getvalue()
                            file = discord.File(fp=io.BytesIO(card_bytes), filename="goodbye.png")
                    except Exception as e:
                        log.warning(f"[GOODBYE] Error creating farewell card: {e}")

                card = build_v2_card(
                    title=goodbye_title,
                    description=formatted_desc,
                    color=None,
                    footer=footer_text,
                    attachment_filename="goodbye.png" if file else None,
                    media_url=welcome_banner_url if (welcome_banner_url and not file) else None
                )

                v2_sent = False
                try:
                    files_payload = [file] if file else None
                    res = await send_v2_message(
                        bot=self.bot,
                        channel_id=channel.id,
                        components=[card],
                        files=files_payload,
                        content=content_text
                    )
                    if res and (getattr(res, "id", None) or (isinstance(res, dict) and "id" in res and "error_msg" not in res)):
                        v2_sent = True
                    else:
                        log.warning(f"[GOODBYE] send_v2_message gagal di #{channel.name} ({channel.id}): {res}")
                except Exception as e:
                    log.warning(f"[GOODBYE] Exception saat send_v2_message di #{channel.name} ({channel.id}): {e}")

                if not v2_sent:
                    try:
                        legacy_embed = discord.Embed(
                            title=goodbye_title,
                            description=formatted_desc,
                            color=self.color_warning,
                            timestamp=discord.utils.utcnow()
                        )
                        legacy_embed.set_author(name=guild.name, icon_url=guild.icon.url if guild.icon else None)
                        legacy_embed.set_thumbnail(url=user.display_avatar.url)
                        legacy_embed.set_footer(text=footer_text)

                        fallback_file = None
                        if welcome_banner_url:
                            legacy_embed.set_image(url=welcome_banner_url)
                        elif card_bytes and can_attach:
                            fallback_file = discord.File(fp=io.BytesIO(card_bytes), filename="goodbye.png")
                            legacy_embed.set_image(url="attachment://goodbye.png")

                        if fallback_file:
                            await channel.send(content_text, embed=legacy_embed, file=fallback_file)
                        elif perms is None or perms.embed_links:
                            await channel.send(content_text, embed=legacy_embed)
                        else:
                            await channel.send(f"{content_text}\n{formatted_desc}")
                    except discord.Forbidden as e:
                        log.warning(f"[GOODBYE] Izin ditolak saat mengirim fallback goodbye ke #{channel.name} ({channel.id}): {e}")
                    except Exception as e:
                        log.error(f"[GOODBYE] Gagal mengirim fallback goodbye ke #{channel.name} ({channel.id}): {e}", exc_info=True)
        elif not welcome_channel_id:
            log.debug(f"[GOODBYE] welcome_channel_id belum diatur untuk server {guild.name} ({guild.id}).")

        guild_id_str = str(guild.id)
        member_id_str = str(user.id)

        warnings_cleared = False
        if guild_id_str in self.warnings and member_id_str in self.warnings[guild_id_str]:
            del self.warnings[guild_id_str][member_id_str]
            self.save_warnings()
            warnings_cleared = True

        log_fields = {
            "Member": f"{user} ({user.id})",
            "Nama Tampilan": user.display_name,
            "Total Anggota": guild.member_count
        }
        if warnings_cleared:
            log_fields["Data Hapus"] = "Warning History Dihapus"

        await self.log_action(
            guild,
            "🏃 Member Left Server",
            log_fields,
            self.color_warning
        )

        await self.update_panel(guild)

    @commands.Cog.listener()
    async def on_command_error(self, ctx: commands.Context, error: commands.CommandError):
        if ctx.cog != self or getattr(ctx, "_error_handled", False):
            return
        inner = getattr(error, "original", error)
        is_slash = bool(getattr(ctx, "interaction", None))
        if isinstance(inner, commands.MissingPermissions):
            ctx._error_handled = True
            embed = self._create_embed(description=f"❌ Anda tidak memiliki izin `{', '.join(inner.missing_permissions)}` untuk menjalankan perintah ini.", color=self.color_error)
            await ctx.send(embed=embed, ephemeral=True if is_slash else False, delete_after=None if is_slash else 15)
        elif isinstance(inner, commands.CommandNotFound):
            pass
        elif isinstance(inner, (commands.MemberNotFound, discord.app_commands.TransformerError)):
            ctx._error_handled = True
            await ctx.send(embed=self._create_embed(description="❌ Anggota tidak ditemukan di server atau sudah keluar.", color=self.color_error), ephemeral=True if is_slash else False)
        elif isinstance(inner, commands.UserNotFound):
            ctx._error_handled = True
            await ctx.send(embed=self._create_embed(description="❌ Pengguna tidak ditemukan.", color=self.color_error), ephemeral=True if is_slash else False)
        elif isinstance(inner, commands.BadArgument):
            ctx._error_handled = True
            await ctx.send(embed=self._create_embed(description=f"❌ Argument tidak valid: {inner}", color=self.color_error), ephemeral=True if is_slash else False, delete_after=None if is_slash else 15)
        else:
            pass

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        guild_settings = self.get_guild_settings(member.guild.id)

        if (welcome_channel_id := guild_settings.get("welcome_channel_id")) and (channel := member.guild.get_channel(welcome_channel_id)):
            welcome_message_content = guild_settings.get("welcome_message", "Selamat datang di **{guild_name}**, {user}! 🎉")
            welcome_embed_title = guild_settings.get("welcome_embed_title", "SELAMAT DATANG!")
            welcome_sender_name = guild_settings.get("welcome_sender_name", "Admin Server")
            welcome_banner_url = (guild_settings.get("welcome_banner_url") or "").strip() or None

            try:
                formatted_desc = welcome_message_content.format(user=member.mention, guild_name=member.guild.name)
            except Exception:
                formatted_desc = welcome_message_content

            content_text = f"Halo, {member.mention}! Selamat datang!"
            footer_text = f"Kamu adalah anggota ke-{member.guild.member_count}! • {member.guild.name}"

            card_bytes = None
            file = None
            if not welcome_banner_url:
                try:
                    card_buffer = await self._create_welcome_card(member, welcome_embed_title)
                    if card_buffer:
                        card_bytes = card_buffer.getvalue()
                        file = discord.File(fp=io.BytesIO(card_bytes), filename="welcome.png")
                except Exception:
                    pass

            card = build_v2_card(
                title=welcome_embed_title,
                description=formatted_desc,
                color=None,
                footer=footer_text,
                attachment_filename="welcome.png" if file else None,
                media_url=welcome_banner_url if (welcome_banner_url and not file) else None
            )

            v2_sent = False
            try:
                files_payload = [file] if file else None
                res = await send_v2_message(
                    bot=self.bot,
                    channel_id=channel.id,
                    components=[card],
                    files=files_payload,
                    content=content_text
                )
                if res and (getattr(res, "id", None) or (isinstance(res, dict) and "id" in res and "error_msg" not in res)):
                    v2_sent = True
                else:
                    print(f"[WELCOME] send_v2_message did not succeed: {res}")
            except Exception as e:
                print(f"[WELCOME] Exception during send_v2_message: {e}")

            if not v2_sent:
                try:
                    legacy_embed = discord.Embed(
                        description=formatted_desc,
                        color=self.color_welcome,
                        timestamp=discord.utils.utcnow()
                    )
                    if welcome_sender_name:
                        legacy_embed.set_author(name=welcome_sender_name, icon_url=member.guild.icon.url if member.guild.icon else None)
                    legacy_embed.title = welcome_embed_title
                    legacy_embed.set_thumbnail(url=member.display_avatar.url)
                    legacy_embed.set_footer(text=f"Kamu adalah anggota ke-{member.guild.member_count}!")

                    fallback_file = None
                    if welcome_banner_url:
                        legacy_embed.set_image(url=welcome_banner_url)
                    elif card_bytes:
                        fallback_file = discord.File(fp=io.BytesIO(card_bytes), filename="welcome.png")
                        legacy_embed.set_image(url="attachment://welcome.png")

                    if fallback_file:
                        await channel.send(content_text, embed=legacy_embed, file=fallback_file)
                    else:
                        await channel.send(content_text, embed=legacy_embed)
                except discord.Forbidden:
                    pass
                except Exception:
                    pass

        if (auto_role_id := guild_settings.get("auto_role_id")) and (role := member.guild.get_role(auto_role_id)):
            try:
                await member.add_roles(role, reason="Auto Role")
            except discord.Forbidden:
                pass

        await self.update_panel(member.guild)

    async def send_booster_announcement(self, guild: discord.Guild, member: discord.Member, is_test: bool = False):
        guild_settings = self.get_guild_settings(guild.id)
        if not is_test and not guild_settings.get("boost_enabled", True):
            return
        channel_id = guild_settings.get("boost_channel_id")
        if not channel_id:
            return
        channel = guild.get_channel(channel_id)
        if not channel or not channel.permissions_for(guild.me).send_messages:
            return

        cache_key = f"{guild.id}:{member.id}"
        now = time.time()
        if not is_test:
            if cache_key in self._recent_boosters and (now - self._recent_boosters[cache_key]) < 30:
                return
            self._recent_boosters[cache_key] = now

        boost_count = guild.premium_subscription_count or 1
        tier_map = {0: "Level 0", 1: "Tier 1", 2: "Tier 2", 3: "Tier 3"}
        tier = tier_map.get(guild.premium_tier, f"Tier {guild.premium_tier}")

        ai_shoutout = None
        if guild_settings.get("boost_ai_greeting", True):
            gemini_cog = self.bot.get_cog("AIAssistant") or self.bot.get_cog("Cyber Defense & AI Raka")
            if gemini_cog and hasattr(gemini_cog, "generate_booster_shoutout"):
                try:
                    ai_shoutout = await gemini_cog.generate_booster_shoutout(guild.name, member.display_name, boost_count, tier)
                except Exception:
                    ai_shoutout = None

        default_msg = (
            "🎉 **BOOSTER BARU!** Makasih banyak {user_mention} udah nge-boost **{server}**! 💜\n"
            "Dukungan kamu bikin tongkrongan ini makin ramai, seru, dan asik. Selamat nongkrong bareng kita semua! 🚀✨"
        )
        raw_template = guild_settings.get("boost_message") or default_msg
        try:
            formatted_msg = raw_template.format(
                user=member.display_name,
                user_mention=member.mention,
                server=guild.name,
                boost_count=boost_count,
                tier=tier,
                guild_name=guild.name
            )
        except Exception:
            formatted_msg = raw_template

        card_description = ai_shoutout if ai_shoutout else formatted_msg

        display_mode = guild_settings.get("boost_display_mode", "card_and_message")
        custom_bg_url = guild_settings.get("boost_image_url")

        files = []
        attachment_fn = None
        if display_mode != "message_only":
            try:
                from cogs.card_generator import generate_booster_card
                card_buf = await generate_booster_card(self.bot, guild, member, boost_count, tier, custom_bg_url=custom_bg_url)
                if card_buf:
                    files = [discord.File(card_buf, filename="booster_card.png")]
                    attachment_fn = "booster_card.png"
            except Exception:
                files = []
                attachment_fn = None

        if display_mode == "card_only" and files:
            try:
                await channel.send(content=f"🚀 **Server Boosted by {member.mention}!**", file=files[0])
                return
            except Exception:
                pass

        from cogs.v2_layout import build_v2_card, send_v2_message
        card = build_v2_card(
            title=f"🚀 Server Boosted! • {guild.name}",
            description=card_description,
            fields=[
                {"name": "✨ Booster", "value": f"{member.mention} (`{member.name}`)"}
            ],
            color=0xC2A649,
            media_url=custom_bg_url if not attachment_fn else None,
            attachment_filename=attachment_fn,
            footer="Server Boost • Makasih udah support!"
        )

        sent = False
        try:
            res = await send_v2_message(self.bot, channel.id, [card], files=files if files else None)
            if not (isinstance(res, dict) and "error_msg" in res):
                sent = True
        except Exception:
            sent = False

        if not sent:
            legacy_embed = discord.Embed(
                title=f"🚀 Server Boosted! • {guild.name}",
                description=card_description,
                color=0xC2A649
            )
            legacy_embed.add_field(name="✨ Booster", value=f"{member.mention} (`{member.name}`)", inline=True)
            legacy_embed.set_footer(text="Server Boost • Makasih udah support!")
            if files:
                legacy_embed.set_image(url="attachment://booster_card.png")
                await channel.send(embed=legacy_embed, file=files[0])
            else:
                if custom_bg_url:
                    legacy_embed.set_image(url=custom_bg_url)
                await channel.send(embed=legacy_embed)

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member):
        if before.premium_since is None and after.premium_since is not None:
            self.bot.loop.create_task(self.send_booster_announcement(after.guild, after))

        if not before.is_timed_out() and after.is_timed_out():
            key = (after.id, after.guild.id)
            now = time.time()
            last_t = getattr(self, "_recent_auto_timeouts", {}).get(key, 0)
            if now - last_t > 15:
                if not hasattr(self, "_recent_auto_timeouts"):
                    self._recent_auto_timeouts = {}
                self._recent_auto_timeouts[key] = now
                self.bot.loop.create_task(self.increment_timeout_counter(user_id=after.id, guild_id=after.guild.id))

    @commands.Cog.listener()

    async def get_images_from_message(self, message: discord.Message):
        images = []
        for att in message.attachments:
            if any(att.filename.lower().endswith(ext) for ext in IMAGE_EXTENSIONS):
                try:
                    img_data = await att.read()
                    def _proc(data):
                        im = Image.open(io.BytesIO(data))
                        if im.mode in ('RGBA', 'P'):
                            im = im.convert('RGB')
                        im.thumbnail((800, 800))
                        return im
                    img = await asyncio.to_thread(_proc, img_data)
                    images.append(img)
                except Exception:
                    pass
        if len(images) < 3 and message.content:
            candidate_urls = extract_candidate_image_urls(message.content)
            if message.embeds:
                for emb in message.embeds:
                    if emb.image and emb.image.url and emb.image.url not in candidate_urls:
                        candidate_urls.append(emb.image.url)
                    if emb.thumbnail and emb.thumbnail.url and emb.thumbnail.url not in candidate_urls:
                        candidate_urls.append(emb.thumbnail.url)
            if candidate_urls:
                timeout = aiohttp.ClientTimeout(total=3.5, connect=2.0)
                headers = {
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                }
                async with aiohttp.ClientSession(timeout=timeout, headers=headers) as session:
                    for url in candidate_urls[:3]:
                        if len(images) >= 3:
                            break
                        url_img = await fetch_image_from_url(url, session=session)
                        if url_img:
                            images.append(url_img)
        return images

    def is_phishing_url(self, url: str) -> bool:
        domain = url.split('//')[-1].split('/')[0].lower().replace('www.', '')
        is_whitelisted = any(domain == wl.lower() or domain.endswith(f".{wl.lower()}") for wl in self.domain_whitelist)
        if is_whitelisted:
            return False
        url_lower = url.lower()
        has_bad_tld = any(tld in url_lower for tld in self.suspicious_tlds)
        has_bad_keyword = any(kw in url_lower for kw in self.sensitive_keywords)
        return has_bad_tld and has_bad_keyword
