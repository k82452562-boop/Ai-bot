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
    return discord.File(io.BytesIO("\n".join(lines).encode("utf-8")),
                        filename=f"ticket-{channel_id}-complete-log.txt")

class TicketTypeModal(discord.ui.Modal, title="إضافة نوع تذكرة"):
    name = discord.ui.TextInput(label="اسم النوع", max_length=80, placeholder="الدعم الفني")
    description = discord.ui.TextInput(label="الوصف الظاهر للأعضاء", style=discord.TextStyle.paragraph, max_length=300, required=False)
    emoji = discord.ui.TextInput(label="الإيموجي", max_length=32, default="🎫", required=False)

    def __init__(self, cog):
        super().__init__()
        self.cog = cog

    async def on_submit(self, interaction):
        if interaction.guild is None:
            return await interaction.response.send_message("تعذر تحديد السيرفر.", ephemeral=True)
        try:
            # اجلب الرتب مباشرة من Discord بدلاً من الاعتماد على الكاش فقط.
            roles = await interaction.guild.fetch_roles()
            print(f"[TicketTypes] fetched {len(roles)} roles for guild {interaction.guild.id}")
            view = TypeConfigView(self.cog, interaction.guild, self.name.value.strip(),
                                  self.description.value.strip() or "يرجى توضيح طلبك بالتفصيل، مع إرفاق أي معلومات أو صور تساعد فريق الدعم على مراجعة الطلب ومعالجته. سيتم التعامل مع جميع التفاصيل بسرية واحترافية.", self.emoji.value.strip() or "🎫",
                                  available_roles=roles)
            await interaction.response.send_message(
                "حدد كاتجوري إنشاء التذاكر ورتبة الفريق المسؤولة، ثم اضغط حفظ النوع.",
                view=view, ephemeral=True)
        except Exception:
            import logging
            logging.exception("Failed to load roles while adding ticket type")
            if not interaction.response.is_done():
                await interaction.response.send_message(
                    "تعذر تحميل رتب السيرفر. تأكد من صلاحيات البوت ثم راجع سجل Railway.",
                    ephemeral=True)


class EditTicketTypeModal(discord.ui.Modal, title="تعديل بيانات نوع التذكرة"):
    name = discord.ui.TextInput(label="اسم النوع", max_length=80)
    description = discord.ui.TextInput(label="الوصف الظاهر للأعضاء", style=discord.TextStyle.paragraph, max_length=300, required=False)
    emoji = discord.ui.TextInput(label="الإيموجي", max_length=32, required=False)

    def __init__(self, cog, ticket_type):
        super().__init__()
        self.cog = cog
        self.type_id = ticket_type["id"]
        self.name.default = ticket_type["name"]
        self.description.default = ticket_type["description"] or ""
        self.emoji.default = ticket_type["emoji"] or "🎫"

    async def on_submit(self, interaction):
        t = db.get_type(self.type_id)
        if not t or t["guild_id"] != interaction.guild_id:
            return await interaction.response.send_message("نوع التذكرة غير موجود.", ephemeral=True)
        description = self.description.value.strip() or "يرجى توضيح طلبك بالتفصيل، مع إرفاق أي معلومات أو صور تساعد فريق الدعم على مراجعة الطلب ومعالجته. سيتم التعامل مع جميع التفاصيل بسرية واحترافية."
        db.update_type(self.type_id, name=self.name.value.strip(),
                       description=description, emoji=self.emoji.value.strip() or "🎫")
        try:
            roles = await interaction.guild.fetch_roles()
            view = TypeConfigView(self.cog, interaction.guild, self.name.value.strip(),
                                  description, self.emoji.value.strip() or "🎫",
                                  type_id=self.type_id, available_roles=roles)
            await interaction.response.send_message(
                "تم تحديث الاسم والوصف والإيموجي. تقدر الآن تعديل الكاتجوري والرتبة من الزر التالي.",
                view=view, ephemeral=True)
        except Exception:
            import logging
            logging.exception("Failed to load roles while editing ticket type")
            if not interaction.response.is_done():
                await interaction.response.send_message(
                    "تم تحديث البيانات، لكن تعذر تحميل الرتب. راجع سجل Railway.", ephemeral=True)


