import asyncio
import random
import re
import time
import discord
from discord import app_commands
from discord.ext import commands
from database import CREDIT_LINE, add_points, end_channel_game, is_channel_busy, start_channel_game
from generators import next_unique_math, next_unique_word

# روابط/أسماء ملفات الصور المرفقة للفعاليات
BANNER_ROULETTE = "roulette_banner.png"
BANNER_MAFIA = "mafia_banner.png"
BANNER_GIVEAWAY = "giveaway_banner.png"
BANNER_REPLICA = "replica_banner.png"


def _attach_banner(filename: str) -> discord.File | None:
    if filename and os.path.exists(filename):
        return discord.File(filename, filename=filename)
    return None


import os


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
        emb = discord.Embed(
            title="روليت — لوبي الانضمام",
            description=(
                f"اضغط **دخول العجلة** للمشاركة خلال 30 ثانية.\n"
                f"في كل جولة يختار سهم العجلة لاعباً يضغط على زر الضحية لإقصائها.\n\n"
                f"**المنظم:** <@{self.host_id}>\n"
                f"**المشاركون (`{len(self.players)}`):**\n{names}\n\n{CREDIT_LINE}"
            ),
            color=0x2B2D31,
        )
        if os.path.exists(BANNER_ROULETTE):
            emb.set_image(url=f"attachment://{BANNER_ROULETTE}")
        return emb

    @discord.ui.button(label="دخول العجلة", style=discord.ButtonStyle.secondary)
    async def join_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.started:
            await interaction.response.send_message(f"بدأت الروليت بالفعل.\n{CREDIT_LINE}", ephemeral=True)
            return
        if any(p.id == interaction.user.id for p in self.players):
            await interaction.response.send_message(f"أنت مسجل مسبقاً.\n{CREDIT_LINE}", ephemeral=True)
            return
        self.players.append(interaction.user)
        await interaction.response.edit_message(embed=self.build_embed(), view=self)
        await interaction.followup.send(f"تم تسجيل دخولك.\n{CREDIT_LINE}", ephemeral=True)


class RouletteButtonsView(discord.ui.View):
    def __init__(self, spinner: discord.Member, targets: list[discord.Member]):
        super().__init__(timeout=20)
        self.spinner = spinner
        self.chosen_target: discord.Member | None = None

        for idx, member in enumerate(targets[:20]):
            btn = discord.ui.Button(
                label=member.display_name[:75],
                style=discord.ButtonStyle.secondary,
                row=idx // 4,
                custom_id=f"roulette_elim_{member.id}_{idx}",
            )
            btn.callback = self._make_elim_cb(member)
            self.add_item(btn)

    def _make_elim_cb(self, target_member: discord.Member):
        async def cb(interaction: discord.Interaction):
            if interaction.user.id != self.spinner.id:
                await interaction.response.send_message(
                    f"فقط {self.spinner.mention} هو من يضغط على زر الإقصاء في هذه الجولة.\n{CREDIT_LINE}",
                    ephemeral=True,
                )
                return
            self.chosen_target = target_member
            for child in self.children:
                child.disabled = True
            await interaction.response.edit_message(view=self)
            self.stop()

        return cb


