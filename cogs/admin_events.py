import asyncio
import random
import re
import time
import discord
from discord import app_commands
from discord.ext import commands
from database import CREDIT_LINE, add_points, reset_guild_points


def parse_duration(duration_str: str) -> int | None:
    match = re.fullmatch(r"(\d+)([smhd])", duration_str.lower().strip())
    if not match:
        return None
    val = int(match.group(1))
    unit = match.group(2)
    mult = {"s": 1, "m": 60, "h": 3600, "d": 86400}
    return val * mult[unit]


class RouletteLobbyView(discord.ui.View):
    def __init__(self, host_id: int):
        super().__init__(timeout=30)
        self.host_id = host_id
        self.players: list[discord.Member] = []
        self.started = False

    def build_embed(self) -> discord.Embed:
        names = "\n".join([f"- {p.mention}" for p in self.players]) if self.players else "- لا يوجد مشاركون بعد"
        return discord.Embed(
            title="فعالية الروليت — فترة التسجيل",
            description=(
                f"اضغط **دخول الروليت** للمشاركة خلال 30 ثانية.\n"
                f"**المسؤول:** <@{self.host_id}>\n"
                f"**العدد:** `{len(self.players)}`\n\n{names}\n\n{CREDIT_LINE}"
            ),
            color=0x2B2D31,
        )

    @discord.ui.button(label="دخول الروليت", style=discord.ButtonStyle.secondary)
    async def join_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.started:
            await interaction.response.send_message(f"بدأ السحب بالفعل.\n{CREDIT_LINE}", ephemeral=True)
            return
        if interaction.user in self.players:
            await interaction.response.send_message(f"أنت مسجل مسبقاً في الروليت.\n{CREDIT_LINE}", ephemeral=True)
            return
        self.players.append(interaction.user)
        await interaction.response.edit_message(embed=self.build_embed(), view=self)
        await interaction.followup.send(f"تم تسجيل دخولك في الروليت.\n{CREDIT_LINE}", ephemeral=True)


