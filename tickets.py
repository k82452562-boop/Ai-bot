import io, re, asyncio
import discord
from discord.ext import commands, tasks
from discord import app_commands
import database as db

def is_manager(member: discord.Member):
    return member.guild_permissions.administrator or member.guild_permissions.manage_guild

def ticket_embed(title, description, color=0x2F3136):
    return discord.Embed(title=title, description=description, color=color)

def transcript_file(channel_id):
    rows=db.transcript_rows(channel_id)
    lines=["سجل محادثة التذكرة", "="*45]
    for r in rows:
        stamp=r["created_at"] or ""
        tag=" [تم حذف الرسالة لاحقاً]" if r["deleted"] else ""
        lines.append(f"[{stamp}] {r['author_name']} ({r['author_id']}): {r['content']}{tag}")
    events=db.get_events(channel_id)
    lines += ["", "سجل أحداث النظام", "="*45]
    for ev in events:
        actor=f"{ev['actor_id']}" if ev["actor_id"] else "النظام"
        lines.append(f"[{ev['created_at']}] {ev['event_type']} | actor={actor} | {ev['details']}")
    rating=db.get_rating(channel_id)
    lines += ["", f"التقييم النهائي: {rating['score']}/5" if rating else "التقييم النهائي: لم يتم التقييم"]
    return discord.File(io.BytesIO("\\n".join(lines).encode("utf-8")),
                        filename=f"ticket-{channel_id}-complete-log.txt")

class TicketTypeModal(discord.ui.Modal, title="إضافة نوع تذكرة"):
    name=discord.ui.TextInput(label="اسم التذكرة",max_length=80,placeholder="الدعم الفني")
    description=discord.ui.TextInput(label="الوصف الظاهر للأعضاء",style=discord.TextStyle.paragraph,max_length=300)
    emoji=discord.ui.TextInput(label="الإيموجي",max_length=32,default="🎫",required=False)
    points=discord.ui.TextInput(label="نقاط الموظف عند الإغلاق",max_length=3,default="1")
    def __init__(self, cog): super().__init__(); self.cog=cog
    async def on_submit(self, interaction):
        try: pts=max(0,min(100,int(self.points.value or 1)))
        except ValueError: pts=1
        await interaction.response.send_message(
            "اختر الكاتجوري الذي تُنشأ داخله التذاكر، ثم رتبة الموظفين المسؤولة:",
            view=TypeConfigView(self.cog, interaction.guild_id,
                                self.name.value,self.description.value,self.emoji.value or "🎫",pts),
            ephemeral=True)

class TypeConfigView(discord.ui.View):
    def __init__(self,cog,guild_id,name,description,emoji,points):
        super().__init__(timeout=180)
        self.cog=cog; self.guild_id=guild_id; self.name=name; self.description=description; self.emoji=emoji; self.points=points
        self.add_item(CategoryPicker(self)); self.add_item(RolePicker(self))
    async def finish(self, interaction):
        if not hasattr(self,"category_id") or not hasattr(self,"role_id"):
            await interaction.response.send_message("حدد الكاتجوري والرتبة أولاً.",ephemeral=True); return
        tid=db.add_type(self.guild_id,self.name,self.description,self.emoji,self.category_id,self.role_id,self.points)
        await interaction.response.send_message(f"تمت إضافة نوع التذكرة **{self.name}** (رقم {tid}).",ephemeral=True)
        self.stop()

class CategoryPicker(discord.ui.Select):
    def __init__(self,parent):
        self.parent=parent
        # categories are populated at interaction time by guild cache
        super().__init__(placeholder="اختر كاتجوري التذاكر",min_values=1,max_values=1,
                         options=[discord.SelectOption(label="تحميل الكاتجوري من السيرفر",value="load")])
    async def callback(self,interaction):
        cats=[c for c in interaction.guild.categories]
        if not cats:
            await interaction.response.send_message("لا توجد كاتجوريات في السيرفر.",ephemeral=True); return
        self.options=[discord.SelectOption(label=c.name[:100],value=str(c.id)) for c in cats[:25]]
        if self.values[0]=="load":
            await interaction.response.edit_message(content="اختر الكاتجوري من القائمة:",view=self.view); return
        self.parent.category_id=int(self.values[0])
        await interaction.response.send_message(f"تم تحديد الكاتجوري: **{interaction.guild.get_channel(self.parent.category_id).name}**",ephemeral=True)