class TypeConfigView(discord.ui.View):
    def __init__(self, cog, guild, name, description, emoji, type_id=None, available_roles=None):
        super().__init__(timeout=240)
        self.cog, self.guild = cog, guild
        self.guild_id, self.name, self.description, self.emoji = guild.id, name, description, emoji
        self.type_id = type_id
        categories = list(guild.categories)[:25]
        self.category_id = None
        self.role_id = None
        if type_id:
            existing = db.get_type(type_id)
            if existing:
                self.category_id = existing["category_id"]
                self.role_id = existing["staff_role_id"]
        self.add_item(CategoryPicker(self, categories))
        # Discord's native RoleSelect provides a searchable role picker and avoids the 25-option limit.
        self.add_item(RolePicker(self))

    @discord.ui.button(label="حفظ النوع", style=discord.ButtonStyle.success, emoji="💾", row=2)
    async def save(self, interaction, button):
        if not is_manager(interaction.user):
            return await interaction.response.send_message("ليس لديك صلاحية.", ephemeral=True)
        if self.category_id is None or self.role_id is None:
            return await interaction.response.send_message("حدد الكاتجوري ورتبة الفريق قبل الحفظ.", ephemeral=True)
        category = self.guild.get_channel(self.category_id)
        role = self.guild.get_role(self.role_id)
        if not isinstance(category, discord.CategoryChannel) or role is None:
            return await interaction.response.send_message("الكاتجوري أو الرتبة لم تعد موجودة. أعد الاختيار.", ephemeral=True)
        if self.type_id:
            db.update_type(self.type_id, category_id=self.category_id, staff_role_id=self.role_id)
            msg = f"تم تحديث نوع **{self.name}**. الفريق المسؤول: {role.mention}."
        else:
            tid = db.add_type(self.guild_id, self.name, self.description, self.emoji,
                              self.category_id, self.role_id)
            msg = f"تمت إضافة نوع **{self.name}** بنجاح (ID: `{tid}`). الفريق المسؤول: {role.mention}."
        await interaction.response.edit_message(content=msg, view=None)
        self.stop()


class RolePicker(discord.ui.RoleSelect):
    def __init__(self, config_view):
        self.config_view = config_view
        super().__init__(placeholder="2) ابحث واختر رتبة الفريق المسؤولة", min_values=1,
                         max_values=1, row=1)

    async def callback(self, interaction):
        role = self.values[0]
        if role.is_default():
            return await interaction.response.send_message("لا يمكن اختيار رتبة @everyone.", ephemeral=True)
        self.config_view.role_id = role.id
        await interaction.response.send_message(f"تم اختيار رتبة الفريق: {role.mention}", ephemeral=True)


class CategoryPicker(discord.ui.Select):
    def __init__(self, config_view, categories):
        self.config_view = config_view
        options = [discord.SelectOption(label=c.name[:100], value=str(c.id),
                                        default=(c.id == config_view.category_id)) for c in categories]
        if not options:
            options = [discord.SelectOption(label="لا توجد كاتجوريات", value="0", default=True)]
        super().__init__(placeholder="1) اختر كاتجوري التذاكر", min_values=1, max_values=1,
                         options=options, row=0)

    async def callback(self, interaction):
        self.config_view.category_id = int(self.values[0])
        await interaction.response.defer(ephemeral=True)



