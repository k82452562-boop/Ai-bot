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
        super().__init__(command_prefix="-", intents=intents, help_command=None)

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
            "مرحباً بك. البوت يعمل ببريفكس **`-`** للألعاب الفردية وبأوامر **`/`** لألعاب السيرفر والقيفاواي:\n\n"
            "**1. العاب فردية (بالبريفكس `-`):**\n"
            "`-` زر | `-` اسرع | `-` فكك | `-` ادمج | `-` اعلام | `-` اعكس\n"
            "`-` حرف | `-` صحح | `-` ترتيب | `-` الوان | `-` ايموجي | `-` اكشف\n"
            "بالإضافة إلى `-قنبله` و `-حساب`.\n\n"
            "**2. العاب السيرفر والقيفاواي (بالسلاش `/` للأدمن ستريتر):**\n"
            "`/روليت` | `/xo` | `/مافيا` | `/كراسي` | `/حجرة` | `/نرد` | `/عجلة`\n"
            "`/hotxo` | `/غميضة` | `/ريبلكا` | `/خمن` | `/رسمة` | `/كلمة` | `/قيفاواي` | `/العاب`\n\n"
            "**3. النقاط والقواعد:**\n"
            "• يوجد كول داون **10 ثوانٍ** بين كل لعبة ولا تتكرر رسائل الألعاب.\n"
            "• `-نقاطي` / `/نقاطي` لعرض رصيدك، و `-توب` / `/توب` لعرض المتصدرين.\n\n"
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