class RolePicker(discord.ui.Select):
    def __init__(self,parent):
        self.parent=parent
        super().__init__(placeholder="اختر رتبة فريق التكت",min_values=1,max_values=1,
                         options=[discord.SelectOption(label="تحميل الرتب من السيرفر",value="load")])
    async def callback(self,interaction):
        roles=[r for r in interaction.guild.roles if not r.is_default and not r.is_bot_managed()]
        if not roles:
            await interaction.response.send_message("لا توجد رتب متاحة.",ephemeral=True); return
        self.options=[discord.SelectOption(label=r.name[:100],value=str(r.id)) for r in roles[-25:]]
        if self.values[0]=="load":
            await interaction.response.edit_message(content="اختر رتبة فريق التكت:",view=self.view); return
        self.parent.role_id=int(self.values[0])
        await interaction.response.send_message(f"تم تحديد الرتبة: <@&{self.parent.role_id}>",ephemeral=True)

class PanelSelect(discord.ui.Select):
    def __init__(self,cog,guild_id):
        self.cog=cog; self.guild_id=guild_id
        types=db.list_types(guild_id,True)
        options=[discord.SelectOption(label=t["name"][:100],description=(t["description"] or "فتح تذكرة")[:100],
                                       value=str(t["id"]),emoji=t["emoji"] if t["emoji"] else None) for t in types[:25]]
        if not options: options=[discord.SelectOption(label="لا توجد أنواع مفعلة",value="none")]
        super().__init__(placeholder="اختر نوع التذكرة...",min_values=1,max_values=1,options=options)
    async def callback(self,interaction):
        if self.values[0]=="none":
            await interaction.response.send_message("لا توجد أنواع تذاكر مضافة حالياً.",ephemeral=True); return
        await self.cog.create_ticket(interaction,int(self.values[0]))

class TicketPanelView(discord.ui.View):
    def __init__(self,cog,guild_id):
        super().__init__(timeout=None); self.add_item(PanelSelect(cog,guild_id))

class TicketControls(discord.ui.View):
    def __init__(self,cog):
        super().__init__(timeout=None); self.cog=cog
    @discord.ui.button(label="استلام التذكرة",style=discord.ButtonStyle.success,emoji="📌",custom_id="ticket:claim")
    async def claim(self,interaction,button):
        await self.cog.claim_ticket(interaction)
    @discord.ui.button(label="إغلاق التذكرة",style=discord.ButtonStyle.danger,emoji="🔒",custom_id="ticket:close")
    async def close(self,interaction,button):
        await self.cog.close_ticket(interaction)
    @discord.ui.button(label="استدعاء الإدارة",style=discord.ButtonStyle.secondary,emoji="📣",custom_id="ticket:admin")
    async def admin(self,interaction,button):
        await self.cog.call_admin(interaction)
    @discord.ui.button(label="استدعاء مالك السيرفر",style=discord.ButtonStyle.secondary,emoji="👑",custom_id="ticket:owner")
    async def owner(self,interaction,button):
        await self.cog.call_owner(interaction)
    @discord.ui.button(label="خمول",style=discord.ButtonStyle.secondary,emoji="💤",custom_id="ticket:idle")
    async def idle(self,interaction,button):
        await self.cog.idle_ticket(interaction)
    @discord.ui.button(label="تصعيد للإدارة العليا",style=discord.ButtonStyle.primary,emoji="⬆️",custom_id="ticket:escalate")
    async def escalate(self,interaction,button):
        await self.cog.escalate_ticket(interaction)

class ClosedControls(discord.ui.View):
    def __init__(self,cog):
        super().__init__(timeout=None); self.cog=cog
    @discord.ui.button(label="إعادة فتح",style=discord.ButtonStyle.success,emoji="🔓",custom_id="ticket:reopen")
    async def reopen(self,interaction,button):
        await self.cog.reopen_ticket(interaction)
    @discord.ui.button(label="حذف التذكرة",style=discord.ButtonStyle.danger,emoji="🗑️",custom_id="ticket:delete")
    async def delete(self,interaction,button):
        await self.cog.delete_ticket(interaction)

