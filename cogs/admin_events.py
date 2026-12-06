import asyncio
import random
import re
import time
import discord
from discord import app_commands
from discord.ext import commands
from database import (
    CREDIT_LINE,
    add_points,
    end_channel_game,
    is_channel_busy_or_cooldown,
    reset_guild_points,
    start_channel_game,
)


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
            title="عجلة الروليت — فترة التسجيل",
            description=(
                f"اضغط **دخول العجلة** للمشاركة خلال 30 ثانية.\n"
                f"**المسؤول:** <@{self.host_id}>\n"
                f"**العدد:** `{len(self.players)}`\n\n{names}\n\n{CREDIT_LINE}"
            ),
            color=0x2B2D31,
        )

    @discord.ui.button(label="دخول العجلة", style=discord.ButtonStyle.secondary)
    async def join_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.started:
            await interaction.response.send_message(f"بدأت اللعبة بالفعل.\n{CREDIT_LINE}", ephemeral=True)
            return
        if interaction.user in self.players:
            await interaction.response.send_message(f"أنت مسجل مسبقاً.\n{CREDIT_LINE}", ephemeral=True)
            return
        self.players.append(interaction.user)
        await interaction.response.edit_message(embed=self.build_embed(), view=self)
        await interaction.followup.send(f"تم تسجيل دخولك.\n{CREDIT_LINE}", ephemeral=True)


class WheelEliminateView(discord.ui.View):
    def __init__(self, spinner: discord.Member, targets: list[discord.Member]):
        super().__init__(timeout=20)
        self.spinner = spinner
        self.chosen_target: discord.Member | None = None

        options = [
            discord.SelectOption(label=m.display_name[:80], value=str(m.id))
            for m in targets[:25]
        ]
        self.select_menu = discord.ui.Select(placeholder="اختر اللاعب الذي تريد إقصاءه...", options=options)
        self.select_menu.callback = self.on_select
        self.add_item(self.select_menu)

    async def on_select(self, interaction: discord.Interaction):
        if interaction.user.id != self.spinner.id:
            await interaction.response.send_message(
                f"فقط {self.spinner.mention} هو من وقع عليه الاختيار هذه الجولة.\n{CREDIT_LINE}",
                ephemeral=True,
            )
            return
        picked_id = int(self.select_menu.values[0])
        self.chosen_target = discord.utils.get(interaction.guild.members, id=picked_id)
        for child in self.children:
            child.disabled = True
        await interaction.response.edit_message(view=self)
        self.stop()