class RoleSearchModal(discord.ui.Modal, title="البحث عن رتبة"):
    query = discord.ui.TextInput(
        label="اكتب اسم الرتبة أو جزءاً منه",
        placeholder="مثال: فريق الدعم",
        min_length=1,
        max_length=100,
        required=True,
    )

    def __init__(self, config_view):
        super().__init__()
        self.config_view = config_view

    async def on_submit(self, interaction):
        try:
            roles = await interaction.guild.fetch_roles()
            query = self.query.value.strip().casefold()
            matches = [r for r in roles if r.id != interaction.guild.id and query in r.name.casefold()]
            matches.sort(key=lambda r: (r.position, r.name.casefold()), reverse=True)
            if not matches:
                return await interaction.response.send_message(
                    f'ما لقيت رتبة تطابق "{self.query.value.strip()}". جرّب كلمة ثانية.',
                    ephemeral=True,
                )
            view = RoleSearchResultsView(self.config_view, matches[:25])
            await interaction.response.send_message(
                f"لقيت {len(matches)} رتبة مطابقة. اختر الرتبة المطلوبة من النتائج:",
                view=view,
                ephemeral=True,
            )
        except Exception:
            import logging
            logging.exception("Failed to search ticket staff roles")
            await interaction.response.send_message(
                "تعذر البحث عن الرتب. راجع سجل Railway.", ephemeral=True
            )


class RoleSearchResultsView(discord.ui.View):
    def __init__(self, config_view, roles):
        super().__init__(timeout=180)
        self.config_view = config_view
        options = [
            discord.SelectOption(
                label=role.name[:100],
                value=str(role.id),
                description=f"Role ID: {role.id}",
                default=(role.id == config_view.role_id),
            )
            for role in roles
        ]
        self.add_item(RoleSearchResultsSelect(self, options))


class RoleSearchResultsSelect(discord.ui.Select):
    def __init__(self, results_view, options):
        self.results_view = results_view
        super().__init__(
            placeholder="اختر رتبة الفريق من نتائج البحث",
            min_values=1,
            max_values=1,
            options=options,
        )

    async def callback(self, interaction):
        role_id = int(self.values[0])
        role = interaction.guild.get_role(role_id)
        if role is None:
            return await interaction.response.edit_message(
                content="الرتبة لم تعد موجودة في السيرفر. أعد البحث.", view=None
            )
        self.results_view.config_view.role_id = role_id
        await interaction.response.edit_message(
            content=f"تم اختيار رتبة الفريق: {role.mention}.", view=None
        )
        self.results_view.stop()


class TypeActionSelect(discord.ui.Select):
    def __init__(self, cog, guild_id, action):
        self.cog, self.guild_id, self.action = cog, guild_id, action
        types = db.list_types(guild_id)
        options = [discord.SelectOption(label=t["name"][:100], description=(t["description"] or "بدون وصف")[:100],
                                        value=str(t["id"])) for t in types[:25]]
        if not options:
            options = [discord.SelectOption(label="لا توجد أنواع", value="0")]
        super().__init__(placeholder="اختر نوع التذكرة", min_values=1, max_values=1, options=options)

    async def callback(self, interaction):
        tid = int(self.values[0])
        t = db.get_type(tid)
        if not t or t["guild_id"] != interaction.guild_id:
            return await interaction.response.send_message("النوع غير موجود.", ephemeral=True)
        if self.action == "edit":
            await interaction.response.send_modal(EditTicketTypeModal(self.cog, t))
        elif self.action == "delete":
            db.delete_type(tid, interaction.guild_id)
            await interaction.response.send_message(f"تم حذف نوع **{t['name']}**. التذاكر القديمة لا تتأثر.", ephemeral=True)
        elif self.action == "toggle":
            db.update_type(tid, enabled=0 if t["enabled"] else 1)
            await interaction.response.send_message(
                f"تم {'تفعيل' if not t['enabled'] else 'تعطيل'} نوع **{t['name']}**.", ephemeral=True)


class TypeActionView(discord.ui.View):
    def __init__(self, cog, guild_id, action):
        super().__init__(timeout=120)
        self.add_item(TypeActionSelect(cog, guild_id, action))