class TicketManagementView(discord.ui.View):
    def __init__(self,cog):
        super().__init__(timeout=180); self.cog=cog
    @discord.ui.button(label="إضافة نوع تذكرة",style=discord.ButtonStyle.success,emoji="➕")
    async def add_type(self,interaction,button):
        if not is_manager(interaction.user): return await interaction.response.send_message("ليس لديك صلاحية.",ephemeral=True)
        await interaction.response.send_modal(TicketTypeModal(self.cog))
    @discord.ui.button(label="إعدادات عامة",style=discord.ButtonStyle.primary,emoji="⚙️")
    async def settings(self,interaction,button):
        if not is_manager(interaction.user): return await interaction.response.send_message("ليس لديك صلاحية.",ephemeral=True)
        await interaction.response.send_message("اختر القناة التي تستقبل سجلات التذاكر:",view=SettingsView(self.cog),ephemeral=True)
    @discord.ui.button(label="عرض أنواع التذاكر",style=discord.ButtonStyle.secondary,emoji="📋")
    async def show_types(self,interaction,button):
        types=db.list_types(interaction.guild_id)
        if not types: return await interaction.response.send_message("لا توجد أنواع تذاكر.",ephemeral=True)
        lines=[f"**{t['name']}** — {t['description'] or 'بدون وصف'} | الرتبة: <@&{t['staff_role_id']}> | النقاط: {t['points']} | {'مفعّل' if t['enabled'] else 'معطّل'}" for t in types]
        await interaction.response.send_message("\\n".join(lines),ephemeral=True)
    @discord.ui.button(label="تعطيل/تفعيل نوع",style=discord.ButtonStyle.secondary,emoji="🔁")
    async def toggle(self,interaction,button):
        await interaction.response.send_message("اختر النوع لتغيير حالته:",view=ToggleTypeView(),ephemeral=True)

class ToggleTypeView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=120)
        self.add_item(ToggleTypeSelect())
class ToggleTypeSelect(discord.ui.Select):
    def __init__(self):
        super().__init__(placeholder="اختر نوعاً",min_values=1,max_values=1,
                         options=[discord.SelectOption(label="أعد فتح الإعدادات لتحديث القائمة",value="0")])
    async def callback(self,interaction):
        tid=int(self.values[0])
        t=db.get_type(tid)
        if not t or t["guild_id"]!=interaction.guild_id:
            return await interaction.response.send_message("النوع غير موجود. أعد فتح القائمة.",ephemeral=True)
        db.update_type(tid,enabled=0 if t["enabled"] else 1)
        await interaction.response.send_message("تم تحديث حالة النوع.",ephemeral=True)

class SettingsView(discord.ui.View):
    def __init__(self,cog):
        super().__init__(timeout=180); self.add_item(LogChannelSelect(cog))
class LogChannelSelect(discord.ui.ChannelSelect):
    def __init__(self,cog):
        self.cog=cog
        super().__init__(placeholder="اختر روم اللوقات",channel_types=[discord.ChannelType.text],min_values=1,max_values=1)
    async def callback(self,interaction):
        db.set_settings(interaction.guild_id,log_channel=self.values[0].id)
        await interaction.response.send_message(f"تم تعيين اللوقات إلى {self.values[0].mention}",ephemeral=True)