class XOView(discord.ui.View):
    def __init__(self, p1: discord.Member, p2: discord.Member):
        super().__init__(timeout=90)
        self.players = [p1, p2]
        self.marks = {p1.id: "X", p2.id: "O"}
        self.turn_idx = 0
        self.board = [" "] * 9
        self.winner: discord.Member | str | None = None
        self._rebuild_buttons()

    def _rebuild_buttons(self):
        self.clear_items()
        for i in range(9):
            val = self.board[i]
            lbl = val if val != " " else "·"
            btn = discord.ui.Button(label=lbl, style=discord.ButtonStyle.secondary, row=i // 3)
            if val != " " or self.winner is not None:
                btn.disabled = True
            btn.callback = self._make_cell_cb(i)
            self.add_item(btn)

    def _check_win(self) -> str | None:
        wins = [
            (0, 1, 2), (3, 4, 5), (6, 7, 8),
            (0, 3, 6), (1, 4, 7), (2, 5, 8),
            (0, 4, 8), (2, 4, 6),
        ]
        for a, b, c in wins:
            if self.board[a] != " " and self.board[a] == self.board[b] == self.board[c]:
                return self.board[a]
        if " " not in self.board:
            return "DRAW"
        return None

    def _make_cell_cb(self, idx: int):
        async def cb(interaction: discord.Interaction):
            current_player = self.players[self.turn_idx]
            if interaction.user.id != current_player.id:
                await interaction.response.send_message(f"ليس دورك الآن، الدور على {current_player.mention}.\n{CREDIT_LINE}", ephemeral=True)
                return

            mark = self.marks[current_player.id]
            self.board[idx] = mark
            res = self._check_win()

            if res == "DRAW":
                self.winner = "DRAW"
            elif res in ("X", "O"):
                self.winner = current_player
                add_points(interaction.guild.id, current_player.id, 2)
            else:
                self.turn_idx = 1 - self.turn_idx

            self._rebuild_buttons()
            await interaction.response.edit_message(embed=self.build_embed(), view=self)
            if self.winner is not None:
                self.stop()

        return cb

    def build_embed(self) -> discord.Embed:
        if self.winner == "DRAW":
            status = "**انتهت المباراة بالتعادل**"
        elif isinstance(self.winner, discord.Member):
            status = f"**الفائز:** {self.winner.mention} (+2 نقطة)"
        else:
            curr = self.players[self.turn_idx]
            status = f"**الدور على:** {curr.mention} (`{self.marks[curr.id]}`)"

        return discord.Embed(
            title="لعبة XO",
            description=f"{self.players[0].mention} (`X`) ضد {self.players[1].mention} (`O`)\n{status}\n\n{CREDIT_LINE}",
            color=0x2B2D31,
        )


class RPSView(discord.ui.View):
    def __init__(self, p1: discord.Member, p2: discord.Member):
        super().__init__(timeout=30)
        self.p1 = p1
        self.p2 = p2
        self.choices: dict[int, str] = {}

    async def _record(self, interaction: discord.Interaction, pick: str):
        if interaction.user.id not in (self.p1.id, self.p2.id):
            await interaction.response.send_message(f"هذه الجولة بين {self.p1.mention} و {self.p2.mention} فقط.\n{CREDIT_LINE}", ephemeral=True)
            return
        self.choices[interaction.user.id] = pick
        await interaction.response.send_message(f"تم تسجيل اختيارك سراً.\n{CREDIT_LINE}", ephemeral=True)
        if len(self.choices) == 2:
            for c in self.children:
                c.disabled = True
            await interaction.message.edit(view=self)
            self.stop()

    @discord.ui.button(label="حجرة", style=discord.ButtonStyle.secondary)
    async def rock(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._record(interaction, "حجرة")

    @discord.ui.button(label="ورقة", style=discord.ButtonStyle.secondary)
    async def paper(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._record(interaction, "ورقة")

    @discord.ui.button(label="مقص", style=discord.ButtonStyle.secondary)
    async def scissors(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._record(interaction, "مقص")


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
                f"الأدوار تشمل: **مافيا**، **محقق**، **دكتور**، و**مواطن**.\n"
                f"اضغط **انضمام للعبة** خلال 40 ثانية.\n\n"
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


class DoctorProtectView(discord.ui.View):
    def __init__(self, doctor: discord.Member, alive_players: list[discord.Member]):
        super().__init__(timeout=18)
        self.doctor = doctor
        self.protected_id: int | None = None

        options = [discord.SelectOption(label=m.display_name[:80], value=str(m.id)) for m in alive_players[:25]]
        self.select = discord.ui.Select(placeholder="اختر لاعباً لحمايته هذه الليلة...", options=options)
        self.select.callback = self.pick_protect
        self.add_item(self.select)

    async def pick_protect(self, interaction: discord.Interaction):
        if interaction.user.id != self.doctor.id:
            await interaction.response.send_message("هذه القائمة خاصة بالدكتور فقط.", ephemeral=True)
            return
        self.protected_id = int(self.select.values[0])
        for child in self.children:
            child.disabled = True
        await interaction.response.edit_message(content="تم تسجيل اختيار الحماية لهذه الليلة.", view=self)
        self.stop()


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

    async def _acquire_slot(self, interaction: discord.Interaction, game_label: str) -> bool:
        blocked, reason = is_channel_busy_or_cooldown(interaction.channel_id, cooldown_seconds=10.0)
        if blocked:
            await interaction.response.send_message(f"{reason}\n{CREDIT_LINE}", ephemeral=True)
            return False
        start_channel_game(interaction.channel_id, game_label)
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
        embed = discord.Embed(title="قائمة الألعاب والفعاليات", description=desc, color=0x1E1F22)
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="روليت", description="بدء عجلة الروليت التفاعلية (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    async def slash_roulette(self, interaction: discord.Interaction):
        if not await self._acquire_slot(interaction, "روليت"):
            return
        try:
            lobby = RouletteLobbyView(interaction.user.id)
            await interaction.response.send_message(embed=lobby.build_embed(), view=lobby)
            msg = await interaction.original_response()
            await asyncio.sleep(30)
            lobby.started = True
            for c in lobby.children:
                c.disabled = True
            await msg.edit(embed=lobby.build_embed(), view=lobby)

            players = list(lobby.players)
            if len(players) < 2:
                await interaction.channel.send(f"تم إلغاء الروليت (مطلوب عضوان على الأقل).\n{CREDIT_LINE}")
                return

            round_num = 1
            while len(players) > 1:
                wheel_msg = await interaction.channel.send(
                    embed=discord.Embed(title=f"عجلة الحظ — الجولة {round_num}", description=f"تدور العجلة...\n\n{CREDIT_LINE}", color=0x2B2D31)
                )
                await asyncio.sleep(2.5)
                spinner = random.choice(players)
                others = [p for p in players if p.id != spinner.id]
                elim_view = WheelEliminateView(spinner, others)
                await wheel_msg.edit(
                    embed=discord.Embed(
                        title=f"توقف السهم على {spinner.display_name}",
                        description=f"وقع الاختيار على {spinner.mention} لاختيار ضحية خلال 20 ثانية.\n\n{CREDIT_LINE}",
                        color=0x1E1F22,
                    ),
                    view=elim_view,
                )
                await elim_view.wait()
                victim = elim_view.chosen_target or random.choice(others)
                players = [p for p in players if p.id != victim.id]
                await interaction.channel.send(f"تم إقصاء {victim.mention} — المتبقون: **`{len(players)}`**\n{CREDIT_LINE}")
                round_num += 1
                await asyncio.sleep(1.5)

            winner = players[0]
            pts = add_points(interaction.guild.id, winner.id, 3)
            await interaction.channel.send(f"الفائز بالروليت هو {winner.mention} (+3 نقاط) — رصيده: `{pts}`\n{CREDIT_LINE}")
        finally:
            end_channel_game(interaction.channel_id)

    @app_commands.command(name="xo", description="بدء مباراة XO بين لاعبين (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    async def slash_xo(self, interaction: discord.Interaction, اللاعب_الاول: discord.Member, اللاعب_الثاني: discord.Member):
        if not await self._acquire_slot(interaction, "xo"):
            return
        try:
            if اللاعب_الاول.id == اللاعب_الثاني.id or اللاعب_الاول.bot or اللاعب_الثاني.bot:
                await interaction.response.send_message(f"اختر عضوين حقيقيين مختلفين.\n{CREDIT_LINE}", ephemeral=True)
                return
            view = XOView(اللاعب_الاول, اللاعب_الثاني)
            await interaction.response.send_message(embed=view.build_embed(), view=view)
            msg = await interaction.original_response()
            await view.wait()
            for c in view.children:
                c.disabled = True
            await msg.edit(embed=view.build_embed(), view=view)
        finally:
            end_channel_game(interaction.channel_id)

    @app_commands.command(name="hotxo", description="جولة XO سريعة خاطفة بين لاعبين (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    async def slash_hotxo(self, interaction: discord.Interaction, اللاعب_الاول: discord.Member, اللاعب_الثاني: discord.Member):
        if not await self._acquire_slot(interaction, "hotxo"):
            return
        try:
            if اللاعب_الاول.id == اللاعب_الثاني.id or اللاعب_الاول.bot or اللاعب_الثاني.bot:
                await interaction.response.send_message(f"اختر عضوين حقيقيين مختلفين.\n{CREDIT_LINE}", ephemeral=True)
                return
            view = XOView(اللاعب_الاول, اللاعب_الثاني)
            view.timeout = 35
            await interaction.response.send_message(embed=view.build_embed(), view=view)
            msg = await interaction.original_response()
            await view.wait()
            for c in view.children:
                c.disabled = True
            await msg.edit(embed=view.build_embed(), view=view)
        finally:
            end_channel_game(interaction.channel_id)

    @app_commands.command(name="مافيا", description="بدء لعبة المافيا مع دكتور (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    async def slash_mafia(self, interaction: discord.Interaction):
        if not await self._acquire_slot(interaction, "مافيا"):
            return
        try:
            lobby = MafiaLobbyView(interaction.user.id)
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
            doctor_member: discord.Member | None = None

            for idx, member in enumerate(shuffled):
                if idx < mafia_count:
                    roles[member.id] = "مافيا"
                elif idx == mafia_count:
                    roles[member.id] = "محقق"
                elif idx == mafia_count + 1:
                    roles[member.id] = "دكتور"
                    doctor_member = member
                else:
                    roles[member.id] = "مواطن"

                try:
                    await member.send(f"دورك في لعبة المافيا هو: **{roles[member.id]}**\n{CREDIT_LINE}")
                except Exception:
                    pass

            await interaction.channel.send(f"تم توزيع الأدوار سراً على **{len(alive)}** لاعبين. تبدأ اللعبة!\n{CREDIT_LINE}")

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

                await interaction.channel.send(f"**الجولة {round_num} — الليل:** 18 ثانية للتحرك الليلي وحماية الدكتور.\n{CREDIT_LINE}")

                protected_id: int | None = None
                if doctor_member and any(p.id == doctor_member.id for p in alive):
                    try:
                        doc_view = DoctorProtectView(doctor_member, alive)
                        doc_msg = await doctor_member.send(f"اختر لاعباً لحمايته هذه الليلة:\n{CREDIT_LINE}", view=doc_view)
                        await doc_view.wait()
                        protected_id = doc_view.protected_id
                        try:
                            await doc_msg.edit(view=doc_view)
                        except Exception:
                            pass
                    except Exception:
                        pass

                await asyncio.sleep(18)
                victim = random.choice(town_alive)
                if protected_id == victim.id:
                    await interaction.channel.send(f"أصبح الصباح ونجا {victim.mention} بفضل **الدكتور**!\n{CREDIT_LINE}")
                else:
                    alive = [m for m in alive if m.id != victim.id]
                    await interaction.channel.send(f"أصبح الصباح وخرج {victim.mention} من اللعبة.\n{CREDIT_LINE}")

                mafia_alive = [m for m in alive if roles.get(m.id) == "مافيا"]
                town_alive = [m for m in alive if roles.get(m.id) != "مافيا"]
                if not mafia_alive or len(mafia_alive) >= len(town_alive) or len(alive) <= 2:
                    continue

                await interaction.channel.send(f"**وقت التصويت (20 ثانية):** اكتب اسم أو منشن من تشكّون أنه المافيا.\n{CREDIT_LINE}")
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
                        await interaction.channel.send(f"تم استبعاد {accused.mention} بالتصويت — دوره كان: **{roles.get(accused.id)}**\n{CREDIT_LINE}")
                else:
                    await interaction.channel.send(f"لم يُحسم التصويت هذه الجولة.\n{CREDIT_LINE}")

                round_num += 1
        finally:
            end_channel_game(interaction.channel_id)

    @app_commands.command(name="كراسي", description="بدء لعبة الكراسي السريعة (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    async def slash_chairs(self, interaction: discord.Interaction):
        if not await self._acquire_slot(interaction, "كراسي"):
            return
        try:
            embed = discord.Embed(title="لعبة الكراسي", description=f"اكتب **`جلوس`** بأسرع وقت للفوز بنقطتين!\n\n{CREDIT_LINE}", color=0x2B2D31)
            await interaction.response.send_message(embed=embed)
            start = time.time()
            msg = await self.bot.wait_for(
                "message",
                timeout=20.0,
                check=lambda m: m.channel.id == interaction.channel_id and not m.author.bot and m.content.strip() == "جلوس",
            )
            elapsed = round(time.time() - start, 2)
            pts = add_points(interaction.guild.id, msg.author.id, 2)
            await interaction.channel.send(f"جلس {msg.author.mention} أولاً في `{elapsed} ثانية` (+2 نقطة) — رصيدك: `{pts}`\n{CREDIT_LINE}")
        except asyncio.TimeoutError:
            await interaction.channel.send(f"انتهى الوقت ولم يجلس أحد.\n{CREDIT_LINE}")
        finally:
            end_channel_game(interaction.channel_id)

    @app_commands.command(name="حجرة", description="بدء تحدي حجرة ورقة مقص بين لاعبين (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    async def slash_rps(self, interaction: discord.Interaction, اللاعب_الاول: discord.Member, اللاعب_الثاني: discord.Member):
        if not await self._acquire_slot(interaction, "حجرة"):
            return
        try:
            if اللاعب_الاول.id == اللاعب_الثاني.id or اللاعب_الاول.bot or اللاعب_الثاني.bot:
                await interaction.response.send_message(f"اختر عضوين حقيقيين مختلفين.\n{CREDIT_LINE}", ephemeral=True)
                return
            view = RPSView(اللاعب_الاول, اللاعب_الثاني)
            await interaction.response.send_message(
                embed=discord.Embed(
                    title="حجرة ورقة مقص",
                    description=f"{اللاعب_الاول.mention} ضد {اللاعب_الثاني.mention} — اختر من الأزرار خلال 30 ثانية.\n\n{CREDIT_LINE}",
                    color=0x2B2D31,
                ),
                view=view,
            )
            await view.wait()
            c1 = view.choices.get(اللاعب_الاول.id)
            c2 = view.choices.get(اللاعب_الثاني.id)
            if not c1 or not c2:
                await interaction.channel.send(f"انتهى الوقت قبل اكتمال الاختيارات.\n{CREDIT_LINE}")
                return
            beats = {"حجرة": "مقص", "ورقة": "حجرة", "مقص": "ورقة"}
            if c1 == c2:
                res_txt = f"تعادل! كلاهما اختار **{c1}**."
            elif beats[c1] == c2:
                pts = add_points(interaction.guild.id, اللاعب_الاول.id, 2)
                res_txt = f"فاز {اللاعب_الاول.mention} (**{c1}** ضد **{c2}**) — رصيده: `{pts}`."
            else:
                pts = add_points(interaction.guild.id, اللاعب_الثاني.id, 2)
                res_txt = f"فاز {اللاعب_الثاني.mention} (**{c2}** ضد **{c1}**) — رصيده: `{pts}`."
            await interaction.channel.send(f"{res_txt}\n{CREDIT_LINE}")
        finally:
            end_channel_game(interaction.channel_id)

    @app_commands.command(name="نرد", description="رمي النرد وتحدي أعلى رقم (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    async def slash_dice(self, interaction: discord.Interaction):
        if not await self._acquire_slot(interaction, "نرد"):
            return
        try:
            target_roll = random.randint(4, 6)
            await interaction.response.send_message(
                embed=discord.Embed(
                    title="تحدي النرد",
                    description=f"اكتب **`نرد`** خلال 20 ثانية لمحاولة الحصول على رقم **`{target_roll}`** أو أعلى!\n\n{CREDIT_LINE}",
                    color=0x2B2D31,
                )
            )
            msg = await self.bot.wait_for(
                "message",
                timeout=20.0,
                check=lambda m: m.channel.id == interaction.channel_id and not m.author.bot and m.content.strip() == "نرد",
            )
            rolled = random.randint(1, 6)
            if rolled >= target_roll:
                pts = add_points(interaction.guild.id, msg.author.id, 2)
                await interaction.channel.send(f"رمى {msg.author.mention} الرقم **`{rolled}`** وفاز (+2 نقطة) — رصيدك: `{pts}`\n{CREDIT_LINE}")
            else:
                await interaction.channel.send(f"رمى {msg.author.mention} الرقم **`{rolled}`** (المطلوب كان `{target_roll}` أو أعلى).\n{CREDIT_LINE}")
        except asyncio.TimeoutError:
            await interaction.channel.send(f"انتهى الوقت ولم يشارك أحد.\n{CREDIT_LINE}")
        finally:
            end_channel_game(interaction.channel_id)

    @app_commands.command(name="عجلة", description="تدوير عجلة الحظ السريعة (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    async def slash_wheel(self, interaction: discord.Interaction):
        if not await self._acquire_slot(interaction, "عجلة"):
            return
        try:
            prizes = ["+3 نقاط", "+1 نقطة", "حظ أوفر", "+2 نقطة", "جولة إضافية"]
            await interaction.response.send_message(
                embed=discord.Embed(title="عجلة الحظ", description=f"تدور العجلة الآن...\n\n{CREDIT_LINE}", color=0x2B2D31)
            )
            await asyncio.sleep(2)
            outcome = random.choice(prizes)
            if "+3 نقاط" in outcome:
                add_points(interaction.guild.id, interaction.user.id, 3)
            elif "+2 نقطة" in outcome:
                add_points(interaction.guild.id, interaction.user.id, 2)
            elif "+1 نقطة" in outcome:
                add_points(interaction.guild.id, interaction.user.id, 1)
            await interaction.channel.send(f"نتيجة العجلة لـ {interaction.user.mention}: **`{outcome}`**\n{CREDIT_LINE}")
        finally:
            end_channel_game(interaction.channel_id)

    @app_commands.command(name="غميضة", description="لعبة غميضة وتخمين المخبأ (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    async def slash_hide(self, interaction: discord.Interaction):
        if not await self._acquire_slot(interaction, "غميضة"):
            return
        try:
            spots = ["خلف الباب", "تحت الطاولة", "في الحديقة", "داخل الخزانة"]
            hidden_spot = random.choice(spots)
            await interaction.response.send_message(
                embed=discord.Embed(
                    title="لعبة غميضة",
                    description=f"خمن المكان الصحيح من بين: `خلف الباب` / `تحت الطاولة` / `في الحديقة` / `داخل الخزانة`\n\n{CREDIT_LINE}",
                    color=0x2B2D31,
                )
            )
            msg = await self.bot.wait_for(
                "message",
                timeout=20.0,
                check=lambda m: m.channel.id == interaction.channel_id and not m.author.bot and m.content.strip() == hidden_spot,
            )
            pts = add_points(interaction.guild.id, msg.author.id, 2)
            await interaction.channel.send(f"وجد {msg.author.mention} المكان الصحيح (**{hidden_spot}**) (+2 نقطة) — رصيدك: `{pts}`\n{CREDIT_LINE}")
        except asyncio.TimeoutError:
            await interaction.channel.send(f"انتهى الوقت. المكان كان: **{hidden_spot}**\n{CREDIT_LINE}")
        finally:
            end_channel_game(interaction.channel_id)

    @app_commands.command(name="ريبلكا", description="لعبة ريبلكا لمطابقة الصيغ (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    async def slash_replica(self, interaction: discord.Interaction):
        if not await self._acquire_slot(interaction, "ريبلكا"):
            return
        try:
            challenges = [
                ("اكتب كلمة **تحدي** محاطة بنجمة مثل: `*تحدي*`", "*تحدي*"),
                ("اكتب كلمة **نصر** بأحرف مفصولة بمسافة: `ن ص ر`", "ن ص ر"),
                ("اكتب الرمز **`#WIN#`** بالضبط", "#WIN#"),
            ]
            prompt_text, target_replica = random.choice(challenges)
            await interaction.response.send_message(
                embed=discord.Embed(title="لعبة ريبلكا", description=f"**المطلوب:** {prompt_text}\n\n{CREDIT_LINE}", color=0x2B2D31)
            )
            msg = await self.bot.wait_for(
                "message",
                timeout=25.0,
                check=lambda m: m.channel.id == interaction.channel_id and not m.author.bot and m.content.strip() == target_replica,
            )
            pts = add_points(interaction.guild.id, msg.author.id, 2)
            await interaction.channel.send(f"مطابقة صحيحة من {msg.author.mention} (+2 نقطة) — رصيدك: `{pts}`\n{CREDIT_LINE}")
        except asyncio.TimeoutError:
            await interaction.channel.send(f"انتهى الوقت. المطلوب كان: `{target_replica}`\n{CREDIT_LINE}")
        finally:
            end_channel_game(interaction.channel_id)

    @app_commands.command(name="خمن", description="تحدي تخمين جماعي (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    async def slash_guess(self, interaction: discord.Interaction):
        if not await self._acquire_slot(interaction, "خمن"):
            return
        try:
            secret_num = random.randint(1, 10)
            await interaction.response.send_message(
                embed=discord.Embed(title="تخمين الرقم", description=f"خمن رقماً من **1** إلى **10** خلال 20 ثانية!\n\n{CREDIT_LINE}", color=0x2B2D31)
            )
            msg = await self.bot.wait_for(
                "message",
                timeout=20.0,
                check=lambda m: m.channel.id == interaction.channel_id and not m.author.bot and m.content.strip() == str(secret_num),
            )
            pts = add_points(interaction.guild.id, msg.author.id, 2)
            await interaction.channel.send(f"تخمين صحيح من {msg.author.mention} (`{secret_num}`) (+2 نقطة) — رصيدك: `{pts}`\n{CREDIT_LINE}")
        except asyncio.TimeoutError:
            await interaction.channel.send(f"انتهى الوقت. الرقم كان: `{secret_num}`\n{CREDIT_LINE}")
        finally:
            end_channel_game(interaction.channel_id)

    @app_commands.command(name="رسمة", description="تحدي وصف/رسم فكرة (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    async def slash_draw(self, interaction: discord.Interaction):
        if not await self._acquire_slot(interaction, "رسمة"):
            return
        try:
            target_item = random.choice(["صاروخ", "قصر", "سيف", "تاج"])
            await interaction.response.send_message(
                embed=discord.Embed(
                    title="لعبة رسمة",
                    description=f"ارسم/صف **`{target_item}`** باستخدام الرموز أو الكلمات خلال 25 ثانية!\n\n{CREDIT_LINE}",
                    color=0x2B2D31,
                )
            )
            msg = await self.bot.wait_for(
                "message",
                timeout=25.0,
                check=lambda m: m.channel.id == interaction.channel_id and not m.author.bot and len(m.content.strip()) >= 1,
            )
            pts = add_points(interaction.guild.id, msg.author.id, 1)
            await interaction.channel.send(f"مشاركة مميزة من {msg.author.mention} (+1 نقطة) — رصيدك: `{pts}`\n{CREDIT_LINE}")
        except asyncio.TimeoutError:
            await interaction.channel.send(f"انتهى الوقت.\n{CREDIT_LINE}")
        finally:
            end_channel_game(interaction.channel_id)

    @app_commands.command(name="كلمة", description="تحدي كتابة كلمة مطابقة للمواصفات (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    async def slash_word(self, interaction: discord.Interaction):
        if not await self._acquire_slot(interaction, "كلمة"):
            return
        try:
            target_word = random.choice(["بطوله", "اسطوره", "انتصار", "سيطره"])
            await interaction.response.send_message(
                embed=discord.Embed(title="لعبة كلمة", description=f"أول من يكتب كلمة **`{target_word}`** يفوز بنقطة!\n\n{CREDIT_LINE}", color=0x2B2D31)
            )
            msg = await self.bot.wait_for(
                "message",
                timeout=20.0,
                check=lambda m: m.channel.id == interaction.channel_id and not m.author.bot and m.content.strip() == target_word,
            )
            pts = add_points(interaction.guild.id, msg.author.id, 1)
            await interaction.channel.send(f"فاز {msg.author.mention} (`{target_word}`) — رصيدك: `{pts}`\n{CREDIT_LINE}")
        except asyncio.TimeoutError:
            await interaction.channel.send(f"انتهى الوقت. الكلمة كانت: `{target_word}`\n{CREDIT_LINE}")
        finally:
            end_channel_game(interaction.channel_id)

    @app_commands.command(name="قيفاواي", description="إنشاء قيفاواي جديد (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    @app_commands.describe(المدة="مثال: 30s أو 10m أو 2h أو 1d", الفائزون="عدد الفائزين", الجائزة="اسم الجائزة")
    async def slash_giveaway(self, interaction: discord.Interaction, المدة: str, الفائزون: int, الجائزة: str):
        seconds = parse_duration(المدة)
        if not seconds or الفائزون < 1:
            await interaction.response.send_message(f"صيغة المدة غير صحيحة. مثال: `30s` أو `10m` أو `2h`.\n{CREDIT_LINE}", ephemeral=True)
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
        await interaction.response.send_message(f"تمت إضافة `{العدد}` نقطة إلى {عضو.mention} — رصيده: `{new_pts}`\n{CREDIT_LINE}")

    @app_commands.command(name="سحب_نقاط", description="خصم نقاط من عضو معين (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    async def slash_remove_points(self, interaction: discord.Interaction, عضو: discord.Member, العدد: int):
        new_pts = add_points(interaction.guild.id, عضو.id, -abs(العدد))
        await interaction.response.send_message(f"تم خصم `{abs(العدد)}` نقطة من {عضو.mention} — رصيده: `{new_pts}`\n{CREDIT_LINE}")

    @app_commands.command(name="تصفير_نقاط", description="تصفير جميع نقاط السيرفر (للأدمن ستريتر فقط)")
    @app_commands.default_permissions(administrator=True)
    async def slash_reset_points(self, interaction: discord.Interaction):
        reset_guild_points(interaction.guild.id)
        await interaction.response.send_message(f"تم تصفير جميع نقاط السيرفر بنجاح.\n{CREDIT_LINE}")


async def setup(bot: commands.Bot):
    await bot.add_cog(AdminEventsCog(bot))