class PanelSettingsModal(discord.ui.Modal, title="تخصيص لوحة التذاكر"):
    title_text = discord.ui.TextInput(label="العنوان الخارجي", max_length=250)
    description_text = discord.ui.TextInput(label="الوصف الظاهر للأعضاء قبل فتح التذكرة",
                                            style=discord.TextStyle.paragraph, max_length=4000)
    def __init__(self, guild_id):
        super().__init__()
        self.guild_id = guild_id
        self.title_text.default = db.get_setting(guild_id, "panel_title", "Saudi Made | مركز الدعم")
        self.description_text.default = db.get_setting(guild_id, "panel_description", "اختر نوع التذكرة من القائمة أدناه.")
    async def on_submit(self, interaction):
        db.set_settings(self.guild_id, panel_title=self.title_text.value,
                        panel_description=self.description_text.value)
        await interaction.response.send_message("تم حفظ عنوان ووصف اللوحة. أعد نشر اللوحة بأمر `.بانل_التذاكر` لتظهر التغييرات.", ephemeral=True)


class GeneralSettingsModal(discord.ui.Modal, title="الإعدادات العامة للتذاكر"):
    idle_minutes = discord.ui.TextInput(label="مدة الخمول بالدقائق", max_length=5, required=True)
    image_url = discord.ui.TextInput(label="رابط صورة لوحة التذاكر (اختياري)", max_length=500, required=False)
    show_image = discord.ui.TextInput(label="إظهار الصورة؟ اكتب نعم أو لا", max_length=3, required=True)
    rating_enabled = discord.ui.TextInput(label="تفعيل تقييم العضو؟ نعم أو لا", max_length=3, required=True)
    calls_enabled = discord.ui.TextInput(label="السماح باستدعاء الإدارة والمالك؟ نعم أو لا", max_length=3, required=True)

    def __init__(self, guild_id):
        super().__init__()
        self.guild_id = guild_id
        self.idle_minutes.default = str(db.get_setting(guild_id, "idle_minutes", 60))
        self.image_url.default = db.get_setting(guild_id, "panel_image", "") or ""
        self.show_image.default = "نعم" if db.get_setting(guild_id, "show_image", 0) else "لا"
        self.rating_enabled.default = "نعم" if db.get_setting(guild_id, "rating_enabled", 1) else "لا"
        calls = db.get_setting(guild_id, "admin_call_enabled", 1) and db.get_setting(guild_id, "owner_call_enabled", 1)
        self.calls_enabled.default = "نعم" if calls else "لا"

    async def on_submit(self, interaction):
        try:
            minutes = max(5, min(10080, int(self.idle_minutes.value.strip())))
        except ValueError:
            return await interaction.response.send_message("مدة الخمول يجب أن تكون رقماً من 5 إلى 10080 دقيقة.", ephemeral=True)
        yes = lambda value: value.strip().lower() in ("نعم", "ن", "yes", "y", "1", "true")
        db.set_settings(self.guild_id, idle_minutes=minutes,
                        panel_image=self.image_url.value.strip(),
                        show_image=int(yes(self.show_image.value)),
                        rating_enabled=int(yes(self.rating_enabled.value)),
                        owner_call_enabled=int(yes(self.calls_enabled.value)),
                        admin_call_enabled=int(yes(self.calls_enabled.value)))
        await interaction.response.send_message("تم حفظ الإعدادات العامة. أعد نشر اللوحة لتحديث صورتها.", ephemeral=True)


class PanelSelect(discord.ui.Select):
    def __init__(self,cog,guild_id):
        self.cog=cog; self.guild_id=guild_id
        types=db.list_types(guild_id,True)
        options=[discord.SelectOption(label=t["name"][:100],description=(t["description"] or "فتح تذكرة")[:100],
                                       value=str(t["id"]),emoji=t["emoji"] if t["emoji"] else None) for t in types[:25]]
        if not options: options=[discord.SelectOption(label="لا توجد أنواع مفعلة",value="none")]
        super().__init__(placeholder="اختر نوع التذكرة...", min_values=1, max_values=1, options=options, custom_id=f"ticket:panel:{guild_id}")
    async def callback(self,interaction):
        if self.values[0]=="none":
            await interaction.response.send_message("لا توجد أنواع تذاكر مضافة حالياً.",ephemeral=True); return
        await self.cog.create_ticket(interaction,int(self.values[0]))