class TicketCog(commands.Cog):
    def __init__(self,bot):
        self.bot=bot
        self.idle_checker.start()
    def cog_unload(self): self.idle_checker.cancel()

    @commands.command(name="ادارة_تذاكر")
    async def ticket_admin(self,ctx):
        if not is_manager(ctx.author): return await ctx.reply("هذا الأمر للإدارة فقط.")
        embed=ticket_embed("Saudi Made | إدارة نظام التذاكر",
            "من هنا تقدر تضيف أنواع التذاكر وتضبط الرتب والكاتجوريات واللوقات والخمول والتقييم.\\n"
            "نشر اللوحة يتم بشكل منفصل باستخدام `.بانل_التذاكر`.")
        await ctx.send(embed=embed,view=TicketManagementView(self))

    @commands.command(name="بانل_التذاكر")
    async def publish_panel(self,ctx):
        if not is_manager(ctx.author): return await ctx.reply("هذا الأمر للإدارة المخولة فقط.")
        types=db.list_types(ctx.guild.id,True)
        if not types: return await ctx.reply("أضف نوع تذكرة أولاً من `.ادارة_تذاكر`.")
        embed=ticket_embed(db.get_setting(ctx.guild.id,"panel_title","مركز الدعم"),
                           db.get_setting(ctx.guild.id,"panel_description","اختر نوع التذكرة من القائمة أدناه."))
        if db.get_setting(ctx.guild.id,"show_image",0) and db.get_setting(ctx.guild.id,"panel_image"):
            embed.set_image(url=db.get_setting(ctx.guild.id,"panel_image"))
        embed.set_footer(text="Saudi Made • Official Ticket System")
        await ctx.send(embed=embed,view=TicketPanelView(self,ctx.guild.id))

    async def create_ticket(self,interaction,type_id):
        t=db.get_type(type_id)
        if not t or not t["enabled"]:
            return await interaction.response.send_message("نوع التذكرة غير متاح.",ephemeral=True)
        existing=[x for x in db.open_tickets(interaction.guild_id) if x["opener_id"]==interaction.user.id]
        if existing:
            ch=interaction.guild.get_channel(existing[0]["channel_id"])
            if ch: return await interaction.response.send_message(f"لديك تذكرة مفتوحة بالفعل: {ch.mention}",ephemeral=True)
        category=interaction.guild.get_channel(t["category_id"]) if t["category_id"] else None
        if category and not isinstance(category,discord.CategoryChannel): category=None
        staff=interaction.guild.get_role(t["staff_role_id"])
        overwrites={interaction.guild.default_role:discord.PermissionOverwrite(view_channel=False),
                    interaction.user:discord.PermissionOverwrite(view_channel=True,send_messages=True,read_message_history=True),
                    interaction.guild.me:discord.PermissionOverwrite(view_channel=True,send_messages=True,manage_channels=True,read_message_history=True)}
        if staff: overwrites[staff]=discord.PermissionOverwrite(view_channel=True,send_messages=True,read_message_history=True)
        channel=await interaction.guild.create_text_channel(
            name=f"ticket-{interaction.user.name}".lower().replace(" ","-")[:90],
            category=category,overwrites=overwrites,reason="فتح تذكرة")
        db.create_ticket(channel.id,interaction.guild_id,interaction.user.id,type_id)
        db.add_event(channel.id,"created",interaction.user.id,f"type={t['name']}")
        embed=ticket_embed(f"{t['emoji']} {t['name']}",
            f"مرحباً {interaction.user.mention}\\n{t['description']}\\n\\n"
            f"اكتب تفاصيل طلبك وسيقوم فريق التكت بمساعدتك.\\n"
            "يمكنك استخدام الأزرار المتاحة لطلب الإدارة أو مالك السيرفر أو إغلاق التذكرة.")
        await channel.send(content=staff.mention if staff else None,embed=embed,view=TicketControls(self))
        await interaction.response.send_message(f"تم فتح تذكرتك: {channel.mention}",ephemeral=True)

    def ticket_context(self,interaction):
        row=db.get_ticket(interaction.channel_id)
        return row

    async def claim_ticket(self,interaction):
        row=self.ticket_context(interaction)
        if not row:return await interaction.response.send_message("هذا الروم ليس تذكرة.",ephemeral=True)
        t=db.get_type(row["type_id"]); staff_id=t["staff_role_id"] if t else 0
        staff=interaction.user.get_role(staff_id) if staff_id else None
        if not (is_manager(interaction.user) or staff):
            return await interaction.response.send_message("هذا الزر لفريق التكت فقط.",ephemeral=True)
        if row["claimant_id"] and row["claimant_id"]!=interaction.user.id:
            return await interaction.response.send_message(f"التذكرة مستلمة من <@{row['claimant_id']}>.",ephemeral=True)
        db.set_ticket(interaction.channel_id,claimant_id=interaction.user.id)
        db.add_event(interaction.channel_id,"claimed",interaction.user.id,"تم استلام التذكرة")
        # Staff remain able to view, but only claimant can send messages.
        for target in interaction.channel.overwrites:
            if isinstance(target,discord.Role) and target.id==staff_id:
                await interaction.channel.set_permissions(target,view_channel=True,send_messages=False,read_message_history=True)
        await interaction.channel.set_permissions(interaction.user,view_channel=True,send_messages=True,read_message_history=True)
        await interaction.response.send_message(f"تم استلام التذكرة بواسطة {interaction.user.mention}. أصبح الرد للعضو المستلم فقط.",ephemeral=False)

    async def close_ticket(self,interaction):
        row=self.ticket_context(interaction)
        if not row:return await interaction.response.send_message("هذه ليست تذكرة.",ephemeral=True)
        allowed=interaction.user.id==row["opener_id"] or is_manager(interaction.user)
        t=db.get_type(row["type_id"])
        if t and interaction.user.get_role(t["staff_role_id"]): allowed=True
        if not allowed:return await interaction.response.send_message("ليس لديك صلاحية إغلاق التذكرة.",ephemeral=True)
        await self.finish_ticket(interaction.channel,row,interaction.user.id)
        await interaction.response.send_message("تم إغلاق التذكرة. يمكن للإدارة إعادة فتحها أو حذفها.",view=ClosedControls(self))

    async def finish_ticket(self,channel,row,closer_id):
        # Guard against duplicate closing and duplicate point awards.
        current=db.get_ticket(channel.id)
        if not current or current["status"] != "open":
            return
        db.set_ticket(channel.id,status="closed",closed_by=closer_id)
        db.add_event(channel.id,"closed",closer_id,"تم إغلاق التذكرة")
        t=db.get_type(row["type_id"])
        claimant=row["claimant_id"]
        if claimant and t and t["points"]>0:
            # Award once only: transition only if still open.
            db.award_points(row["guild_id"],claimant,t["points"])
        for target in channel.overwrites:
            if isinstance(target,discord.Member) and target.id==row["opener_id"]:
                await channel.set_permissions(target,send_messages=False,view_channel=True)
        settings_channel=db.get_setting(row["guild_id"],"log_channel")
        log=channel.guild.get_channel(settings_channel) if settings_channel else None
        if log:
            try:
                typ=db.get_type(row["type_id"])
                member=channel.guild.get_member(row["opener_id"])
                claimant_member=channel.guild.get_member(claimant) if claimant else None
                events=db.get_events(channel.id)
                rating=db.get_rating(channel.id)
                created=row["created_at"] or "غير متوفر"
                event_lines=[]
                for ev in events:
                    actor=f"<@{ev['actor_id']}>" if ev["actor_id"] else "النظام"
                    event_lines.append(f"• `{ev['created_at']}` — **{ev['event_type']}** — {actor} — {ev['details'] or '—'}")
                details=(
                    f"**معرّف التذكرة:** `{channel.id}`\\n"
                    f"**صاحب التذكرة:** {member.mention if member else f'`{row["opener_id"]}`'} (`{row['opener_id']}`)\\n"
                    f"**نوع التذكرة:** {typ['name'] if typ else 'غير معروف'}\\n"
                    f"**المستلم:** {claimant_member.mention if claimant_member else 'لم يتم الاستلام'}\\n"
                    f"**المغلق بواسطة:** <@{closer_id}>\\n"
                    f"**تاريخ الإنشاء المسجل:** `{created}`\\n"
                    f"**حالة الإغلاق:** مغلقة\\n"
                    f"**نقاط المستلم:** {typ['points'] if typ and claimant else 0}\\n"
                    f"**التقييم:** {str(rating['score'])+'/5' if rating else 'لم يتم التقييم'}\\n\\n"
                    f"**سجل أحداث التذكرة:**\\n" + ( "\\n".join(event_lines) if event_lines else "لا توجد أحداث مسجلة")
                )
                embed=ticket_embed("Saudi Made | تقرير التذكرة المغلقة",details,0x5865F2)
                embed.set_footer(text="Saudi Made • Official Ticket Logs")
                # One Discord message contains all ticket metadata and the full transcript file.
                await log.send(embed=embed,file=transcript_file(channel.id))
            except Exception as exc:
                print(f"Ticket log failed: {exc}")
        if db.get_setting(row["guild_id"],"rating_enabled",1):
            member=channel.guild.get_member(row["opener_id"])
            if member:
                try:
                    view=RatingView(channel.id)
                    await member.send(embed=ticket_embed("تقييم الخدمة","قيّم تجربتك مع فريق الدعم من خلال الأزرار التالية."),view=view)
                except Exception: pass

    async def call_admin(self,interaction):
        row=self.ticket_context(interaction)
        if not row:return await interaction.response.send_message("هذه ليست تذكرة.",ephemeral=True)
        t=db.get_type(row["type_id"]); role=interaction.guild.get_role(t["staff_role_id"]) if t else None
        if role:
            db.add_event(interaction.channel_id,"admin_called",interaction.user.id,f"role={role.id}")
            await interaction.response.send_message(f"تم استدعاء الإدارة {role.mention}.")
        else: await interaction.response.send_message("لم يتم ضبط رتبة فريق التكت.",ephemeral=True)

    async def call_owner(self,interaction):
        row=self.ticket_context(interaction)
        if not row:return await interaction.response.send_message("هذه ليست تذكرة.",ephemeral=True)
        owner=interaction.guild.owner
        if owner:
            db.add_event(interaction.channel_id,"owner_called",interaction.user.id,f"owner={owner.id}")
            await interaction.response.send_message(f"تم استدعاء مالك السيرفر: {owner.mention}.")
        else: await interaction.response.send_message("تعذر تحديد مالك السيرفر.",ephemeral=True)

    async def escalate_ticket(self,interaction):
        row=self.ticket_context(interaction)
        if not row:
            return await interaction.response.send_message("هذه ليست تذكرة.",ephemeral=True)
        t=db.get_type(row["type_id"])
        is_staff=is_manager(interaction.user) or (t and interaction.user.get_role(t["staff_role_id"]))
        if not is_staff:
            return await interaction.response.send_message("التصعيد متاح لفريق التكت والإدارة فقط.",ephemeral=True)
        senior_id=db.get_setting(interaction.guild_id,"senior_role_id",1572127892496973855)
        senior=interaction.guild.get_role(senior_id)
        if not senior:
            return await interaction.response.send_message("رتبة الإدارة العليا غير موجودة. راجع إعدادات السيرفر.",ephemeral=True)
        # Remove access from opener, claimant and configured ticket staff; then grant senior management.
        opener=interaction.guild.get_member(row["opener_id"])
        claimant=interaction.guild.get_member(row["claimant_id"]) if row["claimant_id"] else None
        if opener:
            await interaction.channel.set_permissions(opener,overwrite=discord.PermissionOverwrite(view_channel=False,send_messages=False))
        if claimant:
            await interaction.channel.set_permissions(claimant,overwrite=discord.PermissionOverwrite(view_channel=False,send_messages=False))
        # The escalator is also a member of the regular team in most setups; remove their explicit access too.
        if isinstance(interaction.user, discord.Member):
            await interaction.channel.set_permissions(interaction.user,overwrite=discord.PermissionOverwrite(view_channel=False,send_messages=False))
        staff_id=db.get_setting(interaction.guild_id,"staff_role_id",1569283993671573524)
        staff_role=interaction.guild.get_role(staff_id)
        if staff_role:
            await interaction.channel.set_permissions(staff_role,overwrite=discord.PermissionOverwrite(view_channel=False,send_messages=False))
        # Also remove the ticket type's dedicated team role if different.
        if t:
            role=interaction.guild.get_role(t["staff_role_id"])
            if role and (not staff_role or role.id != staff_role.id):
                await interaction.channel.set_permissions(role,overwrite=discord.PermissionOverwrite(view_channel=False,send_messages=False))
        await interaction.channel.set_permissions(senior,overwrite=discord.PermissionOverwrite(view_channel=True,send_messages=True,read_message_history=True))
        await interaction.channel.edit(category=None,reason="Ticket escalated to senior management")
        db.add_event(interaction.channel_id,"escalated",interaction.user.id,
                     f"تم تحويل التذكرة إلى رتبة الإدارة العليا {senior.id}; تم إخفاؤها عن العضو والمستلم وطاقم العمل")
        await interaction.response.send_message(
            f"تم تصعيد التذكرة إلى {senior.mention}. تم إخفاء الروم عن صاحب التذكرة والمستلم وطاقم العمل.",
            allowed_mentions=discord.AllowedMentions(roles=True))

    async def idle_ticket(self,interaction):
        row=self.ticket_context(interaction)
        if not row:return await interaction.response.send_message("هذه ليست تذكرة.",ephemeral=True)
        if not (is_manager(interaction.user) or interaction.user.id==row["claimant_id"]):
            return await interaction.response.send_message("هذا الإجراء لفريق التكت فقط.",ephemeral=True)
        await interaction.response.send_message("تم تسجيل طلب الخمول. سيغلق النظام التذكرة بعد مدة الخمول المحددة دون نشاط.",ephemeral=True)

    async def reopen_ticket(self,interaction):
        row=self.ticket_context(interaction)
        if not row or not is_manager(interaction.user):return await interaction.response.send_message("للإدارة فقط.",ephemeral=True)
        db.set_ticket(interaction.channel_id,status="open",closed_by=None)
        db.add_event(interaction.channel_id,"reopened",interaction.user.id,"تمت إعادة فتح التذكرة")
        member=interaction.guild.get_member(row["opener_id"])
        if member: await interaction.channel.set_permissions(member,view_channel=True,send_messages=True,read_message_history=True)
        await interaction.response.send_message("تمت إعادة فتح التذكرة.",view=TicketControls(self))

    async def delete_ticket(self,interaction):
        row=self.ticket_context(interaction)
        if not row or not is_manager(interaction.user):return await interaction.response.send_message("للإدارة فقط.",ephemeral=True)
        db.add_event(interaction.channel_id,"deleted",interaction.user.id,"تم حذف روم التذكرة")
        await interaction.response.send_message("سيتم حذف التذكرة خلال لحظات.")
        await asyncio.sleep(2)
        await interaction.channel.delete(reason=f"Ticket deleted by {interaction.user}")

    @tasks.loop(minutes=1)
    async def idle_checker(self):
        # Idle closure is based on most recent cached message timestamp.
        # The actual idle duration is configurable per server.
        for guild in self.bot.guilds:
            minutes=db.get_setting(guild.id,"idle_minutes",60)
            for row in db.open_tickets(guild.id):
                rows=db.transcript_rows(row["channel_id"])
                if not rows: continue
                from datetime import datetime, timezone
                try:
                    last=datetime.fromisoformat(rows[-1]["created_at"]).replace(tzinfo=timezone.utc)
                    age=(datetime.now(timezone.utc)-last).total_seconds()/60
                except Exception: continue
                if age>=minutes:
                    ch=guild.get_channel(row["channel_id"])
                    if ch:
                        await self.finish_ticket(ch,row,self.bot.user.id)
                        try: await ch.send("تم إغلاق التذكرة تلقائياً بسبب الخمول.",view=ClosedControls(self))
                        except Exception: pass
    @idle_checker.before_loop
    async def before_idle(self): await self.bot.wait_until_ready()

    @commands.Cog.listener()
    async def on_message(self,message):
        if message.guild and not message.author.bot and db.get_ticket(message.channel.id):
            db.log_message(message.channel.id,message)

    @commands.Cog.listener()
    async def on_message_delete(self,message):
        if message.guild and db.get_ticket(message.channel.id):
            db.log_message(message.channel.id,message,deleted=True)