class MafiaLobbyView(discord.ui.View):
    def __init__(self, host_id: int):
        super().__init__(timeout=40)
        self.host_id = host_id
        self.players: list[discord.Member] = []
        self.started = False

    def build_embed(self) -> discord.Embed:
        names = "\n".join([f"- {p.mention}" for p in self.players]) if self.players else "- لا يوجد لاعبون بعد"
        return discord.Embed(
            title="لعبة المافيا — تسجيل اللاعبين",
            description=(
                f"الحد الأدنى لبدء اللعبة: **4 لاعبين**.\n"
                f"اضغط **انضمام للعبة** خلال 40 ثانية.\n"
                f"**المسؤول:** <@{self.host_id}>\n"
                f"**اللاعبون (`{len(self.players)}`):**\n{names}\n\n{CREDIT_LINE}"
            ),
            color=0x2B2D31,
        )

    @discord.ui.button(label="انضمام للعبة", style=discord.ButtonStyle.secondary)
    async def join_mafia(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.started:
            await interaction.response.send_message(f"اللعبة بدأت بالفعل.\n{CREDIT_LINE}", ephemeral=True)
            return
        if interaction.user in self.players:
            await interaction.response.send_message(f"أنت منضم مسبقاً.\n{CREDIT_LINE}", ephemeral=True)
            return
        self.players.append(interaction.user)
        await interaction.response.edit_message(embed=self.build_embed(), view=self)
        await interaction.followup.send(f"تم انضمامك، سيتم إرسال دورك في الخاص عند بدء الجولة.\n{CREDIT_LINE}", ephemeral=True)


class GiveawayView(discord.ui.View):
    def __init__(self, host_id: int, prize: str, winners_count: int, end_ts: int):
        super().__init__(timeout=None)
        self.host_id = host_id
        self.prize = prize
        self.winners_count = winners_count
        self.end_ts = end_ts
        self.participants: set[int] = set()
        self.ended = False

    def build_embed(self) -> discord.Embed:
        status = f"ينتهي: <t:{self.end_ts}:R>" if not self.ended else "**انتهى القيفاواي**"
        return discord.Embed(
            title=f"قيفاواي: {self.prize}",
            description=(
                f"اضغط **مشاركة** للدخول في السحب.\n\n"
                f"**الفائزون:** `{self.winners_count}`\n"
                f"**المشاركون:** `{len(self.participants)}`\n"
                f"**بواسطة:** <@{self.host_id}>\n{status}\n\n{CREDIT_LINE}"
            ),
            color=0x2B2D31 if not self.ended else 0x1E1F22,
        )

    @discord.ui.button(label="مشاركة (0)", style=discord.ButtonStyle.secondary, custom_id="slash_gw_join")
    async def join_gw(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.ended:
            await interaction.response.send_message(f"انتهى هذا القيفاواي.\n{CREDIT_LINE}", ephemeral=True)
            return
        uid = interaction.user.id
        if uid in self.participants:
            self.participants.remove(uid)
            msg = "تم سحب مشاركتك."
        else:
            self.participants.add(uid)
            msg = "تم تسجيل مشاركتك."
        button.label = f"مشاركة ({len(self.participants)})"
        await interaction.response.edit_message(embed=self.build_embed(), view=self)
        await interaction.followup.send(f"{msg}\n{CREDIT_LINE}", ephemeral=True)


class AdminEventsCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="العاب", description="عرض قائمة جميع الألعاب والفعاليات المتاحة في البوت")
    async def slash_games_list(self, interaction: discord.Interaction):
        embed = discord.Embed(
            title="قائمة جميع الألعاب والفعاليات",
            description=(
                "**ألعاب الشات العام للأعضاء (بالنقطة `.`):**\n"
                "• `.اسرع` — كتابة الكلمة المعروضة بأسرع وقت.\n"
                "• `.خمن` — تخمين الكلمة من التلميح وشكل الحروف.\n"
                "• `.فكك` — تفكيك الكلمة بمسافات بين كل حرف.\n"
                "• `.عكس` — كتابة الكلمة معكوسة من النهاية للبداية.\n"
                "• `.قنبله` — إبطال القنبلة برمز سري قبل انتهاء الوقت.\n"
                "• `.ترتيب` — إعادة ترتيب حروف كلمة مبعثرة.\n"
                "• `.كود` — كتابة كود حروف وأرقام بدقة.\n"
                "• `.جمع` — جمع الحروف المتفرقة في كلمة واحدة.\n"
                "• `.حساب` — حل عملية حسابية سريعة.\n"
                "• `.اعلام` — تخمين اسم الدولة من العلم.\n"
                "• `.ايموجي` — حل لغز الإيموجي.\n"
                "• `.لو` — لعبة لو خيروك التفاعلية بالأزرار.\n"
                "• `.كت` — سؤال تفاعلي للشات.\n\n"
                "**الألعاب الجماعية والقيفاواي (بالسلاش `/` للأدمن ستريتر):**\n"
                "• `/روليت` — لعبة إقصاء جماعية حتى يتبقى فائز واحد.\n"
                "• `/مافيا` — توزيع أدوار سري وجولات ليل ونهار وتصويت.\n"
                "• `/ريبلكا` — تحدي محاكاة ومطابقة الصيغة المطلوبة بدقة وسرعة.\n"
                "• `/قيفاواي` — إنشاء سحب جوائز تفاعلي بالأزرار.\n\n"
                "**إدارة النقاط والأوامر العامة:**\n"
                "• `.شرح` — شرح كامل ومفصل لجميع أنظمة البوت.\n"
                "• `.نقاطي` / `/نقاطي` — عرض رصيد النقاط.\n"
                "• `.توب` / `/توب` — قائمة أعلى 10 متصدرين.\n"
                "• `/اعطاء_نقاط` — `/سحب_نقاط` — `/تصفير_نقاط` (للإدارة).\n\n"
                f"{CREDIT_LINE}"
            ),
            color=0x1E1F22,
        )
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="روليت", description="بدء فعالية الروليت الإقصائية (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    async def slash_roulette(self, interaction: discord.Interaction):
        lobby = RouletteLobbyView(interaction.user.id)
        await interaction.response.send_message(embed=lobby.build_embed(), view=lobby)
        msg = await interaction.original_response()

        await asyncio.sleep(30)
        lobby.started = True
        for child in lobby.children:
            child.disabled = True
        await msg.edit(embed=lobby.build_embed(), view=lobby)

        players = list(lobby.players)
        if len(players) < 2:
            await interaction.channel.send(f"تم إلغاء الروليت لعدم اكتمال العدد (مطلوب عضوان على الأقل).\n{CREDIT_LINE}")
            return

        await interaction.channel.send(f"انطلق الروليت بين **{len(players)}** مشاركين.\n{CREDIT_LINE}")
        await asyncio.sleep(2)

        while len(players) > 1:
            out = random.choice(players)
            players.remove(out)
            await interaction.channel.send(f"تم استبعاد {out.mention} — المتبقون: `{len(players)}`\n{CREDIT_LINE}")
            await asyncio.sleep(2.5)

        winner = players[0]
        pts = add_points(interaction.guild.id, winner.id, 3)
        await interaction.channel.send(f"الفائز بالروليت هو {winner.mention} (+3 نقاط) — رصيده: `{pts}`\n{CREDIT_LINE}")

    @app_commands.command(name="مافيا", description="بدء لعبة المافيا وتوزيع الأدوار (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    async def slash_mafia(self, interaction: discord.Interaction):
        lobby = MafiaLobbyView(interaction.user.id)
        await interaction.response.send_message(embed=lobby.build_embed(), view=lobby)
        msg = await interaction.original_response()

        await asyncio.sleep(40)
        lobby.started = True
        for child in lobby.children:
            child.disabled = True
        await msg.edit(embed=lobby.build_embed(), view=lobby)

        alive = list(lobby.players)
        if len(alive) < 4:
            await interaction.channel.send(f"تم إلغاء المافيا (الحد الأدنى 4 لاعبين).\n{CREDIT_LINE}")
            return

        shuffled = list(alive)
        random.shuffle(shuffled)
        mafia_count = max(1, len(shuffled) // 3)
        roles: dict[int, str] = {}

        for idx, member in enumerate(shuffled):
            if idx < mafia_count:
                roles[member.id] = "مافيا"
            elif idx == mafia_count:
                roles[member.id] = "محقق"
            elif idx == mafia_count + 1 and len(shuffled) >= 5:
                roles[member.id] = "طبيب"
            else:
                roles[member.id] = "مواطن"

            try:
                await member.send(f"دورك في لعبة المافيا هو: **{roles[member.id]}**\n{CREDIT_LINE}")
            except Exception:
                pass

        await interaction.channel.send(
            f"تم توزيع الأدوار سراً على **{len(alive)}** لاعبين. تبدأ الجولة الأولى!\n{CREDIT_LINE}"
        )

        round_num = 1
        while True:
            mafia_alive = [m for m in alive if roles.get(m.id) == "مافيا"]
            town_alive = [m for m in alive if roles.get(m.id) != "مافيا"]

            if not mafia_alive:
                for m in town_alive:
                    add_points(interaction.guild.id, m.id, 2)
                await interaction.channel.send(f"انتصار **المواطنين**! (+2 نقطة لكل ناجٍ)\n{CREDIT_LINE}")
                break

            if len(mafia_alive) >= len(town_alive):
                for m in mafia_alive:
                    add_points(interaction.guild.id, m.id, 3)
                await interaction.channel.send(f"انتصار **المافيا**! (+3 نقاط لكل عضو مافيا)\n{CREDIT_LINE}")
                break

            await interaction.channel.send(
                f"**الجولة {round_num} — الليل:** المافيا تختار هدفها خلال 20 ثانية.\n{CREDIT_LINE}"
            )
            await asyncio.sleep(20)

            victim = random.choice(town_alive)
            alive.remove(victim)
            await interaction.channel.send(f"أصبح الصباح وعُثر على {victim.mention} خارج اللعبة.\n{CREDIT_LINE}")

            mafia_alive = [m for m in alive if roles.get(m.id) == "مافيا"]
            town_alive = [m for m in alive if roles.get(m.id) != "مافيا"]
            if not mafia_alive or len(mafia_alive) >= len(town_alive) or len(alive) <= 2:
                continue

            await interaction.channel.send(
                f"**وقت النقاش والتصويت (20 ثانية):** اكتبوا اسم أو منشن من تشكّون أنه من المافيا.\n{CREDIT_LINE}"
            )
            votes: dict[int, int] = {}

            def vote_check(m: discord.Message):
                return m.channel.id == interaction.channel.id and m.author in alive

            end_vote = time.time() + 20
            while time.time() < end_vote:
                try:
                    v_msg = await self.bot.wait_for("message", timeout=end_vote - time.time(), check=vote_check)
                    for target_m in alive:
                        if target_m.mention in v_msg.content or target_m.name.lower() in v_msg.content.lower():
                            votes[target_m.id] = votes.get(target_m.id, 0) + 1
                            break
                except asyncio.TimeoutError:
                    break

            if votes:
                accused_id = max(votes.items(), key=lambda x: x[1])[0]
                accused = discord.utils.get(alive, id=accused_id)
                if accused:
                    alive.remove(accused)
                    await interaction.channel.send(
                        f"تم استبعاد {accused.mention} بالتصويت — كان دوره: **{roles.get(accused.id)}**\n{CREDIT_LINE}"
                    )
            else:
                await interaction.channel.send(f"لم يُحسم التصويت هذه الجولة.\n{CREDIT_LINE}")

            round_num += 1

    @app_commands.command(name="ريبلكا", description="بدء لعبة ريبلكا الجماعية لمحاكاة الصيغ (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    async def slash_replica(self, interaction: discord.Interaction):
        challenges = [
            ("اكتب كلمة **تحدي** محاطة بنجمة من كل طرف مثل: `*تحدي*`", "*تحدي*"),
            ("اكتب كلمة **نصر** معكوسة وبأحرف مفصولة بمسافة: `ر ص ن`", "ر ص ن"),
            ("اكتب الرمز **`#WIN2026#`** بالضبط", "#WIN2026#"),
            ("اكتب كلمة **ريبلكا** بحروف متباعدة بشرطة سفلية: `ر_ي_ب_ل_ك_ا`", "ر_ي_ب_ل_ك_ا"),
        ]
        prompt_text, target_replica = random.choice(challenges)

        embed = discord.Embed(
            title="لعبة ريبلكا (Replica)",
            description=(
                f"أول مشارك يطابق الصيغة المطلوبة بدقة خلال 25 ثانية يفوز بنقطتين:\n\n"
                f"**المطلوب:** {prompt_text}\n\n{CREDIT_LINE}"
            ),
            color=0x2B2D31,
        )
        await interaction.response.send_message(embed=embed)
        start = time.time()

        def check(m: discord.Message):
            return m.channel.id == interaction.channel.id and not m.author.bot and m.content.strip() == target_replica

        try:
            msg = await self.bot.wait_for("message", timeout=25.0, check=check)
            elapsed = round(time.time() - start, 2)
            pts = add_points(interaction.guild.id, msg.author.id, 2)
            await interaction.channel.send(
                f"مطابقة مثالية من {msg.author.mention} في `{elapsed} ثانية` (+2 نقطة) — رصيدك: `{pts}`\n{CREDIT_LINE}"
            )
        except asyncio.TimeoutError:
            await interaction.channel.send(
                f"انتهى الوقت ولم يطابق أحد الصيغة. المطلوب كان: `{target_replica}`\n{CREDIT_LINE}"
            )

    @app_commands.command(name="قيفاواي", description="إنشاء قيفاواي جديد (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(
        المدة="مثال: 30s أو 10m أو 2h أو 1d",
        الفائزون="عدد الفائزين",
        الجائزة="اسم الجائزة",
    )
    async def slash_giveaway(
        self,
        interaction: discord.Interaction,
        المدة: str,
        الفائزون: int,
        الجائزة: str,
    ):
        seconds = parse_duration(المدة)
        if not seconds or الفائزون < 1:
            await interaction.response.send_message(
                f"صيغة المدة غير صحيحة. استخدم مثال: `30s` أو `10m` أو `2h` أو `1d`.\n{CREDIT_LINE}",
                ephemeral=True,
            )
            return

        end_ts = int(time.time()) + seconds
        view = GiveawayView(interaction.user.id, الجائزة.strip(), الفائزون, end_ts)
        await interaction.response.send_message(embed=view.build_embed(), view=view)
        msg = await interaction.original_response()

        await asyncio.sleep(seconds)
        view.ended = True
        for child in view.children:
            child.disabled = True

        if not view.participants:
            await msg.edit(embed=view.build_embed(), view=view)
            await interaction.channel.send(f"انتهى قيفاواي **{الجائزة}** بدون مشاركين.\n{CREDIT_LINE}")
            return

        k = min(الفائزون, len(view.participants))
        winners = random.sample(list(view.participants), k=k)
        mentions = ", ".join([f"<@{uid}>" for uid in winners])
        await msg.edit(embed=view.build_embed(), view=view)
        await interaction.channel.send(f"مبروك للفائزين في قيفاواي **{الجائزة}**: {mentions}\n{CREDIT_LINE}")

    @app_commands.command(name="اعطاء_نقاط", description="إضافة نقاط لعضو معين (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    async def slash_give_points(self, interaction: discord.Interaction, عضو: discord.Member, العدد: int):
        new_pts = add_points(interaction.guild.id, عضو.id, العدد)
        await interaction.response.send_message(
            f"تمت إضافة `{العدد}` نقطة إلى {عضو.mention} — رصيده الحالي: `{new_pts}`\n{CREDIT_LINE}"
        )

    @app_commands.command(name="سحب_نقاط", description="خصم نقاط من عضو معين (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    async def slash_remove_points(self, interaction: discord.Interaction, عضو: discord.Member, العدد: int):
        new_pts = add_points(interaction.guild.id, عضو.id, -abs(العدد))
        await interaction.response.send_message(
            f"تم خصم `{abs(العدد)}` نقطة من {عضو.mention} — رصيده الحالي: `{new_pts}`\n{CREDIT_LINE}"
        )

    @app_commands.command(name="تصفير_نقاط", description="تصفير جميع نقاط السيرفر (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    async def slash_reset_points(self, interaction: discord.Interaction):
        reset_guild_points(interaction.guild.id)
        await interaction.response.send_message(f"تم تصفير جميع نقاط الفعاليات في السيرفر بنجاح.\n{CREDIT_LINE}")


async def setup(bot: commands.Bot):
    await bot.add_cog(AdminEventsCog(bot))
