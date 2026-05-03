import discord
from discord import ui
from db.event_db import Event, add_participant, is_already_registered, count_participants


class EventSelect(ui.Select):
    def __init__(self, events: list[Event]):
        options = [
            discord.SelectOption(
                label=ev.name[:100],
                value=str(ev.id),
                description=(
                    f"{ev.scheduled_start.strftime('%Y/%m/%d %H:%M')} 〜 "
                    f"{ev.scheduled_end.strftime('%H:%M')}　"
                    f"{ev.min_participants}〜{ev.max_participants or '∞'}人"
                )[:100],
            )
            for ev in events[:25]  # Discord Select は最大25件
        ]
        super().__init__(placeholder="参加するイベントを選んでね", options=options)
        self._event_map = {str(ev.id): ev for ev in events}

    async def callback(self, interaction: discord.Interaction) -> None:
        ev = self._event_map[self.values[0]]
        user_id = str(interaction.user.id)

        if is_already_registered(ev.id, user_id):
            await interaction.response.send_message(
                f"「{ev.name}」にはすでに参加登録済みだよ", ephemeral=True
            )
            return

        if ev.max_participants is not None and count_participants(ev.id) >= ev.max_participants:
            await interaction.response.send_message(
                f"「{ev.name}」は満員だよ（上限 {ev.max_participants}人）", ephemeral=True
            )
            return

        add_participant(
            event_id=ev.id,
            discord_user_id=user_id,
            username=interaction.user.name,
        )
        cap = f"{ev.min_participants}〜{ev.max_participants if ev.max_participants else '∞'}人"
        embed = discord.Embed(title="イベントに参加登録したよ！", color=discord.Color.green())
        embed.add_field(name="イベント名", value=ev.name, inline=False)
        embed.add_field(name="主催者", value=ev.organizer, inline=True)
        embed.add_field(name="参加人数", value=cap, inline=True)
        embed.add_field(
            name="日時",
            value=(
                f"{ev.scheduled_start.strftime('%Y/%m/%d %H:%M')} 〜 "
                f"{ev.scheduled_end.strftime('%H:%M')}"
            ),
            inline=False,
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)


class JoinView(ui.View):
    def __init__(self, events: list[Event]):
        super().__init__(timeout=180)
        self.add_item(EventSelect(events))
