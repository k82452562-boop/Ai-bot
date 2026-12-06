import os
import discord
from discord import app_commands
from discord.ext import commands
from database import CREDIT_LINE, get_leaderboard, get_points

intents = discord.Intents.default()
intents.message_content = True
intents.members = True


class FizboArcadeBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix=".", intents=intents, help_command=None)

    async def setup_hook(self):
        await self.load_extension("cogs.member_games")
        await self.load_extension("cogs.admin_events")
        await self.tree.sync()


bot = FizboArcadeBot()


@bot.event
async def on_ready():
    print(f"Bot is online as {bot.user} ({bot.user.id})")


@bot.command(name="شرح", aliases=["guide", "info"])
async def explain_cmd(ctx):
    embed = discord.Embed(
        title="الشرح الكامل لنظام البوت والفعاليات",
        description=(
            "مرحباً بك. نظام متكامل للفعاليات والألعاب التفاعلية والقيفاواي ونظام النقاط:\n\n"
            "**1. ألعاب الشات العام للأعضاء (بريفكس `.`):**\n"
            "• `.اسرع` — كتابة الكلمة الظاهرة بأسرع وقت.\n"
            "• `.خمن` — تخمين الكلمة من التلميح وشكل الحروف.\n"
            "• `.فكك` — وضع مسافة بين كل حرف في الكلمة.\n"
            "• `.عكس` — كتابة الكلمة معكوسة من النهاية للبداية.\n"
            "• `.قنبله` — كتابة رمز الإبطال المكون من رقمين قبل الانفجار.\n"
            "• `.ترتيب` — ترتيب حروف الكلمة المبعثرة.\n"
            "• `.كود` — نقل الكود المكون من 5 خانات بدقة.\n"
            "• `.جمع` — جمع الحروف المتفرقة في كلمة واحدة.\n"
            "• `.حساب` — حل المسألة الرياضية بأسرع وقت.\n"
            "• `.اعلام` — تخمين اسم الدولة من العلم.\n"
            "• `.ايموجي` — حل لغز الإيموجي.\n"
            "• `.لو` — تصويت لو خيروك بالأزرار.\n"
            "• `.كت` — سؤال تفاعلي للنقاش.\n\n"
            "**2. الألعاب الجماعية والقيفاواي (أوامر `/` للأدمن ستريتر):**\n"
            "• `/روليت` — إقصاء عشوائي حتى يبقى فائز واحد (+3 نقاط).\n"
            "• `/مافيا` — توزيع أدوار سري وإدارة الجولات والتصويت.\n"
            "• `/ريبلكا` — تحدي محاكاة ومطابقة الصيغة بدقة وسرعة (+2 نقطة).\n"
            "• `/قيفاواي` — إطلاق سحب جائزة بمدة وعدد فائزين عبر زر المشاركة.\n"
            "• `/العاب` — عرض قائمة الألعاب الكاملة.\n\n"
            "**3. نظام النقاط والترتيب:**\n"
            "• `.نقاطي` أو `/نقاطي` — عرض رصيدك.\n"
            "• `.توب` أو `/توب` — قائمة أعلى 10 متصدرين.\n\n"
            f"{CREDIT_LINE}"
        ),
        color=0x1E1F22,
    )
    await ctx.send(embed=embed)


@bot.command(name="نقاطي", aliases=["points"])
async def points_dot_cmd(ctx, member: discord.Member | None = None):
    target = member or ctx.author
    pts = get_points(ctx.guild.id, target.id)
    await ctx.send(f"رصيد {target.mention} من النقاط: **`{pts}`**\n{CREDIT_LINE}")


@bot.command(name="توب", aliases=["top"])
async def top_dot_cmd(ctx):
    top_users = get_leaderboard(ctx.guild.id, limit=10)
    if not top_users:
        await ctx.send(f"لا توجد نقاط مسجلة حالياً.\n{CREDIT_LINE}")
        return
    lines = [f"`#{i + 1}` <@{uid}> — **`{pts}` نقطة**" for i, (uid, pts) in enumerate(top_users)]
    embed = discord.Embed(
        title="أعلى المتصدرين",
        description="\n".join(lines) + f"\n\n{CREDIT_LINE}",
        color=0x1E1F22,
    )
    await ctx.send(embed=embed)


@app_commands.command(name="نقاطي", description="عرض رصيد نقاطك أو نقاط عضو آخر")
async def slash_points(interaction: discord.Interaction, عضو: discord.Member | None = None):
    target = عضو or interaction.user
    pts = get_points(interaction.guild.id, target.id)
    await interaction.response.send_message(f"رصيد {target.mention}: **`{pts}` نقطة**\n{CREDIT_LINE}", ephemeral=True)


@app_commands.command(name="توب", description="عرض قائمة أعلى 10 متصدرين في السيرفر")
async def slash_top(interaction: discord.Interaction):
    top_users = get_leaderboard(interaction.guild.id, limit=10)
    if not top_users:
        await interaction.response.send_message(f"لا توجد نقاط مسجلة حتى الآن.\n{CREDIT_LINE}", ephemeral=True)
        return
    lines = [f"`#{i + 1}` <@{uid}> — **`{pts}` نقطة**" for i, (uid, pts) in enumerate(top_users)]
    embed = discord.Embed(
        title="قائمة المتصدرين",
        description="\n".join(lines) + f"\n\n{CREDIT_LINE}",
        color=0x1E1F22,
    )
    await interaction.response.send_message(embed=embed)


bot.tree.add_command(slash_points)
bot.tree.add_command(slash_top)

TOKEN = os.getenv("TOKEN") or os.getenv("DISCORD_TOKEN")
if not TOKEN:
    raise RuntimeError("متغير البيئة TOKEN غير موجود في الخادم.")

bot.run(TOKEN)
