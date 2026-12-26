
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

        # مزامنة الأوامر الحالية وحذف الأوامر القديمة غير الموجودة بالكود
        synced = await self.tree.sync()
        print(f"Synced {len(synced)} slash commands.")

bot = TicketBot(command_prefix=".", intents=intents, help_command=None)

@bot.event
async def on_ready():
    print(f"Ticket bot online: {bot.user} ({bot.user.id})")

token = os.getenv("TOKEN") or os.getenv("DISCORD_TOKEN")
if not token:
    raise RuntimeError("Set TOKEN environment variable.")

bot.run(token)
