import discord
from discord import ui
from db.event_db import Event, add_participant, is_already_registered, count_participants
from db.user_db import get_user, register_users_if_not_exist, update_last_joined_at
from api.fortytwo import get_latest_pool_point_after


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
            for ev in events[:25]
        ]
        super().__init__(placeholder="参加するイベントを選んでね", options=options)
        self._event_map = {str(ev.id): ev for ev in events}

    async def callback(self, interaction: discord.Interaction) -> None:
        ev = self._event_map[self.values[0]]
        user_id = str(interaction.user.id)
        username = interaction.user.display_name

        # API 呼び出しがあるので先に defer する
        await interaction.response.defer(ephemeral=True)

        # 参加資格のバリデーション（ポイントチェックより先に弾く）
        if is_already_registered(ev.id, user_id):
            await interaction.followup.send(
                f"「{ev.name}」にはすでに参加登録済みだよ", ephemeral=True
            )
            return

        if ev.max_participants is not None and count_participants(ev.id) >= ev.max_participants:
            await interaction.followup.send(
                f"「{ev.name}」は満員だよ（上限 {ev.max_participants}人）", ephemeral=True
            )
            return

        # DB にユーザーがいなければ作成（last_joined_at = NULL）
        if get_user(user_id) is None:
            register_users_if_not_exist([(user_id, username)])

        user = get_user(user_id)
        after_iso = user.last_joined_at.isoformat() if user.last_joined_at else None

        # 42 API でポイント提供を確認
        try:
            latest_ts = await get_latest_pool_point_after(username, after_iso)
        except Exception as e:
            print(f"[42 API error] {type(e).__name__}: {e}")
            await interaction.followup.send(
                "42 API の確認中にエラーが発生したよ。管理者に連絡してね",
                ephemeral=True,
            )
            return

        if latest_ts is None:
            await interaction.followup.send(
                "プールへのポイント提供が確認できなかったよ。\n"
                "ポイントを提供してから再度試してね",
                ephemeral=True,
            )
            return

        # 全バリデーション通過後にタイムスタンプを更新
        update_last_joined_at(user_id, latest_ts)

        add_participant(
            event_id=ev.id,
            discord_user_id=user_id,
            username=username,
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
        await interaction.followup.send(embed=embed, ephemeral=True)


class JoinView(ui.View):
    def __init__(self, events: list[Event]):
        super().__init__(timeout=180)
        self.add_item(EventSelect(events))