class TicketPanelView(discord.ui.View):
    def __init__(self,cog,guild_id):
        super().__init__(timeout=None); self.add_item(PanelSelect(cog,guild_id))

class AddTicketMemberView(discord.ui.View):
    def __init__(self, cog):
        super().__init__(timeout=120)
        self.cog = cog
        self.add_item(AddTicketMemberSelect(cog))


class AddTicketMemberSelect(discord.ui.UserSelect):
    def __init__(self, cog):
        self.cog = cog
        super().__init__(placeholder="ابحث عن العضو الذي تريد إضافته", min_values=1, max_values=1)

    async def callback(self, interaction):
        row = self.cog.ticket_context(interaction)
        if not row:
            return await interaction.response.send_message("هذه القناة ليست تذكرة مسجلة.", ephemeral=True)
        t = db.get_type(row["type_id"])
        is_staff = is_manager(interaction.user) or (t and isinstance(interaction.user, discord.Member) and interaction.user.get_role(t["staff_role_id"]))
        if not is_staff:
            return await interaction.response.send_message("إضافة الأعضاء متاحة لفريق التذكرة والإدارة فقط.", ephemeral=True)
        member = self.values[0]
        if not isinstance(member, discord.Member):
            return await interaction.response.send_message("تعذر تحديد العضو داخل السيرفر.", ephemeral=True)
        await interaction.channel.set_permissions(
            member,
            view_channel=True,
            send_messages=True,
            read_message_history=True,
            reason=f"Added to ticket by {interaction.user}"
        )
        db.add_event(interaction.channel_id, "member_added", interaction.user.id, f"member={member.id}")
        await interaction.response.edit_message(content=f"تمت إضافة {member.mention} إلى التذكرة.", view=None)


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
    @discord.ui.button(label="إضافة عضو",style=discord.ButtonStyle.secondary,emoji="➕",custom_id="ticket:add_member")
    async def add_member(self,interaction,button):
        row = self.cog.ticket_context(interaction)
        if not row:
            return await interaction.response.send_message("هذه ليست تذكرة.", ephemeral=True)
        t = db.get_type(row["type_id"])
        allowed = is_manager(interaction.user) or (t and isinstance(interaction.user, discord.Member) and interaction.user.get_role(t["staff_role_id"]))
        if not allowed:
            return await interaction.response.send_message("إضافة الأعضاء متاحة لفريق التذكرة والإدارة فقط.", ephemeral=True)
        await interaction.response.send_message("ابحث عن العضو واختره لإضافته إلى هذه التذكرة:", view=AddTicketMemberView(self.cog), ephemeral=True)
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
    def __init__(self, cog):
        super().__init__(timeout=240)
        self.cog = cog

    @discord.ui.button(label="إضافة نوع", style=discord.ButtonStyle.success, emoji="➕", row=0)
    async def add_type(self, interaction, button):
        if not is_manager(interaction.user):
            return await interaction.response.send_message("ليس لديك صلاحية.", ephemeral=True)
        await interaction.response.send_modal(TicketTypeModal(self.cog))

    @discord.ui.button(label="تعديل نوع", style=discord.ButtonStyle.primary, emoji="📝", row=0)
    async def edit_type(self, interaction, button):
        if not is_manager(interaction.user):
            return await interaction.response.send_message("ليس لديك صلاحية.", ephemeral=True)
        await interaction.response.send_message("اختر النوع الذي تريد تعديله:", view=TypeActionView(self.cog, interaction.guild_id, "edit"), ephemeral=True)

    @discord.ui.button(label="حذف نوع", style=discord.ButtonStyle.danger, emoji="🗑️", row=0)
    async def delete_type(self, interaction, button):
        if not is_manager(interaction.user):
            return await interaction.response.send_message("ليس لديك صلاحية.", ephemeral=True)
        await interaction.response.send_message("اختر النوع الذي تريد حذفه:", view=TypeActionView(self.cog, interaction.guild_id, "delete"), ephemeral=True)

    @discord.ui.button(label="تفعيل / تعطيل", style=discord.ButtonStyle.secondary, emoji="🔁", row=1)
    async def toggle_type(self, interaction, button):
        if not is_manager(interaction.user):
            return await interaction.response.send_message("ليس لديك صلاحية.", ephemeral=True)
        await interaction.response.send_message("اختر النوع لتغيير حالته:", view=TypeActionView(self.cog, interaction.guild_id, "toggle"), ephemeral=True)

    @discord.ui.button(label="تخصيص وصف اللوحة", style=discord.ButtonStyle.primary, emoji="✏️", row=1)
    async def panel_text(self, interaction, button):
        if not is_manager(interaction.user):
            return await interaction.response.send_message("ليس لديك صلاحية.", ephemeral=True)
        await interaction.response.send_modal(PanelSettingsModal(interaction.guild_id))

    @discord.ui.button(label="إعدادات اللوقات", style=discord.ButtonStyle.secondary, emoji="📑", row=1)
    async def settings(self, interaction, button):
        if not is_manager(interaction.user):
            return await interaction.response.send_message("ليس لديك صلاحية.", ephemeral=True)
        await interaction.response.send_message("اختر قناة اللوقات:", view=SettingsView(self.cog), ephemeral=True)

    @discord.ui.button(label="إعدادات عامة", style=discord.ButtonStyle.secondary, emoji="⚙️", row=2)
    async def general_settings(self, interaction, button):
        if not is_manager(interaction.user):
            return await interaction.response.send_message("ليس لديك صلاحية.", ephemeral=True)
        await interaction.response.send_modal(GeneralSettingsModal(interaction.guild_id))

    @discord.ui.button(label="عرض الأنواع", style=discord.ButtonStyle.secondary, emoji="📋", row=2)
    async def show_types(self, interaction, button):
        types = db.list_types(interaction.guild_id)
        if not types:
            return await interaction.response.send_message("ما أضفت أي نوع حتى الآن.", ephemeral=True)
        lines = []
        for t in types:
            category = interaction.guild.get_channel(t["category_id"]) if t["category_id"] else None
            role = interaction.guild.get_role(t["staff_role_id"]) if t["staff_role_id"] else None
            lines.append(f"**{t['emoji']} {t['name']}** — {'مفعّل' if t['enabled'] else 'معطّل'}\nالوصف: {t['description'] or '—'}\nالفريق: {role.mention if role else 'رتبة غير موجودة'} | الكاتجوري: {category.name if category else 'غير محدد'}")
        await interaction.response.send_message("\n\n".join(lines)[:1900], ephemeral=True)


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
        self._registered_panel_guilds=set()
        self._ticket_number_lock = asyncio.Lock()
        self.idle_checker.start()
    def cog_unload(self): self.idle_checker.cancel()

    @commands.Cog.listener()
    async def on_ready(self):
        # Re-register guild-specific panel selects after every restart.
        for guild in self.bot.guilds:
            if guild.id not in self._registered_panel_guilds:
                self.bot.add_view(TicketPanelView(self, guild.id))
                self._registered_panel_guilds.add(guild.id)

    @commands.command(name="ادارة_تذاكر")
    async def ticket_admin(self,ctx):
        if not is_manager(ctx.author): return await ctx.reply("هذا الأمر للإدارة فقط.")
        embed=ticket_embed("Saudi Made | إدارة نظام التذاكر",
            "من هنا تقدر تضيف أنواع التذاكر وتضبط الرتب والكاتجوريات واللوقات والخمول والتقييم.\n"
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
        senior_role = interaction.guild.get_role(1555926197702230087)
        if senior_role:
            overwrites[senior_role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)
        # عدّاد مستقل لكل سيرفر، محفوظ في قاعدة البيانات حتى لا يعود إلى الصفر بعد إعادة التشغيل.
        async with self._ticket_number_lock:
            ticket_number = int(db.get_setting(interaction.guild_id, "ticket_counter", 0) or 0) + 1
            db.set_settings(interaction.guild_id, ticket_counter=ticket_number)
        channel=await interaction.guild.create_text_channel(
            name=f"ticket-{ticket_number:04d}",
            category=category,overwrites=overwrites,reason=f"فتح التذكرة رقم {ticket_number:04d}")
        db.create_ticket(channel.id,interaction.guild_id,interaction.user.id,type_id)
        db.add_event(channel.id,"created",interaction.user.id,f"ticket_number={ticket_number:04d}; type={t['name']}")
        embed=ticket_embed(f"{t['emoji']} {t['name']}",
            f"مرحباً {interaction.user.mention}\n\n"
            f"{(t['description'] or 'يرجى توضيح طلبك بالتفصيل، مع إرفاق المعلومات أو الصور ذات الصلة. سيقوم الفريق المختص بمراجعة طلبك والرد عليك في أقرب وقت ممكن.')}\n\n"
            f"اكتب تفاصيل طلبك وسيقوم فريق التكت بمساعدتك.\n"
            "يمكنك استخدام الأزرار المتاحة لطلب الإدارة أو مالك السيرفر أو إغلاق التذكرة.")
        await channel.send(content=staff.mention if staff else None,embed=embed,view=TicketControls(self))
        await interaction.response.send_message(f"تم فتح تذكرتك: {channel.mention}",ephemeral=True)

    @app_commands.command(name="تحذير", description="إصدار تحذير إداري وتحديث رتبة التحذير تلقائياً")
    @app_commands.guild_only()
    @app_commands.describe(
        العضو="العضو المراد إصدار التحذير له",
        نوع_التحذير="تصنيف المخالفة أو نوع التحذير",
        رقم_القانون="رقم القانون أو المادة المخالفة",
        سبب_التحذير="شرح سبب إصدار التحذير",
        صورة_الإثبات="إرفاق صورة إثبات المخالفة"
    )
    async def warning_command(
        self,
        interaction: discord.Interaction,
        العضو: discord.Member,
        نوع_التحذير: str,
        رقم_القانون: str,
        سبب_التحذير: str,
        صورة_الإثبات: discord.Attachment,
    ):
        staff_role_id = 1569283993671573524
        warning_roles = {
            "first": 1565442428893138955,
            "second": 1565442562511339611,
            "final": 1565442636158992475,
        }
        actor = interaction.user
        if not isinstance(actor, discord.Member) or (
            not actor.guild_permissions.administrator and actor.get_role(staff_role_id) is None
        ):
            return await interaction.response.send_message(
                "هذا الأمر مخصص لرتبة فريق العمل المخولة فقط.", ephemeral=True
            )
        if العضو.bot or العضو.id == actor.id:
            return await interaction.response.send_message(
                "لا يمكن إصدار تحذير لهذا العضو.", ephemeral=True
            )
        if not (صورة_الإثبات.content_type or "").startswith("image/"):
            return await interaction.response.send_message(
                "يجب إرفاق صورة إثبات بصيغة صورة.", ephemeral=True
            )

        first = interaction.guild.get_role(warning_roles["first"])
        second = interaction.guild.get_role(warning_roles["second"])
        final = interaction.guild.get_role(warning_roles["final"])
        if not all((first, second, final)):
            return await interaction.response.send_message(
                "تعذر تنفيذ التحذير: تأكد من وجود رتب التحذير الثلاث في السيرفر.", ephemeral=True
            )
        bot_member = interaction.guild.me
        if bot_member is None or bot_member.top_role <= max((first, second, final), key=lambda r: r.position):
            return await interaction.response.send_message(
                "رتبة البوت يجب أن تكون أعلى من رتب التحذير الثلاث حتى يستطيع إدارتها.", ephemeral=True
            )
        log_channel = interaction.guild.get_channel(1572232611835936789)
        if log_channel is None or not isinstance(log_channel, discord.TextChannel):
            return await interaction.response.send_message(
                "تعذر العثور على روم سجل التحذيرات المحدد. لم يتم تطبيق التحذير.", ephemeral=True
            )

        current_ids = {r.id for r in العضو.roles}
        if warning_roles["final"] in current_ids or warning_roles["second"] in current_ids:
            stage, new_role = "التحذير النهائي", final
        elif warning_roles["first"] in current_ids:
            stage, new_role = "التحذير الثاني", second
        else:
            stage, new_role = "التحذير الأول", first

        old_warning_roles = [r for r in (first, second, final) if r in العضو.roles]
        try:
            if old_warning_roles:
                await العضو.remove_roles(*old_warning_roles, reason=f"تحديث سجل التحذيرات بواسطة {actor}")
            await العضو.add_roles(new_role, reason=f"{stage} | {سبب_التحذير}")
        except discord.Forbidden:
            return await interaction.response.send_message(
                "البوت لا يملك صلاحية إدارة رتب التحذير. راجع ترتيب الرتب وصلاحياته.", ephemeral=True
            )

        embed = discord.Embed(
            title="سجل التحذيرات الإدارية",
            description="تم تسجيل تحذير إداري جديد في سجل العضو.",
            color=discord.Color.red() if stage == "التحذير النهائي" else discord.Color.orange(),
            timestamp=discord.utils.utcnow(),
        )
        embed.add_field(name="اسم العضو", value=f"{العضو.mention}\n`{العضو}`", inline=False)
        embed.add_field(name="اسم الإداري", value=f"{actor.mention}\n`{actor}`", inline=False)
        embed.add_field(name="نوع التحذير", value=f"{نوع_التحذير}\n**{stage}**", inline=False)
        embed.add_field(name="رقم القانون", value=رقم_القانون[:1024], inline=False)
        embed.add_field(name="سبب التحذير", value=سبب_التحذير[:1024], inline=False)
        embed.add_field(name="صورة الإثبات", value=f"[عرض صورة الإثبات]({صورة_الإثبات.url})", inline=False)
        embed.add_field(name="رتبة التحذير الحالية", value=new_role.mention, inline=False)
        embed.set_image(url=صورة_الإثبات.url)
        embed.set_footer(text=f"Member ID: {العضو.id} • Moderator ID: {actor.id}")
        await log_channel.send(embed=embed)
        await interaction.response.send_message(
            f"تم إصدار **{stage}** على {العضو.mention} وتحديث رتبته بنجاح.", ephemeral=True
        )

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
        # Guard against duplicate closing.
        current=db.get_ticket(channel.id)
        if not current or current["status"] != "open":
            return
        db.set_ticket(channel.id,status="closed",closed_by=closer_id)
        db.add_event(channel.id,"closed",closer_id,"تم إغلاق التذكرة")
        t=db.get_type(row["type_id"])
        claimant=row["claimant_id"]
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
                    f"**معرّف التذكرة:** `{channel.id}`\n"
                    f"**صاحب التذكرة:** {member.mention if member else f'`{row["opener_id"]}`'} (`{row['opener_id']}`)\n"
                    f"**نوع التذكرة:** {typ['name'] if typ else 'غير معروف'}\n"
                    f"**المستلم:** {claimant_member.mention if claimant_member else 'لم يتم الاستلام'}\n"
                    f"**المغلق بواسطة:** <@{closer_id}>\n"
                    f"**تاريخ الإنشاء المسجل:** `{created}`\n"
                    f"**حالة الإغلاق:** مغلقة\n"
                    f"**التقييم:** {str(rating['score'])+'/5' if rating else 'لم يتم التقييم'}\n\n"
                    f"**سجل أحداث التذكرة:**\n" + ( "\n".join(event_lines) if event_lines else "لا توجد أحداث مسجلة")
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
        senior_id=1555926197702230087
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
