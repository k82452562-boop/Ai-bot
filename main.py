
import os
import discord
from discord.ext import commands
from database import init_db

intents = discord.Intents.default()
intents.members = True
intents.message_content = True

class TicketBot(commands.Bot):
    async def setup_hook(self):
        init_db()

        await self.load_extension("cogs.tickets")

        # حذف أوامر السلاش القديمة المسجلة عالمياً
        self.tree.clear_commands(guild=None)
        await self.tree.sync()

        print("Old global slash commands cleared.")

bot = TicketBot(command_prefix=".", intents=intents, help_command=None)

@bot.event
async def on_ready():
    print(f"Ticket bot online: {bot.user} ({bot.user.id})")

token = os.getenv("TOKEN") or os.getenv("DISCORD_TOKEN")
if not token:
    raise RuntimeError("Set TOKEN environment variable.")

bot.run(token)
