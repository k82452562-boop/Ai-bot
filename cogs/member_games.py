import asyncio
import random
import time
import discord
from discord.ext import commands
from database import (
    CREDIT_LINE,
    add_points,
    end_channel_game,
    is_channel_busy_or_cooldown,
    start_channel_game,
)

WORDS = [
    "استراتيجيه", "دسكورد", "فعاليات", "تحدي", "بطوله", "اسرع", "برمجه",
    "الرياض", "مغامره", "قيفاواي", "انتصار", "منافسه", "تفاعل", "سيطره",
    "تكتيك", "محترف", "مستوى", "سيرفر", "انجاز", "تركيز", "سرعه", "قنبله",
    "ريبلكا", "مافيا", "روليت", "فيزبو", "اسطوره", "ميدان"
]

GUESS_BANK = [
    ("شخص يجمع المعلومات ويحلل القضايا في السر", "محقق"),
    ("ظاهرة طبيعية تصاحب العواصف وتضيء السماء لثوانٍ", "برق"),
    ("مكان تُحفظ فيه البيانات والملفات على الإنترنت", "خادم"),
    ("أداة تستخدم لقياس الوقت بدقة متناهية", "ساعه"),
    ("كوكب يتميز بحلقاته الواضحة في المجموعة الشمسية", "زحل"),
    ("لعبة جماعية يختبئ فيها الأشرار بين المواطنين", "مافيا"),
    ("سحب عشوائي لتوزيع الجوائز على الأعضاء", "قيفاواي"),
]

FLAGS_BANK = [
    ("🇸🇦", "السعودية"),
    ("🇦🇪", "الامارات"),
    ("🇰🇼", "الكويت"),
    ("🇶🇦", "قطر"),
    ("🇧🇭", "البحرين"),
    ("🇴🇲", "عمان"),
    ("🇪🇬", "مصر"),
    ("🇯🇴", "الاردن"),
    ("🇯🇵", "اليابان"),
    ("🇧🇷", "البرازيل"),
    ("🇩🇪", "المانيا"),
    ("🇫🇷", "فرنسا"),
]

EMOJI_PUZZLES = [
    ("👑 🦁", "ملك الغابة"),
    ("🔥 🧊", "نار وثلج"),
    ("⚽ 🏆", "كاس العالم"),
    ("🕵️ 🔍", "محقق"),
    ("🚀 🌙", "رحلة القمر"),
    ("⚡ ⛈️", "عاصفة رعدية"),
]

COLORS_BANK = [
    ("⬛", "اسود"),
    ("⬜", "ابيض"),
    ("🟥", "احمر"),
    ("🟦", "ازرق"),
    ("🟩", "اخضر"),
    ("🟨", "اصفر"),
    ("🟧", "برتقالي"),
    ("🟪", "بنفسجي"),
]

FIX_WORDS_BANK = [
    ("دسكوردد", "دسكورد"),
    ("الريااض", "الرياض"),
    ("مغاامره", "مغامره"),
    ("برمججه", "برمجه"),
    ("انتصاار", "انتصار"),
]

REVEAL_BANK = [
    ("جهاز محمول نستخدمه يومياً للاتصال والتطبيقات", "جوال"),
    ("فصل من فصول السنة يشتد فيه البرد وتسقط الأمطار", "الشتاء"),
    ("لغة برمجة مشهورة تُستخدم كثيراً في بوتات دسكورد", "بايثون"),
]


class ButtonTargetView(discord.ui.View):
    def __init__(self, target_label: str):
        super().__init__(timeout=20)
        self.target_label = target_label
        self.winner: discord.Member | None = None
        self.start_time = time.time()

        pool = ["اضغط هنا", "فخ", "ليس هذا", "انتبه", "تخطي"]
        random.shuffle(pool)
        pool[random.randint(0, len(pool) - 1)] = target_label

        for idx, lbl in enumerate(pool):
            btn = discord.ui.Button(
                label=lbl,
                style=discord.ButtonStyle.secondary,
                custom_id=f"solo_btn_{idx}_{lbl}",
            )
            btn.callback = self.make_cb(lbl)
            self.add_item(btn)

    def make_cb(self, chosen: str):
        async def cb(interaction: discord.Interaction):
            if self.winner is not None:
                await interaction.response.send_message(f"انتهت الجولة.\n{CREDIT_LINE}", ephemeral=True)
                return
            if chosen != self.target_label:
                await interaction.response.send_message(f"زر خاطئ، ابحث عن **{self.target_label}**.\n{CREDIT_LINE}", ephemeral=True)
                return

            self.winner = interaction.user
            elapsed = round(time.time() - self.start_time, 2)
            pts = add_points(interaction.guild.id, interaction.user.id, 1)

            for child in self.children:
                child.disabled = True

            embed = discord.Embed(
                title="فائز تحدي الزر",
                description=(
                    f"**الفائز:** {interaction.user.mention}\n"
                    f"**السرعة:** `{elapsed} ثانية`\n"
                    f"**رصيدك:** `{pts}`\n\n{CREDIT_LINE}"
                ),
                color=0x2B2D31,
            )
            await interaction.response.edit_message(embed=embed, view=self)
            self.stop()

        return cb


class MemberGamesCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def _acquire_slot(self, ctx, game_label: str) -> bool:
        blocked, reason = is_channel_busy_or_cooldown(ctx.channel.id, cooldown_seconds=10.0)
        if blocked:
            await ctx.send(f"{reason}\n{CREDIT_LINE}")
            return False
        start_channel_game(ctx.channel.id, game_label)
        return True

    @commands.command(name="زر", aliases=["btn"])
    async def btn_cmd(self, ctx):
        if not await self._acquire_slot(ctx, "زر"):
            return
        try:
            target = "الهدف"
            view = ButtonTargetView(target)
            embed = discord.Embed(
                title="لعبة الزر",
                description=f"اضغط على الزر **`{target}`** بأسرع وقت!\n\n{CREDIT_LINE}",
                color=0x1E1F22,
            )
            msg = await ctx.send(embed=embed, view=view)
            await view.wait()
            if view.winner is None:
                for child in view.children:
                    child.disabled = True
                await msg.edit(content=f"انتهى الوقت ولم يضغط أحد على الزر الصحيح.\n{CREDIT_LINE}", view=view)
        finally:
            end_channel_game(ctx.channel.id)

    @commands.command(name="اسرع", aliases=["fast"])
    async def fast_cmd(self, ctx):
        if not await self._acquire_slot(ctx, "اسرع"):
            return
        try:
            word = random.choice(WORDS)
            hidden_copy = "\u200b".join(word)

            embed = discord.Embed(
                title="فعالية أسرع كتابة",
                description=f"أول من يكتب الكلمة التالية بشكل صحيح يفوز بنقطة:\n\n**`{hidden_copy}`**\n\n{CREDIT_LINE}",
                color=0x1E1F22,
            )
            await ctx.send(embed=embed)
            start = time.time()

            def check(m: discord.Message):
                return m.channel.id == ctx.channel.id and not m.author.bot and m.content.strip() == word

            try:
                msg = await self.bot.wait_for("message", timeout=20.0, check=check)
                elapsed = round(time.time() - start, 2)
                pts = add_points(ctx.guild.id, msg.author.id, 1)
                await ctx.send(f"فاز {msg.author.mention} في `{elapsed} ثانية` — نقاطك: `{pts}`\n{CREDIT_LINE}")
            except asyncio.TimeoutError:
                await ctx.send(f"انتهى الوقت. الكلمة الصحيحة: `{word}`\n{CREDIT_LINE}")
        finally:
            end_channel_game(ctx.channel.id)

    @commands.command(name="فكك", aliases=["split"])
    async def split_cmd(self, ctx):
        if not await self._acquire_slot(ctx, "فكك"):
            return
        try:
            word = random.choice(WORDS)
            expected = " ".join(list(word))

            embed = discord.Embed(
                title="فعالية التفكيك",
                description=f"فكك الكلمة التالية بوضع مسافة بين كل حرف:\n\n**`{word}`**\n\n{CREDIT_LINE}",
                color=0x1E1F22,
            )
            await ctx.send(embed=embed)

            def check(m: discord.Message):
                return m.channel.id == ctx.channel.id and not m.author.bot and " ".join(m.content.strip().split()) == expected

            try:
                msg = await self.bot.wait_for("message", timeout=25.0, check=check)
                pts = add_points(ctx.guild.id, msg.author.id, 1)
                await ctx.send(f"تفكيك صحيح من {msg.author.mention} — نقاطك: `{pts}`\n{CREDIT_LINE}")
            except asyncio.TimeoutError:
                await ctx.send(f"انتهى الوقت. التفكيك الصحيح: `{expected}`\n{CREDIT_LINE}")
        finally:
            end_channel_game(ctx.channel.id)

    @commands.command(name="ادمج", aliases=["merge", "جمع"])
    async def merge_cmd(self, ctx):
        if not await self._acquire_slot(ctx, "ادمج"):
            return
        try:
            word = random.choice(WORDS)
            spaced = " ".join(list(word))

            embed = discord.Embed(
                title="فعالية الدمج",
                description=f"ادمج الحروف التالية في كلمة واحدة صحيحة:\n\n**`{spaced}`**\n\n{CREDIT_LINE}",
                color=0x1E1F22,
            )
            await ctx.send(embed=embed)

            def check(m: discord.Message):
                return m.channel.id == ctx.channel.id and not m.author.bot and m.content.strip() == word

            try:
                msg = await self.bot.wait_for("message", timeout=25.0, check=check)
                pts = add_points(ctx.guild.id, msg.author.id, 1)
                await ctx.send(f"دمج صحيح من {msg.author.mention} — نقاطك: `{pts}`\n{CREDIT_LINE}")
            except asyncio.TimeoutError:
                await ctx.send(f"انتهى الوقت. الكلمة هي: `{word}`\n{CREDIT_LINE}")
        finally:
            end_channel_game(ctx.channel.id)

    @commands.command(name="اعلام", aliases=["flags", "علم"])
    async def flags_cmd(self, ctx):
        if not await self._acquire_slot(ctx, "اعلام"):
            return
        try:
            flag_emoji, country = random.choice(FLAGS_BANK)
            embed = discord.Embed(
                title="فعالية الأعلام",
                description=f"اكتب اسم الدولة صاحبة هذا العلم:\n\n# {flag_emoji}\n\n{CREDIT_LINE}",
                color=0x1E1F22,
            )
            await ctx.send(embed=embed)

            def check(m: discord.Message):
                return m.channel.id == ctx.channel.id and not m.author.bot and m.content.strip() == country

            try:
                msg = await self.bot.wait_for("message", timeout=20.0, check=check)
                pts = add_points(ctx.guild.id, msg.author.id, 1)
                await ctx.send(f"إجابة صحيحة من {msg.author.mention} (`{country}`) — نقاطك: `{pts}`\n{CREDIT_LINE}")
            except asyncio.TimeoutError:
                await ctx.send(f"انتهى الوقت. الدولة هي: `{country}`\n{CREDIT_LINE}")
        finally:
            end_channel_game(ctx.channel.id)

    @commands.command(name="اعكس", aliases=["reverse", "عكس"])
    async def reverse_cmd(self, ctx):
        if not await self._acquire_slot(ctx, "اعكس"):
            return
        try:
            word = random.choice(WORDS)
            reversed_word = word[::-1]

            embed = discord.Embed(
                title="فعالية العكس",
                description=f"اكتب الكلمة التالية معكوسة من النهاية للبداية:\n\n**`{word}`**\n\n{CREDIT_LINE}",
                color=0x1E1F22,
            )
            await ctx.send(embed=embed)

            def check(m: discord.Message):
                return m.channel.id == ctx.channel.id and not m.author.bot and m.content.strip() == reversed_word

            try:
                msg = await self.bot.wait_for("message", timeout=20.0, check=check)
                pts = add_points(ctx.guild.id, msg.author.id, 1)
                await ctx.send(f"عكس صحيح من {msg.author.mention} — نقاطك: `{pts}`\n{CREDIT_LINE}")
            except asyncio.TimeoutError:
                await ctx.send(f"انتهى الوقت. الكلمة المعكوسة: `{reversed_word}`\n{CREDIT_LINE}")
        finally:
            end_channel_game(ctx.channel.id)

    @commands.command(name="حرف", aliases=["letter"])
    async def letter_cmd(self, ctx):
        if not await self._acquire_slot(ctx, "حرف"):
            return
        try:
            target_char = random.choice("ابتثجحخدذرزسشصضطظعغفقكلمنهوي")
            embed = discord.Embed(
                title="فعالية الحرف",
                description=f"اكتب كلمة تبدأ بحرف **`{target_char}`** بأسرع وقت:\n\n{CREDIT_LINE}",
                color=0x1E1F22,
            )
            await ctx.send(embed=embed)

            def check(m: discord.Message):
                txt = m.content.strip()
                return (
                    m.channel.id == ctx.channel.id
                    and not m.author.bot
                    and len(txt) >= 2
                    and txt.startswith(target_char)
                )

            try:
                msg = await self.bot.wait_for("message", timeout=20.0, check=check)
                pts = add_points(ctx.guild.id, msg.author.id, 1)
                await ctx.send(f"إجابة صحيحة من {msg.author.mention} (`{msg.content.strip()}`) — نقاطك: `{pts}`\n{CREDIT_LINE}")
            except asyncio.TimeoutError:
                await ctx.send(f"انتهى الوقت ولم يكتب أحد كلمة تبدأ بحرف `{target_char}`\n{CREDIT_LINE}")
        finally:
            end_channel_game(ctx.channel.id)

    @commands.command(name="صحح", aliases=["fix"])
    async def fix_cmd(self, ctx):
        if not await self._acquire_slot(ctx, "صحح"):
            return
        try:
            wrong_w, right_w = random.choice(FIX_WORDS_BANK)
            embed = discord.Embed(
                title="فعالية التصحيح",
                description=f"صحح الخطأ الإملائي في الكلمة التالية:\n\n**`{wrong_w}`**\n\n{CREDIT_LINE}",
                color=0x1E1F22,
            )
            await ctx.send(embed=embed)

            def check(m: discord.Message):
                return m.channel.id == ctx.channel.id and not m.author.bot and m.content.strip() == right_w

            try:
                msg = await self.bot.wait_for("message", timeout=20.0, check=check)
                pts = add_points(ctx.guild.id, msg.author.id, 1)
                await ctx.send(f"تصحيح صحيح من {msg.author.mention} (`{right_w}`) — نقاطك: `{pts}`\n{CREDIT_LINE}")
            except asyncio.TimeoutError:
                await ctx.send(f"انتهى الوقت. الكتابة الصحيحة: `{right_w}`\n{CREDIT_LINE}")
        finally:
            end_channel_game(ctx.channel.id)

    @commands.command(name="ترتيب", aliases=["scramble"])
    async def scramble_cmd(self, ctx):
        if not await self._acquire_slot(ctx, "ترتيب"):
            return
        try:
            word = random.choice([w for w in WORDS if len(w) >= 4])
            letters = list(word)
            while True:
                random.shuffle(letters)
                scrambled = " ".join(letters)
                if "".join(letters) != word:
                    break

            embed = discord.Embed(
                title="فعالية الترتيب",
                description=f"أعد ترتيب الحروف المبعثرة لتكوين الكلمة الصحيحة:\n\n**`{scrambled}`**\n\n{CREDIT_LINE}",
                color=0x1E1F22,
            )
            await ctx.send(embed=embed)

            def check(m: discord.Message):
                return m.channel.id == ctx.channel.id and not m.author.bot and m.content.strip() == word

            try:
                msg = await self.bot.wait_for("message", timeout=25.0, check=check)
                pts = add_points(ctx.guild.id, msg.author.id, 1)
                await ctx.send(f"ترتيب صحيح من {msg.author.mention} (`{word}`) — نقاطك: `{pts}`\n{CREDIT_LINE}")
            except asyncio.TimeoutError:
                await ctx.send(f"انتهى الوقت. الكلمة الصحيحة: `{word}`\n{CREDIT_LINE}")
        finally:
            end_channel_game(ctx.channel.id)

    @commands.command(name="الوان", aliases=["colors"])
    async def colors_cmd(self, ctx):
        if not await self._acquire_slot(ctx, "الوان"):
            return
        try:
            color_icon, color_name = random.choice(COLORS_BANK)
            embed = discord.Embed(
                title="فعالية الألوان",
                description=f"اكتب اسم هذا اللون بأسرع وقت:\n\n# {color_icon}\n\n{CREDIT_LINE}",
                color=0x1E1F22,
            )
            await ctx.send(embed=embed)

            def check(m: discord.Message):
                return m.channel.id == ctx.channel.id and not m.author.bot and m.content.strip() == color_name

            try:
                msg = await self.bot.wait_for("message", timeout=20.0, check=check)
                pts = add_points(ctx.guild.id, msg.author.id, 1)
                await ctx.send(f"إجابة صحيحة من {msg.author.mention} (`{color_name}`) — نقاطك: `{pts}`\n{CREDIT_LINE}")
            except asyncio.TimeoutError:
                await ctx.send(f"انتهى الوقت. اللون كان: `{color_name}`\n{CREDIT_LINE}")
        finally:
            end_channel_game(ctx.channel.id)

    @commands.command(name="ايموجي", aliases=["emoji"])
    async def emoji_cmd(self, ctx):
        if not await self._acquire_slot(ctx, "ايموجي"):
            return
        try:
            icons, answer = random.choice(EMOJI_PUZZLES)
            embed = discord.Embed(
                title="فعالية الإيموجي",
                description=f"استنتج الحل من الرموز التالية:\n\n# {icons}\n\n{CREDIT_LINE}",
                color=0x1E1F22,
            )
            await ctx.send(embed=embed)

            def check(m: discord.Message):
                return m.channel.id == ctx.channel.id and not m.author.bot and m.content.strip() == answer

            try:
                msg = await self.bot.wait_for("message", timeout=25.0, check=check)
                pts = add_points(ctx.guild.id, msg.author.id, 2)
                await ctx.send(f"أحسنت {msg.author.mention} (`{answer}`) (+2 نقطة) — رصيدك: `{pts}`\n{CREDIT_LINE}")
            except asyncio.TimeoutError:
                await ctx.send(f"انتهى الوقت. الحل: `{answer}`\n{CREDIT_LINE}")
        finally:
            end_channel_game(ctx.channel.id)

    @commands.command(name="اكشف", aliases=["reveal"])
    async def reveal_cmd(self, ctx):
        if not await self._acquire_slot(ctx, "اكشف"):
            return
        try:
            hint, answer = random.choice(REVEAL_BANK)
            embed = discord.Embed(
                title="فعالية اكشف",
                description=f"اكشف الكلمة من الوصف التالي:\n\n**{hint}**\n\n{CREDIT_LINE}",
                color=0x1E1F22,
            )
            await ctx.send(embed=embed)

            def check(m: discord.Message):
                return m.channel.id == ctx.channel.id and not m.author.bot and m.content.strip() == answer

            try:
                msg = await self.bot.wait_for("message", timeout=25.0, check=check)
                pts = add_points(ctx.guild.id, msg.author.id, 2)
                await ctx.send(f"إجابة صحيحة من {msg.author.mention} (`{answer}`) (+2 نقطة) — رصيدك: `{pts}`\n{CREDIT_LINE}")
            except asyncio.TimeoutError:
                await ctx.send(f"انتهى الوقت. الكلمة هي: `{answer}`\n{CREDIT_LINE}")
        finally:
            end_channel_game(ctx.channel.id)

    @commands.command(name="قنبله", aliases=["bomb"])
    async def bomb_cmd(self, ctx):
        if not await self._acquire_slot(ctx, "قنبله"):
            return
        try:
            secret_code = str(random.randint(10, 99))
            fuse_seconds = random.randint(14, 24)

            embed = discord.Embed(
                title="فعالية القنبلة",
                description=f"اكتب رمز الإبطال **`{secret_code}`** قبل الانفجار للفوز بنقطتين!\n\n{CREDIT_LINE}",
                color=0x1E1F22,
            )
            await ctx.send(embed=embed)

            def check(m: discord.Message):
                return m.channel.id == ctx.channel.id and not m.author.bot and m.content.strip() == secret_code

            try:
                msg = await self.bot.wait_for("message", timeout=float(fuse_seconds), check=check)
                pts = add_points(ctx.guild.id, msg.author.id, 2)
                await ctx.send(f"تم إبطال القنبلة بواسطة {msg.author.mention} (+2 نقطة) — رصيدك: `{pts}`\n{CREDIT_LINE}")
            except asyncio.TimeoutError:
                await ctx.send(f"انفجرت القنبلة! الرمز كان **`{secret_code}`**\n{CREDIT_LINE}")
        finally:
            end_channel_game(ctx.channel.id)

    @commands.command(name="حساب", aliases=["math"])
    async def math_cmd(self, ctx):
        if not await self._acquire_slot(ctx, "حساب"):
            return
        try:
            op = random.choice(["+", "-", "*"])
            if op == "*":
                a = random.randint(4, 15)
                b = random.randint(4, 12)
                ans = a * b
            else:
                a = random.randint(15, 75)
                b = random.randint(5, 50)
                ans = a + b if op == "+" else a - b

            embed = discord.Embed(
                title="فعالية الحساب",
                description=f"احسب الناتج الصحيح:\n\n**`{a} {op} {b} = ?`**\n\n{CREDIT_LINE}",
                color=0x1E1F22,
            )
            await ctx.send(embed=embed)

            def check(m: discord.Message):
                return m.channel.id == ctx.channel.id and not m.author.bot and m.content.strip() == str(ans)

            try:
                msg = await self.bot.wait_for("message", timeout=20.0, check=check)
                pts = add_points(ctx.guild.id, msg.author.id, 1)
                await ctx.send(f"إجابة صحيحة من {msg.author.mention} (`{ans}`) — نقاطك: `{pts}`\n{CREDIT_LINE}")
            except asyncio.TimeoutError:
                await ctx.send(f"انتهى الوقت. الناتج: `{ans}`\n{CREDIT_LINE}")
        finally:
            end_channel_game(ctx.channel.id)


async def setup(bot: commands.Bot):
    await bot.add_cog(MemberGamesCog(bot))
