import discord
from discord import app_commands
from discord.ext import commands

LOG_CHANNEL_ID = 1586238121366921247
STAFF_ROLE_ID = 1569283993671573524
SENIOR_ROLE_ID = 1555926197702230087


def is_staff():
    async def predicate(interaction: discord.Interaction) -> bool:
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            return False
        member = interaction.user
        return (
            member.guild_permissions.administrator
            or member.guild_permissions.manage_guild
            or any(r.id in (STAFF_ROLE_ID, SENIOR_ROLE_ID) for r in member.roles)
        )
    return app_commands.check(predicate)


def is_senior():
    async def predicate(interaction: discord.Interaction) -> bool:
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            return False
        member = interaction.user
        return (
            member.guild_permissions.administrator
            or any(r.id == SENIOR_ROLE_ID for r in member.roles)
        )
    return app_commands.check(predicate)


class UtilityCommands(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def log(self, guild: discord.Guild, title: str, description: str,
                  actor: discord.abc.User | None = None):
        channel = guild.get_channel(LOG_CHANNEL_ID)
        if channel is None:
            try:
                channel = await guild.fetch_channel(LOG_CHANNEL_ID)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                return
        if not isinstance(channel, discord.TextChannel):
            return
        embed = discord.Embed(title=title, description=description,
                              color=discord.Color.blurple(),
                              timestamp=discord.utils.utcnow())
        if actor:
            embed.set_footer(text=f"المنفذ: {actor} | ID: {actor.id}")
        try:
            await channel.send(embed=embed)
        except discord.HTTPException:
            pass

    @staticmethod
    def role_hierarchy_ok(interaction: discord.Interaction, role: discord.Role) -> bool:
        if not isinstance(interaction.user, discord.Member):
            return False
        bot_member = interaction.guild.me
        if bot_member is None or role >= bot_member.top_role:
            return False
        if not interaction.user.guild_permissions.administrator and role >= interaction.user.top_role:
            return False
        return True

    @app_commands.command(name="say", description="إرسال رسالة باسم البوت")
    @app_commands.describe(message="نص الرسالة", channel="الروم المستهدف (اختياري)")
    @is_staff()
    async def say(self, interaction: discord.Interaction, message: str,
                  channel: discord.TextChannel | None = None):
        target = channel or interaction.channel
        if not isinstance(target, discord.TextChannel):
            return await interaction.response.send_message("هذا الأمر يعمل داخل الرومات النصية فقط.", ephemeral=True)
        await target.send(message)
        await interaction.response.send_message(f"تم إرسال الرسالة في {target.mention}.", ephemeral=True)
        await self.log(interaction.guild, "إرسال رسالة باسم البوت",
                       f"الروم: {target.mention}\nالمحتوى: {message[:1500]}", interaction.user)

    @app_commands.command(name="embed", description="إنشاء رسالة Embed مخصصة")
    @app_commands.describe(title="عنوان التضمين", description="محتوى التضمين",
                           channel="الروم المستهدف (اختياري)")
    @is_staff()
    async def embed_command(self, interaction: discord.Interaction, title: str,
                            description: str, channel: discord.TextChannel | None = None):
        target = channel or interaction.channel
        if not isinstance(target, discord.TextChannel):
            return await interaction.response.send_message("حدد رومًا نصيًا.", ephemeral=True)
        em = discord.Embed(title=title[:256], description=description[:4000],
                           color=discord.Color.blurple(), timestamp=discord.utils.utcnow())
        em.set_footer(text=interaction.guild.name)
        await target.send(embed=em)
        await interaction.response.send_message(f"تم نشر الـ Embed في {target.mention}.", ephemeral=True)
        await self.log(interaction.guild, "إنشاء Embed",
                       f"الروم: {target.mention}\nالعنوان: {title[:200]}", interaction.user)

    @app_commands.command(name="announce", description="إرسال إعلان في روم محدد")
    @app_commands.describe(channel="روم الإعلان", title="عنوان الإعلان", message="نص الإعلان")
    @is_staff()
    async def announce(self, interaction: discord.Interaction, channel: discord.TextChannel,
                       title: str, message: str):
        em = discord.Embed(title=title[:256], description=message[:4000],
                           color=discord.Color.gold(), timestamp=discord.utils.utcnow())
        em.set_author(name=f"إعلان {interaction.guild.name}")
        await channel.send(embed=em)
        await interaction.response.send_message(f"تم نشر الإعلان في {channel.mention}.", ephemeral=True)
        await self.log(interaction.guild, "نشر إعلان",
                       f"الروم: {channel.mention}\nالعنوان: {title[:200]}", interaction.user)

    @app_commands.command(name="dm", description="إرسال رسالة خاصة لعضو")
    @app_commands.describe(member="العضو المستهدف", message="نص الرسالة")
    @is_staff()
    async def dm(self, interaction: discord.Interaction, member: discord.Member, message: str):
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            await member.send(message)
        except discord.Forbidden:
            return await interaction.followup.send("تعذر إرسال الخاص؛ قد تكون الرسائل الخاصة مغلقة.", ephemeral=True)
        await interaction.followup.send(f"تم إرسال الرسالة الخاصة إلى {member.mention}.", ephemeral=True)
        await self.log(interaction.guild, "إرسال رسالة خاصة",
                       f"المستلم: {member.mention} (`{member.id}`)", interaction.user)

    @app_commands.command(name="poll", description="إنشاء تصويت بخيارين")
    @app_commands.describe(question="سؤال التصويت", option1="الخيار الأول",
                           option2="الخيار الثاني", channel="الروم المستهدف (اختياري)")
    @is_staff()
    async def poll(self, interaction: discord.Interaction, question: str, option1: str,
                   option2: str, channel: discord.TextChannel | None = None):
        target = channel or interaction.channel
        if not isinstance(target, discord.TextChannel):
            return await interaction.response.send_message("حدد رومًا نصيًا.", ephemeral=True)
        em = discord.Embed(title="📊 تصويت", description=f"**{question[:800]}**\n\n🟢 {option1[:500]}\n🔴 {option2[:500]}",
                           color=discord.Color.blurple())
        msg = await target.send(embed=em)
        await msg.add_reaction("🟢")
        await msg.add_reaction("🔴")
        await interaction.response.send_message(f"تم إنشاء التصويت: {msg.jump_url}", ephemeral=True)
        await self.log(interaction.guild, "إنشاء تصويت",
                       f"الروم: {target.mention}\nالسؤال: {question[:500]}", interaction.user)

    @app_commands.command(name="firstmessage", description="الحصول على رابط أول رسالة بالروم")
    @app_commands.describe(channel="الروم المطلوب (اختياري)")
    @is_staff()
    async def firstmessage(self, interaction: discord.Interaction,
                           channel: discord.TextChannel | None = None):
        target = channel or interaction.channel
        if not isinstance(target, discord.TextChannel):
            return await interaction.response.send_message("حدد رومًا نصيًا.", ephemeral=True)
        try:
            first = None
            async for msg in target.history(limit=1, oldest_first=True):
                first = msg
            if first is None:
                return await interaction.response.send_message("الروم لا يحتوي على رسائل.", ephemeral=True)
            await interaction.response.send_message(f"أول رسالة في {target.mention}: {first.jump_url}", ephemeral=True)
        except discord.Forbidden:
            await interaction.response.send_message("البوت لا يملك صلاحية قراءة سجل الرسائل.", ephemeral=True)

    @app_commands.command(name="role-add", description="إعطاء رتبة لعضو")
    @app_commands.describe(member="العضو", role="الرتبة المراد إعطاؤها")
    @is_staff()
    async def role_add(self, interaction: discord.Interaction, member: discord.Member, role: discord.Role):
        if not self.role_hierarchy_ok(interaction, role):
            return await interaction.response.send_message("لا يمكن إعطاء هذه الرتبة بسبب ترتيب الرتب أو صلاحيات البوت.", ephemeral=True)
        if role in member.roles:
            return await interaction.response.send_message("العضو يحمل هذه الرتبة بالفعل.", ephemeral=True)
        try:
            await member.add_roles(role, reason=f"بواسطة {interaction.user} ({interaction.user.id})")
        except discord.Forbidden:
            return await interaction.response.send_message("البوت لا يملك صلاحية إدارة هذه الرتبة.", ephemeral=True)
        await interaction.response.send_message(f"تم إعطاء {role.mention} إلى {member.mention}.", ephemeral=True)
        await self.log(interaction.guild, "إضافة رتبة",
                       f"العضو: {member.mention}\nالرتبة: {role.mention}", interaction.user)

    @app_commands.command(name="role-remove", description="إزالة رتبة من عضو")
    @app_commands.describe(member="العضو", role="الرتبة المراد إزالتها")
    @is_staff()
    async def role_remove(self, interaction: discord.Interaction, member: discord.Member, role: discord.Role):
        if not self.role_hierarchy_ok(interaction, role):
            return await interaction.response.send_message("لا يمكن إزالة هذه الرتبة بسبب ترتيب الرتب أو صلاحيات البوت.", ephemeral=True)
        if role not in member.roles:
            return await interaction.response.send_message("العضو لا يحمل هذه الرتبة.", ephemeral=True)
        try:
            await member.remove_roles(role, reason=f"بواسطة {interaction.user} ({interaction.user.id})")
        except discord.Forbidden:
            return await interaction.response.send_message("البوت لا يملك صلاحية إدارة هذه الرتبة.", ephemeral=True)
        await interaction.response.send_message(f"تمت إزالة {role.mention} من {member.mention}.", ephemeral=True)
        await self.log(interaction.guild, "إزالة رتبة",
                       f"العضو: {member.mention}\nالرتبة: {role.mention}", interaction.user)

    @app_commands.command(name="role-all", description="إعطاء رتبة لجميع الأعضاء (دون البوتات)")
    @app_commands.describe(role="الرتبة المراد إعطاؤها")
    @is_senior()
    async def role_all(self, interaction: discord.Interaction, role: discord.Role):
        if not self.role_hierarchy_ok(interaction, role):
            return await interaction.response.send_message("لا يمكن إعطاء هذه الرتبة بسبب ترتيب الرتب أو صلاحيات البوت.", ephemeral=True)
        await interaction.response.defer(ephemeral=True, thinking=True)
        done, skipped, failed = 0, 0, 0
        for member in interaction.guild.members:
            if member.bot or role in member.roles:
                skipped += 1
                continue
            try:
                await member.add_roles(role, reason=f"توزيع جماعي بواسطة {interaction.user} ({interaction.user.id})")
                done += 1
            except discord.HTTPException:
                failed += 1
        await interaction.followup.send(
            f"انتهى التوزيع.\nتمت الإضافة: **{done}**\nتم التخطي: **{skipped}**\nفشل: **{failed}**",
            ephemeral=True)
        await self.log(interaction.guild, "توزيع رتبة جماعي",
                       f"الرتبة: {role.mention}\nنجح: {done} | تخطي: {skipped} | فشل: {failed}",
                       interaction.user)

    @app_commands.command(name="nick", description="تغيير اسم عضو")
    @app_commands.describe(member="العضو", nickname="الاسم الجديد")
    @is_staff()
    async def nick(self, interaction: discord.Interaction, member: discord.Member, nickname: str):
        if not interaction.user.guild_permissions.administrator and member.top_role >= interaction.user.top_role:
            return await interaction.response.send_message("لا يمكنك تغيير اسم عضو رتبته مساوية أو أعلى من رتبتك.", ephemeral=True)
        if member.top_role >= interaction.guild.me.top_role:
            return await interaction.response.send_message("رتبة العضو أعلى من رتبة البوت أو مساوية لها.", ephemeral=True)
        try:
            await member.edit(nick=nickname[:32], reason=f"بواسطة {interaction.user} ({interaction.user.id})")
        except discord.Forbidden:
            return await interaction.response.send_message("البوت لا يملك صلاحية تغيير الأسماء.", ephemeral=True)
        await interaction.response.send_message(f"تم تغيير اسم {member.mention}.", ephemeral=True)
        await self.log(interaction.guild, "تغيير اسم عضو",
                       f"العضو: {member.mention}\nالاسم الجديد: {nickname[:32]}", interaction.user)

    @app_commands.command(name="userinfo", description="عرض معلومات عضو")
    @app_commands.describe(member="العضو (اختياري)")
    @is_staff()
    async def userinfo(self, interaction: discord.Interaction, member: discord.Member | None = None):
        member = member or interaction.user
        em = discord.Embed(title=f"معلومات العضو: {member}", color=discord.Color.blurple())
        em.set_thumbnail(url=member.display_avatar.url)
        em.add_field(name="الاسم", value=member.mention, inline=True)
        em.add_field(name="المعرف", value=str(member.id), inline=True)
        em.add_field(name="تاريخ إنشاء الحساب", value=discord.utils.format_dt(member.created_at, "F"), inline=False)
        em.add_field(name="تاريخ دخول السيرفر", value=discord.utils.format_dt(member.joined_at, "F") if member.joined_at else "غير معروف", inline=False)
        em.add_field(name="الرتب", value=", ".join(r.mention for r in member.roles[1:])[:1000] or "لا توجد", inline=False)
        await interaction.response.send_message(embed=em, ephemeral=True)

    @app_commands.command(name="avatar", description="عرض صورة العضو")
    @app_commands.describe(member="العضو (اختياري)")
    @is_staff()
    async def avatar(self, interaction: discord.Interaction, member: discord.Member | None = None):
        member = member or interaction.user
        em = discord.Embed(title=f"صورة {member}", color=discord.Color.blurple())
        em.set_image(url=member.display_avatar.with_size(1024).url)
        await interaction.response.send_message(embed=em, ephemeral=True)

    @app_commands.command(name="roleinfo", description="عرض معلومات رتبة")
    @app_commands.describe(role="الرتبة")
    @is_staff()
    async def roleinfo(self, interaction: discord.Interaction, role: discord.Role):
        em = discord.Embed(title=f"معلومات الرتبة: {role.name}", color=role.color or discord.Color.blurple())
        em.add_field(name="المعرف", value=str(role.id), inline=True)
        em.add_field(name="عدد الأعضاء", value=str(len(role.members)), inline=True)
        em.add_field(name="ترتيب الرتبة", value=str(role.position), inline=True)
        em.add_field(name="منشن", value=role.mention, inline=True)
        em.add_field(name="قابلة للمنشن", value="نعم" if role.mentionable else "لا", inline=True)
        await interaction.response.send_message(embed=em, ephemeral=True)

    @app_commands.command(name="membercount", description="عرض عدد أعضاء السيرفر")
    @is_staff()
    async def membercount(self, interaction: discord.Interaction):
        guild = interaction.guild
        humans = sum(not m.bot for m in guild.members)
        bots = sum(m.bot for m in guild.members)
        em = discord.Embed(title=f"إحصائيات {guild.name}", color=discord.Color.blurple())
        em.add_field(name="إجمالي الأعضاء", value=str(guild.member_count or len(guild.members)))
        em.add_field(name="الأعضاء", value=str(humans))
        em.add_field(name="البوتات", value=str(bots))
        await interaction.response.send_message(embed=em, ephemeral=True)

    async def cog_app_command_error(self, interaction: discord.Interaction, error: app_commands.AppCommandError):
        if isinstance(error, app_commands.CheckFailure):
            message = "ما عندك صلاحية استخدام هذا الأمر."
        else:
            message = "حدث خطأ أثناء تنفيذ الأمر. راجع سجل تشغيل البوت."
        if interaction.response.is_done():
            await interaction.followup.send(message, ephemeral=True)
        else:
            await interaction.response.send_message(message, ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(UtilityCommands(bot))
