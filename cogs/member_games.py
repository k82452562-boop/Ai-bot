import asyncio
import random
import time
import discord
from discord.ext import commands
from database import CREDIT_LINE, add_points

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

TWEET_QUESTIONS = [
    "لو تقدر ترجع بالزمن ليوم واحد، أي يوم تختار؟",
    "وش أكثر لعبة مستحيل تطفش منها مهما لعبتها؟",
    "لو عطوك مليون ريال بشرط تصرفها في 24 ساعة، وش أول شيء تشتريه؟",
    "وش الصفة اللي تعتبرها خط أحمر في أي شخص؟",
    "تفضل السهر لحالك أو الطلعة مع الشباب؟",
]

WOULD_YOU_RATHER = [
    ("تعيش بدون جوال لمدة سنة", "تعيش بدون سيارة لمدة سنة"),
    ("تكون مشهور بدون فلوس", "تكون غني ومحد يعرفك"),
    ("تقدر تطير", "تقدر تختفي"),
    ("تعيش في الماضي", "تعيش في المستقبل"),
]


class WouldYouRatherView(discord.ui.View):
    def __init__(self, opt1: str, opt2: str):
        super().__init__(timeout=30)
        self.votes1: set[int] = set()
        self.votes2: set[int] = set()
        self.opt1 = opt1
        self.opt2 = opt2

    def build_embed(self) -> discord.Embed:
        return discord.Embed(
            title="لو خيروك",
            description=(
                f"**الخيار الأول:** {self.opt1} (`{len(self.votes1)}`)\n"
                f"**الخيار الثاني:** {self.opt2} (`{len(self.votes2)}`)\n\n"
                f"{CREDIT_LINE}"
            ),
            color=0x1E1F22,
        )

    @discord.ui.button(label="الخيار الأول", style=discord.ButtonStyle.secondary)
    async def btn1(self, interaction: discord.Interaction, button: discord.ui.Button):
        uid = interaction.user.id
        self.votes2.discard(uid)
        self.votes1.add(uid)
        await interaction.response.edit_message(embed=self.build_embed(), view=self)

    @discord.ui.button(label="الخيار الثاني", style=discord.ButtonStyle.secondary)
    async def btn2(self, interaction: discord.Interaction, button: discord.ui.Button):
        uid = interaction.user.id
        self.votes1.discard(uid)
        self.votes2.add(uid)
        await interaction.response.edit_message(embed=self.build_embed(), view=self)


class MemberGamesCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="اسرع", aliases=["fast"])
    async def fast_cmd(self, ctx):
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

    @commands.command(name="خمن", aliases=["guess"])
    async def guess_cmd(self, ctx):
        hint, answer = random.choice(GUESS_BANK)
        masked = f"{answer[0]}{'_' * (len(answer) - 2)}{answer[-1]}" if len(answer) > 2 else "_" * len(answer)

        embed = discord.Embed(
            title="فعالية التخمين",
            description=(
                f"**التلميح:** {hint}\n"
                f"**شكل الكلمة:** `{masked}` (`{len(answer)}` أحرف)\n\n"
                f"اكتب الكلمة الصحيحة خلال 25 ثانية.\n\n{CREDIT_LINE}"
            ),
            color=0x1E1F22,
        )
        await ctx.send(embed=embed)

        def check(m: discord.Message):
            return m.channel.id == ctx.channel.id and not m.author.bot and m.content.strip() == answer

        try:
            msg = await self.bot.wait_for("message", timeout=25.0, check=check)
            pts = add_points(ctx.guild.id, msg.author.id, 2)
            await ctx.send(f"تخمين صحيح من {msg.author.mention} (+2 نقطة) — رصيدك: `{pts}`\n{CREDIT_LINE}")
        except asyncio.TimeoutError:
            await ctx.send(f"انتهى الوقت. الإجابة الصحيحة: `{answer}`\n{CREDIT_LINE}")

    @commands.command(name="فكك", aliases=["split"])
    async def split_cmd(self, ctx):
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

    @commands.command(name="عكس", aliases=["reverse"])
    async def reverse_cmd(self, ctx):
        word = random.choice(WORDS)
        reversed_word = word[::-1]

        embed = discord.Embed(
            title="فعالية عكس الكلمات",
            description=f"اكتب الكلمة التالية معكوسة من النهاية إلى البداية:\n\n**`{word}`**\n\n{CREDIT_LINE}",
            color=0x1E1F22,
        )
        await ctx.send(embed=embed)

        def check(m: discord.Message):
            return m.channel.id == ctx.channel.id and not m.author.bot and m.content.strip() == reversed_word

        try:
            msg = await self.bot.wait_for("message", timeout=20.0, check=check)
            pts = add_points(ctx.guild.id, msg.author.id, 1)
            await ctx.send(f"ممتاز {msg.author.mention}، عكست الكلمة بشكل صحيح — نقاطك: `{pts}`\n{CREDIT_LINE}")
        except asyncio.TimeoutError:
            await ctx.send(f"انتهى الوقت. الكلمة المعكوسة: `{reversed_word}`\n{CREDIT_LINE}")

    @commands.command(name="قنبله", aliases=["bomb"])
    async def bomb_cmd(self, ctx):
        secret_code = str(random.randint(10, 99))
        fuse_seconds = random.randint(14, 24)

        embed = discord.Embed(
            title="فعالية القنبلة الموقوتة",
            description=(
                "القنبلة نشطة الآن وتنفجر خلال وقت عشوائي!\n"
                f"أول من يكتب رمز الإبطال الصحيح **`{secret_code}`** ينجو ويفوز بنقطتين قبل الانفجار.\n\n"
                f"{CREDIT_LINE}"
            ),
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
            await ctx.send(f"انفجرت القنبلة! كان رمز الإبطال هو **`{secret_code}`**\n{CREDIT_LINE}")

    @commands.command(name="ترتيب", aliases=["scramble"])
    async def scramble_cmd(self, ctx):
        word = random.choice([w for w in WORDS if len(w) >= 4])
        letters = list(word)
        while True:
            random.shuffle(letters)
            scrambled = " ".join(letters)
            if "".join(letters) != word:
                break

        embed = discord.Embed(
            title="فعالية ترتيب الحروف",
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

    @commands.command(name="كود", aliases=["code"])
    async def code_cmd(self, ctx):
        code = "".join(random.choices("ABCDEFGHJKLMNPQRSTUVWXYZ23456789", k=5))
        hidden_code = "\u200b".join(code)

        embed = discord.Embed(
            title="فعالية فك الكود",
            description=f"اكتب الكود التالي بدقة (أحرف وأرقام):\n\n**`{hidden_code}`**\n\n{CREDIT_LINE}",
            color=0x1E1F22,
        )
        await ctx.send(embed=embed)

        def check(m: discord.Message):
            return m.channel.id == ctx.channel.id and not m.author.bot and m.content.strip().upper() == code

        try:
            msg = await self.bot.wait_for("message", timeout=20.0, check=check)
            pts = add_points(ctx.guild.id, msg.author.id, 1)
            await ctx.send(f"كود صحيح من {msg.author.mention} — نقاطك: `{pts}`\n{CREDIT_LINE}")
        except asyncio.TimeoutError:
            await ctx.send(f"انتهى الوقت. الكود كان: `{code}`\n{CREDIT_LINE}")

    @commands.command(name="جمع", aliases=["combine"])
    async def combine_cmd(self, ctx):
        word = random.choice(WORDS)
        spaced = " ".join(list(word))

        embed = discord.Embed(
            title="فعالية التجميع",
            description=f"اجمع الحروف التالية في كلمة واحدة صحيحة:\n\n**`{spaced}`**\n\n{CREDIT_LINE}",
            color=0x1E1F22,
        )
        await ctx.send(embed=embed)

        def check(m: discord.Message):
            return m.channel.id == ctx.channel.id and not m.author.bot and m.content.strip() == word

        try:
            msg = await self.bot.wait_for("message", timeout=25.0, check=check)
            pts = add_points(ctx.guild.id, msg.author.id, 1)
            await ctx.send(f"تجميع صحيح من {msg.author.mention} — نقاطك: `{pts}`\n{CREDIT_LINE}")
        except asyncio.TimeoutError:
            await ctx.send(f"انتهى الوقت. الكلمة هي: `{word}`\n{CREDIT_LINE}")

    @commands.command(name="حساب", aliases=["math"])
    async def math_cmd(self, ctx):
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
            title="فعالية الحساب السريع",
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
            await ctx.send(f"انتهى الوقت. الناتج الصحيح: `{ans}`\n{CREDIT_LINE}")

    @commands.command(name="اعلام", aliases=["flags", "علم"])
    async def flags_cmd(self, ctx):
        flag_emoji, country = random.choice(FLAGS_BANK)
        embed = discord.Embed(
            title="فعالية تخمين الأعلام",
            description=f"اكتب اسم الدولة صاحبة هذا العلم بأسرع وقت:\n\n# {flag_emoji}\n\n{CREDIT_LINE}",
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

    @commands.command(name="ايموجي", aliases=["emoji"])
    async def emoji_cmd(self, ctx):
        icons, answer = random.choice(EMOJI_PUZZLES)
        embed = discord.Embed(
            title="فعالية لغز الإيموجي",
            description=f"استنتج المعنى المطلوب من الرموز التالية:\n\n# {icons}\n\n{CREDIT_LINE}",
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

    @commands.command(name="لو", aliases=["wyr"])
    async def wyr_cmd(self, ctx):
        opt1, opt2 = random.choice(WOULD_YOU_RATHER)
        view = WouldYouRatherView(opt1, opt2)
        await ctx.send(embed=view.build_embed(), view=view)

    @commands.command(name="كت", aliases=["tweet", "سوالف"])
    async def tweet_cmd(self, ctx):
        q = random.choice(TWEET_QUESTIONS)
        embed = discord.Embed(
            title="سؤال تفاعلي",
            description=f"**{q}**\n\n{CREDIT_LINE}",
            color=0x1E1F22,
        )
        await ctx.send(embed=embed)


async def setup(bot: commands.Bot):
    await bot.add_cog(MemberGamesCog(bot))
