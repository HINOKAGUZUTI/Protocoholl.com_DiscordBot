import discord
from discord import app_commands
from db.user_db import get_top_users, get_user_with_rank


class RankGroup(app_commands.Group, name="rank", description="レートランキング"):
    @app_commands.command(name="top", description="レートランキング上位20名を表示する")
    async def top(self, interaction: discord.Interaction) -> None:
        users = get_top_users(20)
        if not users:
            await interaction.response.send_message("まだランキングにユーザーがいないよ", ephemeral=True)
            return

        embed = discord.Embed(title="レートランキング TOP20", color=discord.Color.gold())
        lines = "\n".join(
            f"{i + 1}位　{u.username}　**{u.rate}**"
            for i, u in enumerate(users)
        )
        embed.description = lines
        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="me", description="自分の順位とレートを確認する")
    async def me(self, interaction: discord.Interaction) -> None:
        result = get_user_with_rank(str(interaction.user.id))
        if result is None:
            await interaction.response.send_message(
                "まだランキングに登録されていないよ", ephemeral=True
            )
            return
        user, rank = result
        embed = discord.Embed(title="あなたのレート", color=discord.Color.blurple())
        embed.add_field(name="順位", value=f"{rank}位", inline=True)
        embed.add_field(name="レート", value=str(user.rate), inline=True)
        await interaction.response.send_message(embed=embed, ephemeral=True)
