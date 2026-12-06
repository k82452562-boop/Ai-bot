import asyncio
import random
import time
import discord
from discord.ext import commands
from database import CREDIT_LINE, add_points, end_channel_game, is_channel_busy, start_channel_game
from generators import (
    next_unique_color,
    next_unique_emoji,
    next_unique_fix,
    next_unique_flag,
    next_unique_math,
    next_unique_reveal,
    next_unique_word,
)


def _anti_copy_text(text: str) -> str:
    # إدراج فاصل غير مرئي بين الأحرف لمنع النسخ المباشر ككلمة جاهزة
    return "\u200b\u200c".join(list(text))


class ButtonTargetView(discord.ui.View):
    def __init__(self, target_label: str):
        super().__init__(timeout=20)
        self.target_label = target_label
        self.winner: discord.Member | None = None
        self.start_time = time.time()

        decoys = ["تخطي", "انتظار", "خطأ", "لا تضغط", "مغلق"]
        random.shuffle(decoys)
        buttons = decoys[:4] + [target_label]
        random.shuffle(buttons)

        for idx, lbl in enumerate(buttons):
            btn = discord.ui.Button(
                label=lbl,
                style=discord.ButtonStyle.secondary,
                custom_id=f"btn_game_{idx}_{lbl}",
            )
            btn.callback = self._cb(lbl)
            self.add_item(btn)

    def _cb(self, chosen: str):
        async def handler(interaction: discord.Interaction):
            if self.winner is not None:
                await interaction.response.send_message(f"انتهت الجولة.\n{CREDIT_LINE}", ephemeral=True)
                return
            if chosen != self.target_label:
                await interaction.response.send_message(
                    f"ليس هذا الزر، ابحث عن **{self.target_label}**.\n{CREDIT_LINE}",
                    ephemeral=True,
                )
                return

            self.winner = interaction.user
            elapsed = round(time.time() - self.start_time, 2)
            pts = add_points(interaction.guild.id, interaction.user.id, 1)

            for child in self.children:
                child.disabled = True

            embed = discord.Embed(
                title="تحدي الزر",
                description=(
                    f"فاز {interaction.user.mention} بسرعة `{elapsed}` ثانية\n"
                    f"رصيدك الحالي: **`{pts}`**\n\n{CREDIT_LINE}"
                ),
                color=0x2B2D31,
            )
            await interaction.response.edit_message(embed=embed, view=self)
            self.stop()

        return handler


class MemberGamesCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def _acquire(self, ctx, label: str) -> bool:
        busy, reason = is_channel_busy(ctx.channel.id)
        if busy:
            await ctx.send(f"{reason}\n{CREDIT_LINE}")
            return False
        start_channel_game(ctx.channel.id, label)
        return True

    @commands.command(name="زر", aliases=["btn"])
    async def btn_cmd(self, ctx):
        if not await self._acquire(ctx, "زر"):
            return
        try:
            target = "الهدف"
            view = ButtonTargetView(target)
            msg = await ctx.send(
                embed=discord.Embed(
                    title="تحدي الزر",
                    description=f"اضغط على زر **`{target}`** بأسرع وقت!\n\n{CREDIT_LINE}",
                    color=0x1E1F22,
                ),
                view=view,
            )
            await view.wait()
            if view.winner is None:
                for child in view.children:
                    child.disabled = True
                await msg.edit(content=f"انتهى الوقت ولم يضغط أحد على الزر الصحيح.\n{CREDIT_LINE}", view=view)
        finally:
            end_channel_game(ctx.channel.id)

    @commands.command(name="اسرع", aliases=["fast"])
    async def fast_cmd(self, ctx):
        if not await self._acquire(ctx, "أسرع"):
            return
        try:
            word = next_unique_word()
            display_word = _anti_copy_text(word)
            await ctx.send(
                embed=discord.Embed(
                    title="أسرع كتابة",
                    description=f"اكتب الكلمة التالية بدقة وأسرع وقت:\n\n**{display_word}**\n\n{CREDIT_LINE}",
                    color=0x1E1F22,
                )
            )
            start = time.time()
            msg = await self.bot.wait_for(
                "message",
                timeout=20.0,
                check=lambda m: m.channel.id == ctx.channel.id and not m.author.bot and m.content.strip() == word,
            )
            elapsed = round(time.time() - start, 2)
            pts = add_points(ctx.guild.id, msg.author.id, 1)
            await ctx.send(f"فاز {msg.author.mention} في `{elapsed}` ثانية — نقاطك: **`{pts}`**\n{CREDIT_LINE}")
        except asyncio.TimeoutError:
            await ctx.send(f"انتهى الوقت. الكلمة الصحيحة كانت: **{word}**\n{CREDIT_LINE}")
        finally:
            end_channel_game(ctx.channel.id)

    @commands.command(name="فكك", aliases=["split"])
    async def split_cmd(self, ctx):
        if not await self._acquire(ctx, "فكك"):
            return
        try:
            word = next_unique_word()
            expected = " ".join(list(word))
            await ctx.send(
                embed=discord.Embed(
                    title="تفكيك الكلمات",
                    description=f"ضع مسافة بين كل حرف في الكلمة التالية:\n\n**{_anti_copy_text(word)}**\n\n{CREDIT_LINE}",
                    color=0x1E1F22,
                )
            )
            msg = await self.bot.wait_for(
                "message",
                timeout=25.0,
                check=lambda m: (
                    m.channel.id == ctx.channel.id
                    and not m.author.bot
                    and " ".join(m.content.strip().split()) == expected
                ),
            )
            pts = add_points(ctx.guild.id, msg.author.id, 1)
            await ctx.send(f"تفكيك صحيح من {msg.author.mention} — نقاطك: **`{pts}`**\n{CREDIT_LINE}")
        except asyncio.TimeoutError:
            await ctx.send(f"انتهى الوقت. التفكيك الصحيح كان: **{expected}**\n{CREDIT_LINE}")
        finally:
            end_channel_game(ctx.channel.id)

    @commands.command(name="ادمج", aliases=["merge", "جمع"])
    async def merge_cmd(self, ctx):
        if not await self._acquire(ctx, "ادمج"):
            return
        try:
            word = next_unique_word()
            spaced = " ".join(list(word))
            await ctx.send(
                embed=discord.Embed(
                    title="دمج الحروف",
                    description=f"ادمج الحروف التالية في كلمة واحدة:\n\n**{spaced}**\n\n{CREDIT_LINE}",
                    color=0x1E1F22,
                )
            )
            msg = await self.bot.wait_for(
                "message",
                timeout=25.0,
                check=lambda m: m.channel.id == ctx.channel.id and not m.author.bot and m.content.strip() == word,
            )
            pts = add_points(ctx.guild.id, msg.author.id, 1)
            await ctx.send(f"دمج صحيح من {msg.author.mention} — نقاطك: **`{pts}`**\n{CREDIT_LINE}")
        except asyncio.TimeoutError:
            await ctx.send(f"انتهى الوقت. الكلمة كانت: **{word}**\n{CREDIT_LINE}")
        finally:
            end_channel_game(ctx.channel.id)

    @commands.command(name="اعلام", aliases=["flags", "علم"])
    async def flags_cmd(self, ctx):
        if not await self._acquire(ctx, "أعلام"):
            return
        try:
            flag_emoji, country = next_unique_flag()
            await ctx.send(
                embed=discord.Embed(
                    title="تخمين الأعلام",
                    description=f"اكتب اسم الدولة صاحبة هذا العلم:\n\n# {flag_emoji}\n\n{CREDIT_LINE}",
                    color=0x1E1F22,
                )
            )
            msg = await self.bot.wait_for(
                "message",
                timeout=20.0,
                check=lambda m: m.channel.id == ctx.channel.id and not m.author.bot and m.content.strip() == country,
            )
            pts = add_points(ctx.guild.id, msg.author.id, 1)
            await ctx.send(f"إجابة صحيحة من {msg.author.mention} (**{country}**) — نقاطك: **`{pts}`**\n{CREDIT_LINE}")
        except asyncio.TimeoutError:
            await ctx.send(f"انتهى الوقت. الدولة كانت: **{country}**\n{CREDIT_LINE}")
        finally:
            end_channel_game(ctx.channel.id)

    @commands.command(name="اعكس", aliases=["reverse", "عكس"])
    async def reverse_cmd(self, ctx):
        if not await self._acquire(ctx, "اعكس"):
            return
        try:
            word = next_unique_word()
            rev = word[::-1]
            await ctx.send(
                embed=discord.Embed(
                    title="عكس الكلمات",
                    description=f"اكتب الكلمة معكوسة من النهاية إلى البداية:\n\n**{_anti_copy_text(word)}**\n\n{CREDIT_LINE}",
                    color=0x1E1F22,
                )
            )
            msg = await self.bot.wait_for(
                "message",
                timeout=20.0,
                check=lambda m: m.channel.id == ctx.channel.id and not m.author.bot and m.content.strip() == rev,
            )
            pts = add_points(ctx.guild.id, msg.author.id, 1)
            await ctx.send(f"عكس صحيح من {msg.author.mention} — نقاطك: **`{pts}`**\n{CREDIT_LINE}")
        except asyncio.TimeoutError:
            await ctx.send(f"انتهى الوقت. الكلمة المعكوسة كانت: **{rev}**\n{CREDIT_LINE}")
        finally:
            end_channel_game(ctx.channel.id)

    @commands.command(name="حرف", aliases=["letter"])
    async def letter_cmd(self, ctx):
        if not await self._acquire(ctx, "حرف"):
            return
        try:
            target_char = random.choice("ابتثجحخدذرزسشصضطظعغفقكلمنهوي")
            await ctx.send(
                embed=discord.Embed(
                    title="تحدي الحرف",
                    description=f"اكتب كلمة تبدأ بحرف **`{target_char}`** بأسرع وقت:\n\n{CREDIT_LINE}",
                    color=0x1E1F22,
                )
            )
            msg = await self.bot.wait_for(
                "message",
                timeout=20.0,
                check=lambda m: (
                    m.channel.id == ctx.channel.id
                    and not m.author.bot
                    and len(m.content.strip()) >= 2
                    and m.content.strip().startswith(target_char)
                ),
            )
            pts = add_points(ctx.guild.id, msg.author.id, 1)
            await ctx.send(f"إجابة صحيحة من {msg.author.mention} (**{msg.content.strip()}**) — نقاطك: **`{pts}`**\n{CREDIT_LINE}")
        except asyncio.TimeoutError:
            await ctx.send(f"انتهى الوقت ولم يكتب أحد كلمة تبدأ بحرف `{target_char}`.\n{CREDIT_LINE}")
        finally:
            end_channel_game(ctx.channel.id)

    @commands.command(name="صحح", aliases=["fix"])
    async def fix_cmd(self, ctx):
        if not await self._acquire(ctx, "صحح"):
            return
        try:
            wrong_w, right_w = next_unique_fix()
            await ctx.send(
                embed=discord.Embed(
                    title="تصحيح الإملاء",
                    description=f"صحح الخطأ في الكلمة التالية:\n\n**{wrong_w}**\n\n{CREDIT_LINE}",
                    color=0x1E1F22,
                )
            )
            msg = await self.bot.wait_for(
                "message",
                timeout=20.0,
                check=lambda m: m.channel.id == ctx.channel.id and not m.author.bot and m.content.strip() == right_w,
            )
            pts = add_points(ctx.guild.id, msg.author.id, 1)
            await ctx.send(f"تصحيح صحيح من {msg.author.mention} (**{right_w}**) — نقاطك: **`{pts}`**\n{CREDIT_LINE}")
        except asyncio.TimeoutError:
            await ctx.send(f"انتهى الوقت. الكتابة الصحيحة كانت: **{right_w}**\n{CREDIT_LINE}")
        finally:
            end_channel_game(ctx.channel.id)

    @commands.command(name="ترتيب", aliases=["scramble"])
    async def scramble_cmd(self, ctx):
        if not await self._acquire(ctx, "ترتيب"):
            return
        try:
            word = next_unique_word()
            letters = list(word)
            for _ in range(15):
                random.shuffle(letters)
                if "".join(letters) != word:
                    break
            scrambled = " ".join(letters)
            await ctx.send(
                embed=discord.Embed(
                    title="ترتيب الحروف",
                    description=f"أعد ترتيب الحروف التالية لتكوين الكلمة:\n\n**{scrambled}**\n\n{CREDIT_LINE}",
                    color=0x1E1F22,
                )
            )
            msg = await self.bot.wait_for(
                "message",
                timeout=25.0,
                check=lambda m: m.channel.id == ctx.channel.id and not m.author.bot and m.content.strip() == word,
            )
            pts = add_points(ctx.guild.id, msg.author.id, 1)
            await ctx.send(f"ترتيب صحيح من {msg.author.mention} (**{word}**) — نقاطك: **`{pts}`**\n{CREDIT_LINE}")
        except asyncio.TimeoutError:
            await ctx.send(f"انتهى الوقت. الكلمة الصحيحة كانت: **{word}**\n{CREDIT_LINE}")
        finally:
            end_channel_game(ctx.channel.id)

    @commands.command(name="الوان", aliases=["colors"])
    async def colors_cmd(self, ctx):
        if not await self._acquire(ctx, "ألوان"):
            return
        try:
            color_icon, color_name = next_unique_color()
            await ctx.send(
                embed=discord.Embed(
                    title="تخمين الألوان",
                    description=f"اكتب اسم هذا اللون بأسرع وقت:\n\n# {color_icon}\n\n{CREDIT_LINE}",
                    color=0x1E1F22,
                )
            )
            msg = await self.bot.wait_for(
                "message",
                timeout=20.0,
                check=lambda m: m.channel.id == ctx.channel.id and not m.author.bot and m.content.strip() == color_name,
            )
            pts = add_points(ctx.guild.id, msg.author.id, 1)
            await ctx.send(f"إجابة صحيحة من {msg.author.mention} (**{color_name}**) — نقاطك: **`{pts}`**\n{CREDIT_LINE}")
        except asyncio.TimeoutError:
            await ctx.send(f"انتهى الوقت. اللون كان: **{color_name}**\n{CREDIT_LINE}")
        finally:
            end_channel_game(ctx.channel.id)

    @commands.command(name="ايموجي", aliases=["emoji"])
    async def emoji_cmd(self, ctx):
        if not await self._acquire(ctx, "إيموجي"):
            return
        try:
            icons, answer = next_unique_emoji()
            await ctx.send(
                embed=discord.Embed(
                    title="لغز الإيموجي",
                    description=f"استنتج الحل من الرموز التالية:\n\n# {icons}\n\n{CREDIT_LINE}",
                    color=0x1E1F22,
                )
            )
            msg = await self.bot.wait_for(
                "message",
                timeout=25.0,
                check=lambda m: m.channel.id == ctx.channel.id and not m.author.bot and m.content.strip() == answer,
            )
            pts = add_points(ctx.guild.id, msg.author.id, 2)
            await ctx.send(f"إجابة صحيحة من {msg.author.mention} (**{answer}**) (+2 نقطة) — رصيدك: **`{pts}`**\n{CREDIT_LINE}")
        except asyncio.TimeoutError:
            await ctx.send(f"انتهى الوقت. الحل كان: **{answer}**\n{CREDIT_LINE}")
        finally:
            end_channel_game(ctx.channel.id)

    @commands.command(name="اكشف", aliases=["reveal"])
    async def reveal_cmd(self, ctx):
        if not await self._acquire(ctx, "اكشف"):
            return
        try:
            hint, answer = next_unique_reveal()
            await ctx.send(
                embed=discord.Embed(
                    title="اكشف الكلمة",
                    description=f"اكشف الإجابة من الوصف التالي:\n\n**{hint}**\n\n{CREDIT_LINE}",
                    color=0x1E1F22,
                )
            )
            msg = await self.bot.wait_for(
                "message",
                timeout=25.0,
                check=lambda m: m.channel.id == ctx.channel.id and not m.author.bot and m.content.strip() == answer,
            )
            pts = add_points(ctx.guild.id, msg.author.id, 2)
            await ctx.send(f"إجابة صحيحة من {msg.author.mention} (**{answer}**) (+2 نقطة) — رصيدك: **`{pts}`**\n{CREDIT_LINE}")
        except asyncio.TimeoutError:
            await ctx.send(f"انتهى الوقت. الكلمة كانت: **{answer}**\n{CREDIT_LINE}")
        finally:
            end_channel_game(ctx.channel.id)

    @commands.command(name="قنبله", aliases=["bomb"])
    async def bomb_cmd(self, ctx):
        if not await self._acquire(ctx, "قنبلة"):
            return
        try:
            secret_code = str(random.randint(10, 99))
            fuse = random.randint(14, 24)
            await ctx.send(
                embed=discord.Embed(
                    title="القنبلة الموقوتة",
                    description=f"اكتب رمز الإبطال **`{secret_code}`** قبل الانفجار للفوز بنقطتين!\n\n{CREDIT_LINE}",
                    color=0x1E1F22,
                )
            )
            msg = await self.bot.wait_for(
                "message",
                timeout=float(fuse),
                check=lambda m: m.channel.id == ctx.channel.id and not m.author.bot and m.content.strip() == secret_code,
            )
            pts = add_points(ctx.guild.id, msg.author.id, 2)
            await ctx.send(f"تم إبطال القنبلة بواسطة {msg.author.mention} (+2 نقطة) — رصيدك: **`{pts}`**\n{CREDIT_LINE}")
        except asyncio.TimeoutError:
            await ctx.send(f"انفجرت القنبلة! الرمز كان: **`{secret_code}`**\n{CREDIT_LINE}")
        finally:
            end_channel_game(ctx.channel.id)

    @commands.command(name="حساب", aliases=["math"])
    async def math_cmd(self, ctx):
        if not await self._acquire(ctx, "حساب"):
            return
        try:
            expr, ans = next_unique_math()
            await ctx.send(
                embed=discord.Embed(
                    title="الحساب السريع",
                    description=f"احسب الناتج الصحيح:\n\n**`{expr} = ?`**\n\n{CREDIT_LINE}",
                    color=0x1E1F22,
                )
            )
            msg = await self.bot.wait_for(
                "message",
                timeout=20.0,
                check=lambda m: m.channel.id == ctx.channel.id and not m.author.bot and m.content.strip() == str(ans),
            )
            pts = add_points(ctx.guild.id, msg.author.id, 1)
            await ctx.send(f"إجابة صحيحة من {msg.author.mention} (**{ans}**) — نقاطك: **`{pts}`**\n{CREDIT_LINE}")
        except asyncio.TimeoutError:
            await ctx.send(f"انتهى الوقت. الناتج كان: **{ans}**\n{CREDIT_LINE}")
        finally:
            end_channel_game(ctx.channel.id)


async def setup(bot: commands.Bot):
    await bot.add_cog(MemberGamesCog(bot))