class RatingView(discord.ui.View):
    def __init__(self,channel_id):
        super().__init__(timeout=86400); self.channel_id=channel_id
    async def rate(self,interaction,score):
        db.save_rating(self.channel_id,interaction.user.id,score)
        db.add_event(self.channel_id,"rated",interaction.user.id,f"score={score}/5")
        await interaction.response.send_message(f"تم تسجيل تقييمك: {score}/5. شكراً لك.",ephemeral=True)
        self.stop()
    @discord.ui.button(label="1",style=discord.ButtonStyle.secondary)
    async def one(self,i,b): await self.rate(i,1)
    @discord.ui.button(label="2",style=discord.ButtonStyle.secondary)
    async def two(self,i,b): await self.rate(i,2)
    @discord.ui.button(label="3",style=discord.ButtonStyle.secondary)
    async def three(self,i,b): await self.rate(i,3)
    @discord.ui.button(label="4",style=discord.ButtonStyle.success)
    async def four(self,i,b): await self.rate(i,4)
    @discord.ui.button(label="5",style=discord.ButtonStyle.success)
    async def five(self,i,b): await self.rate(i,5)

async def setup(bot):
    await bot.add_cog(TicketCog(bot))
    bot.add_view(TicketControls(bot.get_cog("TicketCog")))
    bot.add_view(ClosedControls(bot.get_cog("TicketCog")))
