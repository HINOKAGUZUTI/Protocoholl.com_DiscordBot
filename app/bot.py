import discord
from discord import app_commands
import os
from dotenv import load_dotenv
from db.init_db import init_db
from cogs.event import EventGroup

load_dotenv()

TOKEN = os.getenv("DISCORD_TOKEN")
GUILD_ID = os.getenv("DISCORD_GUILD_ID")

intents = discord.Intents.default()
client = discord.Client(intents=intents)
tree = app_commands.CommandTree(client)

guild = discord.Object(id=int(GUILD_ID)) if GUILD_ID else None

tree.add_command(EventGroup(), guild=guild)


@tree.command(name="hello", description="挨拶するよ！", guild=guild)
async def hello(interaction: discord.Interaction):
    await interaction.response.send_message("こんにちは！Botが動いてるよ 👋")


@tree.command(name="join", description="参加コマンド", guild=guild)
async def join(interaction: discord.Interaction):
    user = interaction.user
    await interaction.response.send_message(f"{user.name} が参加したよ！")


@client.event
async def on_ready():
    init_db()
    await tree.sync(guild=guild)
    print(f"Logged in as {client.user} (ID: {client.user.id})")
    print("Slash commands synced. /hello が使えるよ！")


client.run(TOKEN)
