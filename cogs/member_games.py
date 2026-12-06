import asyncio
import random
import time
import discord
from discord.ext import commands
from database import add_points

WORDS = [
    "استراتيجيه", "دسكورد", "فعاليات", "تحدي", "بطوله", "اسرع", "برمجه",
    "الرياض", "مغامره", "قيفاواي", "انتصار", "منافسه", "تفاعل", "سيطره",
    "تكتيك", "محترف", "مستوى", "سيرفر", "انجاز", "تركيز", "سرعه", "قنبله",
    "ريبلكا", "مافيا", "روليت"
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


class MemberGamesCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="اسرع", aliases=["fast"])
    async def fast_cmd(self, ctx):
        word = random.choice(WORDS)
        hidden_copy = "\u200b".join(word)

        embed = discord.Embed(
            title="فعالية أسرع كتابة",
            description=f"أول من يكتب الكلمة التالية بشكل صحيح يفوز بنقطة:\n\n**`{hidden_copy}`**",
            color=0x1E1F22,
        )
        await ctx.send(embed=embed)
        start = time.time()

        def check(m: discord.Message):
            return (
                m.channel.id == ctx.channel.id
                and not m.author.bot
                and m.content.strip() == word
            )

        try:
            msg = await self.bot.wait_for("message", timeout=20.0, check=check)
            elapsed = round(time.time() - start, 2)
            pts = add_points(ctx.guild.id, msg.author.id, 1)
            await ctx.send(f"فاز {msg.author.mention} في `{elapsed} ثانية` — نقاطك: `{pts}`.")
        except asyncio.TimeoutError:
            await ctx.send(f"انتهى الوقت. الكلمة الصحيحة: `{word}`")

    @commands.command(name="خمن", aliases=["guess"])
    async def guess_cmd(self, ctx):
        hint, answer = random.choice(GUESS_BANK)
        masked = (
            f"{answer[0]}{'_' * (len(answer) - 2)}{answer[-1]}"
            if len(answer) > 2
            else "_" * len(answer)
        )

        embed = discord.Embed(
            title="فعالية التخمين",
            description=(
                f"**التلميح:** {hint}\n"
                f"**شكل الكلمة:** `{masked}` (`{len(answer)}` أحرف)\n\n"
                "اكتب الكلمة الصحيحة خلال 25 ثانية."
            ),
            color=0x1E1F22,
        )
        await ctx.send(embed=embed)

        def check(m: discord.Message):
            return (
                m.channel.id == ctx.channel.id
                and not m.author.bot
                and m.content.strip() == answer
            )

        try:
            msg = await self.bot.wait_for("message", timeout=25.0, check=check)
            pts = add_points(ctx.guild.id, msg.author.id, 2)
            await ctx.send(f"تخمين صحيح من {msg.author.mention} (+2 نقطة) — رصيدك: `{pts}`.")
        except asyncio.TimeoutError:
            await ctx.send(f"انتهى الوقت. الإجابة الصحيحة: `{answer}`")

    @commands.command(name="فكك", aliases=["split"])
    async def split_cmd(self, ctx):
        word = random.choice(WORDS)
        expected = " ".join(list(word))

        embed = discord.Embed(
            title="فعالية التفكيك",
            description=f"فكك الكلمة التالية بوضع مسافة بين كل حرف:\n\n**`{word}`**",
            color=0x1E1F22,
        )
        await ctx.send(embed=embed)

        def check(m: discord.Message):
            return (
                m.channel.id == ctx.channel.id
                and not m.author.bot
                and " ".join(m.content.strip().split()) == expected
            )

        try:
            msg = await self.bot.wait_for("message", timeout=25.0, check=check)
            pts = add_points(ctx.guild.id, msg.author.id, 1)
            await ctx.send(f"تفكيك صحيح من {msg.author.mention} — نقاطك: `{pts}`.")
        except asyncio.TimeoutError:
            await ctx.send(f"انتهى الوقت. التفكيك الصحيح: `{expected}`")

    @commands.command(name="عكس", aliases=["reverse"])
    async def reverse_cmd(self, ctx):
        word = random.choice(WORDS)
        reversed_word = word[::-1]

        embed = discord.Embed(
            title="فعالية عكس الكلمات",
            description=f"اكتب الكلمة التالية معكوسة من النهاية إلى البداية:\n\n**`{word}`**",
            color=0x1E1F22,
        )
        await ctx.send(embed=embed)

        def check(m: discord.Message):
            return (
                m.channel.id == ctx.channel.id
                and not m.author.bot
                and m.content.strip() == reversed_word
            )

        try:
            msg = await self.bot.wait_for("message", timeout=20.0, check=check)
            pts = add_points(ctx.guild.id, msg.author.id, 1)
            await ctx.send(f"ممتاز {msg.author.mention}، عكست الكلمة بشكل صحيح — نقاطك: `{pts}`.")
        except asyncio.TimeoutError:
            await ctx.send(f"انتهى الوقت. الكلمة المعكوسة: `{reversed_word}`")

    @commands.command(name="قنبله", aliases=["bomb"])
    async def bomb_cmd(self, ctx):
        secret_code = str(random.randint(10, 99))
        fuse_seconds = random.randint(14, 24)

        embed = discord.Embed(
            title="فعالية القنبلة الموقوتة",
            description=(
                "القنبلة نشطة الآن وتنفجر خلال وقت عشوائي!\n"
                f"أول من يكتب رمز الإبطال الصحيح **`{secret_code}`** ينجو ويفوز بنقطتين قبل الانفجار."
            ),
            color=0x1E1F22,
        )
        await ctx.send(embed=embed)

        def check(m: discord.Message):
            return (
                m.channel.id == ctx.channel.id
                and not m.author.bot
                and m.content.strip() == secret_code
            )

        try:
            msg = await self.bot.wait_for("message", timeout=float(fuse_seconds), check=check)
            pts = add_points(ctx.guild.id, msg.author.id, 2)
            await ctx.send(f"تم إبطال القنبلة بواسطة {msg.author.mention} (+2 نقطة) — رصيدك: `{pts}`.")
        except asyncio.TimeoutError:
            await ctx.send(f"انفجرت القنبلة! كان رمز الإبطال هو **`{secret_code}`**.")

    @commands.command(name="ترتيب", aliases=["scramble", "sortword"])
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
            description=f"أعد ترتيب الحروف المبعثرة لتكوين الكلمة الصحيحة:\n\n**`{scrambled}`**",
            color=0x1E1F22,
        )
        await ctx.send(embed=embed)

        def check(m: discord.Message):
            return (
                m.channel.id == ctx.channel.id
                and not m.author.bot
                and m.content.strip() == word
            )

        try:
            msg = await self.bot.wait_for("message", timeout=25.0, check=check)
            pts = add_points(ctx.guild.id, msg.author.id, 1)
            await ctx.send(f"ترتيب صحيح من {msg.author.mention} (`{word}`) — نقاطك: `{pts}`.")
        except asyncio.TimeoutError:
            await ctx.send(f"انتهى الوقت. الكلمة الصحيحة: `{word}`")

    @commands.command(name="كود", aliases=["code"])
    async def code_cmd(self, ctx):
        code = "".join(random.choices("ABCDEFGHJKLMNPQRSTUVWXYZ23456789", k=5))
        hidden_code = "\u200b".join(code)

        embed = discord.Embed(
            title="فعالية فك الكود",
            description=f"اكتب الكود التالي بدقة (أحرف وأرقام):\n\n**`{hidden_code}`**",
            color=0x1E1F22,
        )
        await ctx.send(embed=embed)

        def check(m: discord.Message):
            return (
                m.channel.id == ctx.channel.id
                and not m.author.bot
                and m.content.strip().upper() == code
            )

        try:
            msg = await self.bot.wait_for("message", timeout=20.0, check=check)
            pts = add_points(ctx.guild.id, msg.author.id, 1)
            await ctx.send(f"كود صحيح من {msg.author.mention} — نقاطك: `{pts}`.")
        except asyncio.TimeoutError:
            await ctx.send(f"انتهى الوقت. الكود كان: `{code}`")

    @commands.command(name="جمع", aliases=["combine"])
    async def combine_cmd(self, ctx):
        word = random.choice(WORDS)
        spaced = " ".join(list(word))

        embed = discord.Embed(
            title="فعالية التجميع",
            description=f"اجمع الحروف التالية في كلمة واحدة صحيحة:\n\n**`{spaced}`**",
            color=0x1E1F22,
        )
        await ctx.send(embed=embed)

        def check(m: discord.Message):
            return (
                m.channel.id == ctx.channel.id
                and not m.author.bot
                and m.content.strip() == word
            )

        try:
            msg = await self.bot.wait_for("message", timeout=25.0, check=check)
            pts = add_points(ctx.guild.id, msg.author.id, 1)
            await ctx.send(f"تجميع صحيح من {msg.author.mention} — نقاطك: `{pts}`.")
        except asyncio.TimeoutError:
            await ctx.send(f"انتهى الوقت. الكلمة هي: `{word}`")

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
            description=f"احسب الناتج الصحيح:\n\n**`{a} {op} {b} = ?`**",
            color=0x1E1F22,
        )
        await ctx.send(embed=embed)

        def check(m: discord.Message):
            return (
                m.channel.id == ctx.channel.id
                and not m.author.bot
                and m.content.strip() == str(ans)
            )

        try:
            msg = await self.bot.wait_for("message", timeout=20.0, check=check)
            pts = add_points(ctx.guild.id, msg.author.id, 1)
            await ctx.send(f"إجابة صحيحة من {msg.author.mention} (`{ans}`) — نقاطك: `{pts}`.")
        except asyncio.TimeoutError:
            await ctx.send(f"انتهى الوقت. الناتج الصحيح: `{ans}`")


async def setup(bot: commands.Bot):
    await bot.add_cog(MemberGamesCog(bot))