class XOView(discord.ui.View):
    def __init__(self, p1: discord.Member, p2: discord.Member, timeout_sec: float = 90.0):
        super().__init__(timeout=timeout_sec)
        self.players = [p1, p2]
        self.marks = {p1.id: "X", p2.id: "O"}
        self.turn_idx = 0
        self.board = [" "] * 9
        self.winner: discord.Member | str | None = None
        self._rebuild()

    def _rebuild(self):
        self.clear_items()
        for i in range(9):
            val = self.board[i]
            btn = discord.ui.Button(label=val if val != " " else "·", style=discord.ButtonStyle.secondary, row=i // 3)
            if val != " " or self.winner is not None:
                btn.disabled = True
            btn.callback = self._cell_cb(i)
            self.add_item(btn)

    def _check(self) -> str | None:
        lines = [
            (0, 1, 2), (3, 4, 5), (6, 7, 8),
            (0, 3, 6), (1, 4, 7), (2, 5, 8),
            (0, 4, 8), (2, 4, 6),
        ]
        for a, b, c in lines:
            if self.board[a] != " " and self.board[a] == self.board[b] == self.board[c]:
                return self.board[a]
        return "DRAW" if " " not in self.board else None

    def _cell_cb(self, idx: int):
        async def handler(interaction: discord.Interaction):
            curr = self.players[self.turn_idx]
            if interaction.user.id != curr.id:
                await interaction.response.send_message(f"الدور الآن على {curr.mention}.\n{CREDIT_LINE}", ephemeral=True)
                return
            self.board[idx] = self.marks[curr.id]
            res = self._check()
            if res == "DRAW":
                self.winner = "DRAW"
            elif res in ("X", "O"):
                self.winner = curr
                add_points(interaction.guild.id, curr.id, 2)
            else:
                self.turn_idx = 1 - self.turn_idx
            self._rebuild()
            await interaction.response.edit_message(embed=self.build_embed(), view=self)
            if self.winner is not None:
                self.stop()
        return handler

    def build_embed(self) -> discord.Embed:
        if self.winner == "DRAW":
            status = "**انتهت المباراة بالتعادل**"
        elif isinstance(self.winner, discord.Member):
            status = f"**الفائز:** {self.winner.mention} (+2 نقطة)"
        else:
            curr = self.players[self.turn_idx]
            status = f"**الدور على:** {curr.mention} (`{self.marks[curr.id]}`)"
        return discord.Embed(
            title="XO",
            description=f"{self.players[0].mention} (`X`) ضد {self.players[1].mention} (`O`)\n{status}\n\n{CREDIT_LINE}",
            color=0x2B2D31,
        )


class RPSView(discord.ui.View):
    def __init__(self, p1: discord.Member, p2: discord.Member):
        super().__init__(timeout=30)
        self.p1 = p1
        self.p2 = p2
        self.choices: dict[int, str] = {}

    async def _pick(self, interaction: discord.Interaction, val: str):
        if interaction.user.id not in (self.p1.id, self.p2.id):
            await interaction.response.send_message(f"المباراة بين {self.p1.mention} و {self.p2.mention} فقط.\n{CREDIT_LINE}", ephemeral=True)
            return
        self.choices[interaction.user.id] = val
        await interaction.response.send_message(f"تم تسجيل اختيارك سراً.\n{CREDIT_LINE}", ephemeral=True)
        if len(self.choices) == 2:
            for c in self.children:
                c.disabled = True
            await interaction.message.edit(view=self)
            self.stop()

    @discord.ui.button(label="حجرة", style=discord.ButtonStyle.secondary)
    async def r_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._pick(interaction, "حجرة")

    @discord.ui.button(label="ورقة", style=discord.ButtonStyle.secondary)
    async def p_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._pick(interaction, "ورقة")

    @discord.ui.button(label="مقص", style=discord.ButtonStyle.secondary)
    async def s_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._pick(interaction, "مقص")


class MafiaLobbyView(discord.ui.View):
    def __init__(self, host_id: int):
        super().__init__(timeout=40)
        self.host_id = host_id
        self.players: list[discord.Member] = []
        self.started = False

    def build_embed(self) -> discord.Embed:
        names = "\n".join([f"- {p.mention}" for p in self.players]) if self.players else "- لا يوجد لاعبون بعد"
        emb = discord.Embed(
            title="مافيا — لوبي التسجيل",
            description=(
                f"الحد الأدنى: **4 لاعبين**.\n"
                f"الأدوار: **مافيا**، **محقق**، **دكتور**، و**مواطن**.\n"
                f"اضغط **انضمام للعبة** خلال 40 ثانية.\n\n"
                f"**المنظم:** <@{self.host_id}>\n"
                f"**اللاعبون (`{len(self.players)}`):**\n{names}\n\n{CREDIT_LINE}"
            ),
            color=0x2B2D31,
        )
        if os.path.exists(BANNER_MAFIA):
            emb.set_image(url=f"attachment://{BANNER_MAFIA}")
        return emb

    @discord.ui.button(label="انضمام للعبة", style=discord.ButtonStyle.secondary)
    async def join_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.started:
            await interaction.response.send_message(f"بدأت المافيا بالفعل.\n{CREDIT_LINE}", ephemeral=True)
            return
        if any(p.id == interaction.user.id for p in self.players):
            await interaction.response.send_message(f"أنت منضم مسبقاً.\n{CREDIT_LINE}", ephemeral=True)
            return
        self.players.append(interaction.user)
        await interaction.response.edit_message(embed=self.build_embed(), view=self)
        await interaction.followup.send(f"تم انضمامك، ستصلك رسالتك الخاصة عند توزيع الأدوار.\n{CREDIT_LINE}", ephemeral=True)


class NightActionButtonsView(discord.ui.View):
    def __init__(self, actor: discord.Member, targets: list[discord.Member], action_label: str):
        super().__init__(timeout=18)
        self.actor = actor
        self.chosen_id: int | None = None

        for idx, m in enumerate(targets[:20]):
            btn = discord.ui.Button(
                label=f"{action_label}: {m.display_name[:60]}",
                style=discord.ButtonStyle.secondary,
                row=idx // 4,
                custom_id=f"night_act_{actor.id}_{m.id}_{idx}",
            )
            btn.callback = self._cb(m.id)
            self.add_item(btn)

    def _cb(self, target_id: int):
        async def handler(interaction: discord.Interaction):
            if interaction.user.id != self.actor.id:
                await interaction.response.send_message("هذا الزر خاص بدورك فقط.", ephemeral=True)
                return
            self.chosen_id = target_id
            for c in self.children:
                c.disabled = True
            await interaction.response.edit_message(view=self)
            self.stop()
        return handler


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
        emb = discord.Embed(
            title=f"قيفاواي — {self.prize}",
            description=(
                f"اضغط **مشاركة** للدخول في السحب.\n\n"
                f"**الفائزون:** `{self.winners_count}`\n"
                f"**المشاركون:** `{len(self.participants)}`\n"
                f"**بواسطة:** <@{self.host_id}>\n{status}\n\n{CREDIT_LINE}"
            ),
            color=0x2B2D31 if not self.ended else 0x1E1F22,
        )
        if os.path.exists(BANNER_GIVEAWAY):
            emb.set_image(url=f"attachment://{BANNER_GIVEAWAY}")
        return emb

    @discord.ui.button(label="مشاركة (0)", style=discord.ButtonStyle.secondary, custom_id="gw_join_btn")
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

    async def _acquire(self, interaction: discord.Interaction, label: str) -> bool:
        busy, reason = is_channel_busy(interaction.channel_id)
        if busy:
            await interaction.response.send_message(f"{reason}\n{CREDIT_LINE}", ephemeral=True)
            return False
        start_channel_game(interaction.channel_id, label)
        return True

    @app_commands.command(name="العاب", description="عرض قائمة العاب السيرفر و العاب فردية")
    async def slash_games_list(self, interaction: discord.Interaction):
        server_games = [
            "روليت", "xo", "مافيا", "كراسي", "حجرة", "نرد", "عجلة",
            "hotxo", "غميضة", "ريبلكا", "خمن", "رسمة", "كلمة"
        ]
        solo_games = [
            "زر", "اسرع", "فكك", "ادمج", "اعلام", "اعكس",
            "حرف", "صحح", "ترتيب", "الوان", "ايموجي", "اكشف"
        ]
        desc = (
            "**العاب السيرفر**\n"
            + "\n".join([f"`-` {g}" for g in server_games])
            + "\n\n**العاب فردية**\n"
            + "\n".join([f"`-` {g}" for g in solo_games])
            + f"\n\n{CREDIT_LINE}"
        )
        await interaction.response.send_message(embed=discord.Embed(title="قائمة الألعاب", description=desc, color=0x1E1F22))

    @app_commands.command(name="روليت", description="بدء روليت الأزرار التفاعلية (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    async def slash_roulette(self, interaction: discord.Interaction):
        if not await self._acquire(interaction, "روليت"):
            return
        try:
            lobby = RouletteLobbyView(interaction.user.id)
            f = _attach_banner(BANNER_ROULETTE)
            if f:
                await interaction.response.send_message(embed=lobby.build_embed(), view=lobby, file=f)
            else:
                await interaction.response.send_message(embed=lobby.build_embed(), view=lobby)
            msg = await interaction.original_response()

            await asyncio.sleep(30)
            lobby.started = True
            for c in lobby.children:
                c.disabled = True
            await msg.edit(embed=lobby.build_embed(), view=lobby)

            players = list(lobby.players)
            if len(players) < 2:
                await interaction.channel.send(f"تم إلغاء الروليت لعدم اكتمال العدد (مطلوب عضوان على الأقل).\n{CREDIT_LINE}")
                return

            round_num = 1
            while len(players) > 1:
                await interaction.channel.send(
                    embed=discord.Embed(title=f"روليت — الجولة {round_num}", description=f"تدور العجلة الآن...\n\n{CREDIT_LINE}", color=0x2B2D31)
                )
                await asyncio.sleep(2)
                spinner = random.choice(players)
                others = [p for p in players if p.id != spinner.id]
                btn_view = RouletteButtonsView(spinner, others)

                round_msg = await interaction.channel.send(
                    embed=discord.Embed(
                        title=f"اختيار {spinner.display_name}",
                        description=f"وقع السهم على {spinner.mention} — اضغط زر اللاعب الذي تريد إقصاءه خلال 20 ثانية.\n\n{CREDIT_LINE}",
                        color=0x1E1F22,
                    ),
                    view=btn_view,
                )
                await btn_view.wait()
                victim = btn_view.chosen_target or random.choice(others)
                for child in btn_view.children:
                    child.disabled = True
                await round_msg.edit(view=btn_view)

                players = [p for p in players if p.id != victim.id]
                await interaction.channel.send(
                    f"تم إقصاء {victim.mention} — المتبقون: **`{len(players)}`**\n{CREDIT_LINE}"
                )
                round_num += 1
                await asyncio.sleep(1.2)

            winner = players[0]
            pts = add_points(interaction.guild.id, winner.id, 3)
            await interaction.channel.send(f"الفائز بالروليت هو {winner.mention} (+3 نقاط) — رصيده: **`{pts}`**\n{CREDIT_LINE}")
        finally:
            end_channel_game(interaction.channel_id)

    @app_commands.command(name="مافيا", description="بدء لعبة المافيا مع كشف المافيا عند الفوز ودكتور (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    async def slash_mafia(self, interaction: discord.Interaction):
        if not await self._acquire(interaction, "مافيا"):
            return
        try:
            lobby = MafiaLobbyView(interaction.user.id)
            f = _attach_banner(BANNER_MAFIA)
            if f:
                await interaction.response.send_message(embed=lobby.build_embed(), view=lobby, file=f)
            else:
                await interaction.response.send_message(embed=lobby.build_embed(), view=lobby)
            msg = await interaction.original_response()

            await asyncio.sleep(40)
            lobby.started = True
            for c in lobby.children:
                c.disabled = True
            await msg.edit(embed=lobby.build_embed(), view=lobby)

            alive = list(lobby.players)
            if len(alive) < 4:
                await interaction.channel.send(f"تم إلغاء المافيا (الحد الأدنى 4 لاعبين).\n{CREDIT_LINE}")
                return

            shuffled = list(alive)
            random.shuffle(shuffled)
            mafia_count = max(1, len(shuffled) // 3)
            roles: dict[int, str] = {}
            all_members_map: dict[int, discord.Member] = {m.id: m for m in alive}
            mafia_members: list[discord.Member] = []
            detective_member: discord.Member | None = None
            doctor_member: discord.Member | None = None

            for idx, member in enumerate(shuffled):
                if idx < mafia_count:
                    roles[member.id] = "مافيا"
                    mafia_members.append(member)
                elif idx == mafia_count:
                    roles[member.id] = "محقق"
                    detective_member = member
                elif idx == mafia_count + 1:
                    roles[member.id] = "دكتور"
                    doctor_member = member
                else:
                    roles[member.id] = "مواطن"

                try:
                    await member.send(f"دورك في لعبة المافيا: **{roles[member.id]}**\n{CREDIT_LINE}")
                except Exception:
                    pass

            mafia_mentions_all = ", ".join([m.mention for m in mafia_members])
            await interaction.channel.send(
                f"تم توزيع الأدوار سراً على **{len(alive)}** لاعبين (مافيا، محقق، دكتور، مواطنون).\n{CREDIT_LINE}"
            )

            round_num = 1
            while True:
                mafia_alive = [m for m in alive if roles.get(m.id) == "مافيا"]
                town_alive = [m for m in alive if roles.get(m.id) != "مافيا"]

                if not mafia_alive:
                    for m in town_alive:
                        add_points(interaction.guild.id, m.id, 2)
                    roles_summary = "\n".join([f"- {all_members_map[uid].mention}: **{r}**" for uid, r in roles.items()])
                    await interaction.channel.send(
                        embed=discord.Embed(
                            title="انتصار المواطنين",
                            description=f"تم القضاء على المافيا (+2 نقطة لكل ناجٍ).\n\n**الأدوار:**\n{roles_summary}\n\n{CREDIT_LINE}",
                            color=0x2B2D31,
                        )
                    )
                    break

                if len(mafia_alive) >= len(town_alive):
                    for m in mafia_alive:
                        add_points(interaction.guild.id, m.id, 3)
                    roles_summary = "\n".join([f"- {all_members_map[uid].mention}: **{r}**" for uid, r in roles.items()])
                    await interaction.channel.send(
                        embed=discord.Embed(
                            title="انتصار المافيا",
                            description=(
                                f"سيطرت **المافيا** على الجولة (+3 نقاط لكل عضو مافيا).\n"
                                f"**أعضاء المافيا:** {mafia_mentions_all}\n\n"
                                f"**جميع الأدوار:**\n{roles_summary}\n\n{CREDIT_LINE}"
                            ),
                            color=0x1E1F22,
                        )
                    )
                    break

                await interaction.channel.send(f"**الجولة {round_num} — الليل:** 18 ثانية للتحركات الليلية.\n{CREDIT_LINE}")

                mafia_target_id: int | None = None
                protected_id: int | None = None

                tasks = []

                async def run_mafia_pick():
                    nonlocal mafia_target_id
                    if mafia_alive and town_alive:
                        boss = random.choice(mafia_alive)
                        try:
                            mv = NightActionButtonsView(boss, town_alive, "استهداف")
                            m_msg = await boss.send(f"اختر هدف المافيا هذه الليلة:\n{CREDIT_LINE}", view=mv)
                            await mv.wait()
                            mafia_target_id = mv.chosen_id
                            try:
                                await m_msg.edit(view=mv)
                            except Exception:
                                pass
                        except Exception:
                            pass

                async def run_doc_pick():
                    nonlocal protected_id
                    if doctor_member and any(p.id == doctor_member.id for p in alive):
                        try:
                            dv = NightActionButtonsView(doctor_member, alive, "حماية")
                            d_msg = await doctor_member.send(f"اختر لاعباً لحمايته هذه الليلة:\n{CREDIT_LINE}", view=dv)
                            await dv.wait()
                            protected_id = dv.chosen_id
                            try:
                                await d_msg.edit(view=dv)
                            except Exception:
                                pass
                        except Exception:
                            pass

                async def run_det_pick():
                    if detective_member and any(p.id == detective_member.id for p in alive):
                        others_det = [p for p in alive if p.id != detective_member.id]
                        if others_det:
                            try:
                                detv = NightActionButtonsView(detective_member, others_det, "كشف")
                                det_msg = await detective_member.send(f"اختر لاعباً لكشف دوره:\n{CREDIT_LINE}", view=detv)
                                await detv.wait()
                                if detv.chosen_id:
                                    r_name = roles.get(detv.chosen_id, "مواطن")
                                    await detective_member.send(f"دور <@{detv.chosen_id}> هو: **{r_name}**\n{CREDIT_LINE}")
                                try:
                                    await det_msg.edit(view=detv)
                                except Exception:
                                    pass
                            except Exception:
                                pass

                tasks.extend([asyncio.create_task(run_mafia_pick()), asyncio.create_task(run_doc_pick()), asyncio.create_task(run_det_pick())])
                await asyncio.sleep(18)
                for t in tasks:
                    if not t.done():
                        t.cancel()

                victim = all_members_map.get(mafia_target_id) if mafia_target_id and any(p.id == mafia_target_id for p in town_alive) else random.choice(town_alive)

                if protected_id == victim.id:
                    await interaction.channel.send(f"أصبح الصباح ونجا {victim.mention} بفضل تدخل **الدكتور**!\n{CREDIT_LINE}")
                else:
                    alive = [m for m in alive if m.id != victim.id]
                    await interaction.channel.send(f"أصبح الصباح وخرج {victim.mention} من اللعبة.\n{CREDIT_LINE}")

                mafia_alive = [m for m in alive if roles.get(m.id) == "مافيا"]
                town_alive = [m for m in alive if roles.get(m.id) != "مافيا"]
                if not mafia_alive or len(mafia_alive) >= len(town_alive) or len(alive) <= 2:
                    continue

                await interaction.channel.send(f"**وقت التصويت (20 ثانية):** اكتب اسم أو منشن من تشكّون أنه من المافيا.\n{CREDIT_LINE}")
                votes: dict[int, int] = {}
                end_vote = time.time() + 20

                while time.time() < end_vote:
                    try:
                        v_msg = await self.bot.wait_for(
                            "message",
                            timeout=end_vote - time.time(),
                            check=lambda m: m.channel.id == interaction.channel_id and any(p.id == m.author.id for p in alive),
                        )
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
                        alive = [m for m in alive if m.id != accused.id]
                        await interaction.channel.send(
                            f"تم استبعاد {accused.mention} بالتصويت — دوره كان: **{roles.get(accused.id)}**\n{CREDIT_LINE}"
                        )
                else:
                    await interaction.channel.send(f"لم يُحسم التصويت هذه الجولة.\n{CREDIT_LINE}")

                round_num += 1
        finally:
            end_channel_game(interaction.channel_id)

    @app_commands.command(name="xo", description="بدء مباراة XO بين لاعبين (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    async def slash_xo(self, interaction: discord.Interaction, اللاعب_الاول: discord.Member, اللاعب_الثاني: discord.Member):
        if not await self._acquire(interaction, "xo"):
            return
        try:
            if اللاعب_الاول.id == اللاعب_الثاني.id or اللاعب_الاول.bot or اللاعب_الثاني.bot:
                await interaction.response.send_message(f"اختر عضوين حقيقيين مختلفين.\n{CREDIT_LINE}", ephemeral=True)
                return
            view = XOView(اللاعب_الاول, اللاعب_الثاني, timeout_sec=90.0)
            await interaction.response.send_message(embed=view.build_embed(), view=view)
            msg = await interaction.original_response()
            await view.wait()
            for c in view.children:
                c.disabled = True
            await msg.edit(embed=view.build_embed(), view=view)
        finally:
            end_channel_game(interaction.channel_id)

    @app_commands.command(name="hotxo", description="جولة XO سريعة بين لاعبين (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    async def slash_hotxo(self, interaction: discord.Interaction, اللاعب_الاول: discord.Member, اللاعب_الثاني: discord.Member):
        if not await self._acquire(interaction, "hotxo"):
            return
        try:
            if اللاعب_الاول.id == اللاعب_الثاني.id or اللاعب_الاول.bot or اللاعب_الثاني.bot:
                await interaction.response.send_message(f"اختر عضوين حقيقيين مختلفين.\n{CREDIT_LINE}", ephemeral=True)
                return
            view = XOView(اللاعب_الاول, اللاعب_الثاني, timeout_sec=35.0)
            await interaction.response.send_message(embed=view.build_embed(), view=view)
            msg = await interaction.original_response()
            await view.wait()
            for c in view.children:
                c.disabled = True
            await msg.edit(embed=view.build_embed(), view=view)
        finally:
            end_channel_game(interaction.channel_id)

    @app_commands.command(name="كراسي", description="بدء لعبة الكراسي السريعة (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    async def slash_chairs(self, interaction: discord.Interaction):
        if not await self._acquire(interaction, "كراسي"):
            return
        try:
            await interaction.response.send_message(
                embed=discord.Embed(title="الكراسي", description=f"اكتب **`جلوس`** بأسرع وقت للفوز بنقطتين!\n\n{CREDIT_LINE}", color=0x2B2D31)
            )
            start = time.time()
            msg = await self.bot.wait_for(
                "message",
                timeout=20.0,
                check=lambda m: m.channel.id == interaction.channel_id and not m.author.bot and m.content.strip() == "جلوس",
            )
            elapsed = round(time.time() - start, 2)
            pts = add_points(interaction.guild.id, msg.author.id, 2)
            await interaction.channel.send(f"جلس {msg.author.mention} في `{elapsed} ثانية` (+2 نقطة) — رصيدك: **`{pts}`**\n{CREDIT_LINE}")
        except asyncio.TimeoutError:
            await interaction.channel.send(f"انتهى الوقت.\n{CREDIT_LINE}")
        finally:
            end_channel_game(interaction.channel_id)

    @app_commands.command(name="حجرة", description="تحدي حجرة ورقة مقص بين لاعبين (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    async def slash_rps(self, interaction: discord.Interaction, اللاعب_الاول: discord.Member, اللاعب_الثاني: discord.Member):
        if not await self._acquire(interaction, "حجرة"):
            return
        try:
            if اللاعب_الاول.id == اللاعب_الثاني.id or اللاعب_الاول.bot or اللاعب_الثاني.bot:
                await interaction.response.send_message(f"اختر عضوين حقيقيين مختلفين.\n{CREDIT_LINE}", ephemeral=True)
                return
            view = RPSView(اللاعب_الاول, اللاعب_الثاني)
            await interaction.response.send_message(
                embed=discord.Embed(
                    title="حجرة ورقة مقص",
                    description=f"{اللاعب_الاول.mention} ضد {اللاعب_الثاني.mention} — اختر خلال 30 ثانية.\n\n{CREDIT_LINE}",
                    color=0x2B2D31,
                ),
                view=view,
            )
            await view.wait()
            c1 = view.choices.get(اللاعب_الاول.id)
            c2 = view.choices.get(اللاعب_الثاني.id)
            if not c1 or not c2:
                await interaction.channel.send(f"انتهى الوقت.\n{CREDIT_LINE}")
                return
            beats = {"حجرة": "مقص", "ورقة": "حجرة", "مقص": "ورقة"}
            if c1 == c2:
                txt = f"تعادل! كلاهما اختار **{c1}**."
            elif beats[c1] == c2:
                pts = add_points(interaction.guild.id, اللاعب_الاول.id, 2)
                txt = f"فاز {اللاعب_الاول.mention} (**{c1}** ضد **{c2}**) — رصيده: **`{pts}`**."
            else:
                pts = add_points(interaction.guild.id, اللاعب_الثاني.id, 2)
                txt = f"فاز {اللاعب_الثاني.mention} (**{c2}** ضد **{c1}**) — رصيده: **`{pts}`**."
            await interaction.channel.send(f"{txt}\n{CREDIT_LINE}")
        finally:
            end_channel_game(interaction.channel_id)

    @app_commands.command(name="نرد", description="رمي النرد وتحدي الرقم المطلوب (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    async def slash_dice(self, interaction: discord.Interaction):
        if not await self._acquire(interaction, "نرد"):
            return
        try:
            target = random.randint(4, 6)
            await interaction.response.send_message(
                embed=discord.Embed(title="النرد", description=f"اكتب **`نرد`** للحصول على رقم **`{target}`** أو أعلى!\n\n{CREDIT_LINE}", color=0x2B2D31)
            )
            msg = await self.bot.wait_for(
                "message",
                timeout=20.0,
                check=lambda m: m.channel.id == interaction.channel_id and not m.author.bot and m.content.strip() == "نرد",
            )
            rolled = random.randint(1, 6)
            if rolled >= target:
                pts = add_points(interaction.guild.id, msg.author.id, 2)
                await interaction.channel.send(f"رمى {msg.author.mention} الرقم **`{rolled}`** وفاز (+2 نقطة) — رصيدك: **`{pts}`**\n{CREDIT_LINE}")
            else:
                await interaction.channel.send(f"رمى {msg.author.mention} الرقم **`{rolled}`** (المطلوب `{target}` أو أعلى).\n{CREDIT_LINE}")
        except asyncio.TimeoutError:
            await interaction.channel.send(f"انتهى الوقت.\n{CREDIT_LINE}")
        finally:
            end_channel_game(interaction.channel_id)

    @app_commands.command(name="عجلة", description="تدوير عجلة الحظ السريعة (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    async def slash_wheel(self, interaction: discord.Interaction):
        if not await self._acquire(interaction, "عجلة"):
            return
        try:
            prizes = ["+3 نقاط", "+1 نقطة", "حظ أوفر", "+2 نقطة"]
            await interaction.response.send_message(
                embed=discord.Embed(title="عجلة الحظ", description=f"تدور العجلة...\n\n{CREDIT_LINE}", color=0x2B2D31)
            )
            await asyncio.sleep(2)
            outcome = random.choice(prizes)
            if "+3 نقاط" in outcome:
                add_points(interaction.guild.id, interaction.user.id, 3)
            elif "+2 نقطة" in outcome:
                add_points(interaction.guild.id, interaction.user.id, 2)
            elif "+1 نقطة" in outcome:
                add_points(interaction.guild.id, interaction.user.id, 1)
            await interaction.channel.send(f"نتيجة {interaction.user.mention}: **`{outcome}`**\n{CREDIT_LINE}")
        finally:
            end_channel_game(interaction.channel_id)

    @app_commands.command(name="غميضة", description="لعبة غميضة وتخمين المكان (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    async def slash_hide(self, interaction: discord.Interaction):
        if not await self._acquire(interaction, "غميضة"):
            return
        try:
            spots = ["خلف الباب", "تحت الطاولة", "في الحديقة", "داخل الخزانة"]
            hidden = random.choice(spots)
            await interaction.response.send_message(
                embed=discord.Embed(title="غميضة", description=f"اختر مكاناً من: `خلف الباب` / `تحت الطاولة` / `في الحديقة` / `داخل الخزانة`\n\n{CREDIT_LINE}", color=0x2B2D31)
            )
            msg = await self.bot.wait_for(
                "message",
                timeout=20.0,
                check=lambda m: m.channel.id == interaction.channel_id and not m.author.bot and m.content.strip() == hidden,
            )
            pts = add_points(interaction.guild.id, msg.author.id, 2)
            await interaction.channel.send(f"وجد {msg.author.mention} المكان الصحيح (**{hidden}**) (+2 نقطة) — رصيدك: **`{pts}`**\n{CREDIT_LINE}")
        except asyncio.TimeoutError:
            await interaction.channel.send(f"انتهى الوقت. المكان كان: **`{hidden}`**\n{CREDIT_LINE}")
        finally:
            end_channel_game(interaction.channel_id)

    @app_commands.command(name="ريبلكا", description="لعبة ريبلكا لمطابقة الصيغ (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    async def slash_replica(self, interaction: discord.Interaction):
        if not await self._acquire(interaction, "ريبلكا"):
            return
        try:
            w = next_unique_word()
            challenges = [
                (f"اكتب كلمة **{w}** محاطة بنجمة مثل: `*{w}*`", f"*{w}*"),
                (f"اكتب كلمة **{w}** معكوسة: `{w[::-1]}`", w[::-1]),
                (f"اكتب كلمة **{w}** بأحرف مفصولة بمسافة: `{' '.join(list(w))}`", " ".join(list(w))),
            ]
            prompt_text, target_replica = random.choice(challenges)
            emb = discord.Embed(title="ريبلكا", description=f"**المطلوب:** {prompt_text}\n\n{CREDIT_LINE}", color=0x2B2D31)
            if os.path.exists(BANNER_REPLICA):
                emb.set_image(url=f"attachment://{BANNER_REPLICA}")
            f = _attach_banner(BANNER_REPLICA)
            if f:
                await interaction.response.send_message(embed=emb, file=f)
            else:
                await interaction.response.send_message(embed=emb)

            msg = await self.bot.wait_for(
                "message",
                timeout=25.0,
                check=lambda m: m.channel.id == interaction.channel_id and not m.author.bot and m.content.strip() == target_replica,
            )
            pts = add_points(interaction.guild.id, msg.author.id, 2)
            await interaction.channel.send(f"مطابقة صحيحة من {msg.author.mention} (+2 نقطة) — رصيدك: **`{pts}`**\n{CREDIT_LINE}")
        except asyncio.TimeoutError:
            await interaction.channel.send(f"انتهى الوقت. المطلوب كان: **`{target_replica}`**\n{CREDIT_LINE}")
        finally:
            end_channel_game(interaction.channel_id)

    @app_commands.command(name="خمن", description="تحدي تخمين رقم أو عملية حسابية (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    async def slash_guess(self, interaction: discord.Interaction):
        if not await self._acquire(interaction, "خمن"):
            return
        try:
            expr, ans = next_unique_math()
            await interaction.response.send_message(
                embed=discord.Embed(title="تخمين الناتج", description=f"ما ناتج **`{expr}`** خلال 20 ثانية؟\n\n{CREDIT_LINE}", color=0x2B2D31)
            )
            msg = await self.bot.wait_for(
                "message",
                timeout=20.0,
                check=lambda m: m.channel.id == interaction.channel_id and not m.author.bot and m.content.strip() == str(ans),
            )
            pts = add_points(interaction.guild.id, msg.author.id, 2)
            await interaction.channel.send(f"إجابة صحيحة من {msg.author.mention} (**{ans}**) (+2 نقطة) — رصيدك: **`{pts}`**\n{CREDIT_LINE}")
        except asyncio.TimeoutError:
            await interaction.channel.send(f"انتهى الوقت. الناتج كان: **`{ans}`**\n{CREDIT_LINE}")
        finally:
            end_channel_game(interaction.channel_id)

    @app_commands.command(name="رسمة", description="تحدي وصف أو رسم فكرة بالرموز (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    async def slash_draw(self, interaction: discord.Interaction):
        if not await self._acquire(interaction, "رسمة"):
            return
        try:
            target = next_unique_word()
            await interaction.response.send_message(
                embed=discord.Embed(title="رسمة", description=f"صف أو ارسم **`{target}`** بالرموز أو الكلمات خلال 25 ثانية!\n\n{CREDIT_LINE}", color=0x2B2D31)
            )
            msg = await self.bot.wait_for(
                "message",
                timeout=25.0,
                check=lambda m: m.channel.id == interaction.channel_id and not m.author.bot and len(m.content.strip()) >= 1,
            )
            pts = add_points(interaction.guild.id, msg.author.id, 1)
            await interaction.channel.send(f"مشاركة مميزة من {msg.author.mention} (+1 نقطة) — رصيدك: **`{pts}`**\n{CREDIT_LINE}")
        except asyncio.TimeoutError:
            await interaction.channel.send(f"انتهى الوقت.\n{CREDIT_LINE}")
        finally:
            end_channel_game(interaction.channel_id)

    @app_commands.command(name="كلمة", description="تحدي كتابة كلمة مطلوبة (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    async def slash_word(self, interaction: discord.Interaction):
        if not await self._acquire(interaction, "كلمة"):
            return
        try:
            target = next_unique_word()
            await interaction.response.send_message(
                embed=discord.Embed(title="كلمة", description=f"أول من يكتب كلمة **`{target}`** يفوز بنقطة!\n\n{CREDIT_LINE}", color=0x2B2D31)
            )
            msg = await self.bot.wait_for(
                "message",
                timeout=20.0,
                check=lambda m: m.channel.id == interaction.channel_id and not m.author.bot and m.content.strip() == target,
            )
            pts = add_points(interaction.guild.id, msg.author.id, 1)
            await interaction.channel.send(f"فاز {msg.author.mention} (**{target}**) — رصيدك: **`{pts}`**\n{CREDIT_LINE}")
        except asyncio.TimeoutError:
            await interaction.channel.send(f"انتهى الوقت. الكلمة كانت: **`{target}`**\n{CREDIT_LINE}")
        finally:
            end_channel_game(interaction.channel_id)

    @app_commands.command(name="قيفاواي", description="إنشاء قيفاواي تفاعلي (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(المدة="مثال: 30s أو 10m أو 2h أو 1d", الفائزون="عدد الفائزين", الجائزة="اسم الجائزة")
    async def slash_giveaway(self, interaction: discord.Interaction, المدة: str, الفائزون: int, الجائزة: str):
        seconds = parse_duration(المدة)
        if not seconds or الفائزون < 1:
            await interaction.response.send_message(f"صيغة المدة غير صحيحة. مثال: `30s` أو `10m` أو `2h`.\n{CREDIT_LINE}", ephemeral=True)
            return

        end_ts = int(time.time()) + seconds
        view = GiveawayView(interaction.user.id, الجائزة.strip(), الفائزون, end_ts)
        f = _attach_banner(BANNER_GIVEAWAY)
        if f:
            await interaction.response.send_message(embed=view.build_embed(), view=view, file=f)
        else:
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
        await interaction.response.send_message(f"تمت إضافة `{العدد}` نقطة إلى {عضو.mention} — رصيده: **`{new_pts}`**\n{CREDIT_LINE}")

    @app_commands.command(name="سحب_نقاط", description="خصم نقاط من عضو معين (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    async def slash_remove_points(self, interaction: discord.Interaction, عضو: discord.Member, العدد: int):
        new_pts = add_points(interaction.guild.id, عضو.id, -abs(العدد))
        await interaction.response.send_message(f"تم خصم `{abs(العدد)}` نقطة من {عضو.mention} — رصيده: **`{new_pts}`**\n{CREDIT_LINE}")

    @app_commands.command(name="تصفير_نقاط", description="تصفير جميع نقاط السيرفر (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    async def slash_reset_points(self, interaction: discord.Interaction):
        reset_guild_points(interaction.guild.id)
        await interaction.response.send_message(f"تم تصفير جميع نقاط السيرفر بنجاح.\n{CREDIT_LINE}")


async def setup(bot: commands.Bot):
    await bot.add_cog(AdminEventsCog(bot))
