import discord
from discord import app_commands, ui
from datetime import datetime
from db.event_db import (
    insert_event, get_all_events, get_all_events_including_closed,
    get_events_by_organizer, get_participants_by_event,
    delete_event, close_event, get_closeable_events,
    get_closed_events_by_organizer, get_finished_events, get_event_results, Event,
)
from cogs.result import ResultEventSelectView

DATETIME_FORMAT = "%Y-%m-%d %H:%M"

# Discord TextInput label の上限は45文字
_LABELS = {
    "name":  ("イベント名",          "⚠ イベント名: スペースのみ不可"),
    "start": ("開始日時",            "⚠ 開始日時: 形式エラー"),
    "end":   ("終了日時",            "⚠ 終了日時: 開始より前 or 形式エラー"),
    "min_p": ("下限（省略=2）",      "⚠ 下限: 2以上の整数"),
    "max_p": ("上限（省略=無制限）", "⚠ 上限: 2以上かつ下限以上"),
}


def _label(key: str, has_error: bool) -> str:
    return _LABELS[key][1] if has_error else _LABELS[key][0]


class _RetryView(ui.View):
    def __init__(self, defaults: dict, field_errors: set):
        super().__init__(timeout=180)
        self._defaults = defaults
        self._field_errors = field_errors

    @ui.button(label="修正して再入力", style=discord.ButtonStyle.primary)
    async def retry(self, interaction: discord.Interaction, _button: ui.Button) -> None:
        await interaction.response.send_modal(
            EventModal(defaults=self._defaults, field_errors=self._field_errors)
        )


class EventModal(ui.Modal, title="イベントを登録"):
    def __init__(self, defaults: dict | None = None, field_errors: set | None = None):
        super().__init__()
        d = defaults or {}
        e = field_errors or set()

        self.event_name_input = ui.TextInput(
            label=_label("name", "name" in e),
            placeholder="コイントス",
            default=d.get("name", ""),
            max_length=100,
        )
        self.start_input = ui.TextInput(
            label=_label("start", "start" in e),
            placeholder="2026-05-04 12:00",
            default=d.get("start", ""),
        )
        self.end_input = ui.TextInput(
            label=_label("end", "end" in e),
            placeholder="2026-05-04 14:00",
            default=d.get("end", ""),
        )
        self.min_p_input = ui.TextInput(
            label=_label("min_p", "min_p" in e),
            required=False,
            default=d.get("min_p", "2"),
            max_length=4,
        )
        self.max_p_input = ui.TextInput(
            label=_label("max_p", "max_p" in e),
            required=False,
            default=d.get("max_p", ""),
            max_length=4,
        )
        for item in (
            self.event_name_input,
            self.start_input,
            self.end_input,
            self.min_p_input,
            self.max_p_input,
        ):
            self.add_item(item)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        field_errors: set[str] = set()

        name_val = self.event_name_input.value.strip()
        if name_val == "":
            field_errors.add("name")

        start_dt = end_dt = None
        try:
            start_dt = datetime.strptime(self.start_input.value, DATETIME_FORMAT)
        except ValueError:
            field_errors.add("start")

        try:
            end_dt = datetime.strptime(self.end_input.value, DATETIME_FORMAT)
        except ValueError:
            field_errors.add("end")

        if start_dt and end_dt and end_dt <= start_dt:
            field_errors.add("end")

        min_val = 2
        if self.min_p_input.value.strip():
            try:
                min_val = int(self.min_p_input.value)
                if min_val < 2:
                    field_errors.add("min_p")
            except ValueError:
                field_errors.add("min_p")

        max_val: int | None = None
        if self.max_p_input.value.strip():
            try:
                max_val = int(self.max_p_input.value)
                if max_val < 2 or max_val < min_val:
                    field_errors.add("max_p")
            except ValueError:
                field_errors.add("max_p")

        if field_errors:
            defaults = {
                "name":  self.event_name_input.value,
                "start": self.start_input.value,
                "end":   self.end_input.value,
                "min_p": self.min_p_input.value,
                "max_p": self.max_p_input.value,
            }
            error_lines = [f"・{_LABELS[k][1].lstrip('⚠ ')}" for k in field_errors]
            view = _RetryView(defaults=defaults, field_errors=field_errors)
            await interaction.response.send_message(
                "入力内容にエラーがあります：\n" + "\n".join(error_lines),
                view=view,
                ephemeral=True,
            )
            return

        insert_event(
            name=name_val,
            organizer=interaction.user.display_name,
            min_participants=min_val,
            max_participants=max_val,
            scheduled_start=start_dt,
            scheduled_end=end_dt,
        )

        cap = f"{min_val}〜{max_val if max_val else '∞'}人"
        embed = discord.Embed(title="イベントを登録したよ！", color=discord.Color.green())
        embed.add_field(name="イベント名", value=name_val, inline=False)
        embed.add_field(name="主催者", value=interaction.user.display_name, inline=True)
        embed.add_field(name="参加人数", value=cap, inline=True)
        embed.add_field(
            name="日時",
            value=(
                f"{start_dt.strftime('%Y/%m/%d %H:%M')} 〜 "
                f"{end_dt.strftime('%H:%M')}"
            ),
            inline=False,
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)


_STATUS_LABEL = {"open": "受付中", "closed": "受付終了", "finished": "結果入力済み"}
_STATUS_COLOR = {
    "open":     discord.Color.blurple(),
    "closed":   discord.Color.dark_grey(),
    "finished": discord.Color.gold(),
}


def _build_participants_embed(ev: Event) -> discord.Embed:
    participants = get_participants_by_event(ev.id)
    cap = f"{ev.min_participants}〜{ev.max_participants if ev.max_participants else '∞'}人"
    embed = discord.Embed(
        title=f"#{ev.id}　{ev.name}",
        color=_STATUS_COLOR.get(ev.status, discord.Color.dark_grey()),
    )
    status_label = _STATUS_LABEL.get(ev.status, ev.status)
    embed.add_field(name="ステータス", value=status_label, inline=False)
    embed.add_field(name="日時", value=f"{ev.scheduled_start.strftime('%Y/%m/%d %H:%M')} 〜 {ev.scheduled_end.strftime('%H:%M')}", inline=False)
    embed.add_field(name="参加人数枠", value=cap, inline=True)
    embed.add_field(name="登録済み", value=f"{len(participants)}人", inline=True)
    if participants:
        names = "\n".join(
            f"{i+1}. {p.username}　({p.joined_at.strftime('%m/%d %H:%M')} 登録)"
            for i, p in enumerate(participants)
        )
        embed.add_field(name="参加者", value=names, inline=False)
    else:
        embed.add_field(name="参加者", value="まだいないよ", inline=False)

    if ev.status == "finished":
        results = get_event_results(ev.id)
        if results:
            lines = "\n".join(f"{rank}位　{username}" for username, rank in results)
            embed.add_field(name="結果", value=lines, inline=False)

    return embed


def _build_results_embed(ev: Event) -> discord.Embed:
    results = get_event_results(ev.id)
    embed = discord.Embed(
        title=f"🏆　{ev.name}　結果",
        color=discord.Color.gold(),
    )
    embed.add_field(
        name="日時",
        value=f"{ev.scheduled_start.strftime('%Y/%m/%d %H:%M')} 〜 {ev.scheduled_end.strftime('%H:%M')}",
        inline=False,
    )
    embed.add_field(name="主催者", value=ev.organizer, inline=True)
    if results:
        lines = "\n".join(f"{rank}位　{username}" for username, rank in results)
        embed.add_field(name="順位", value=lines, inline=False)
    return embed


class _ConfirmDeleteView(ui.View):
    def __init__(self, ev: Event):
        super().__init__(timeout=60)
        self._ev = ev

    @ui.button(label="削除する", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction: discord.Interaction, _button: ui.Button) -> None:
        delete_event(self._ev.id)
        await interaction.response.send_message(
            f"「{self._ev.name}」を削除したよ", ephemeral=True
        )

    @ui.button(label="キャンセル", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, _button: ui.Button) -> None:
        await interaction.response.send_message("キャンセルしたよ", ephemeral=True)


class _DeleteView(ui.View):
    def __init__(self, ev: Event):
        super().__init__(timeout=180)
        self._ev = ev

    @ui.button(label="このイベントを削除", style=discord.ButtonStyle.danger)
    async def delete(self, interaction: discord.Interaction, _button: ui.Button) -> None:
        await interaction.response.send_message(
            f"「{self._ev.name}」を本当に削除しますか？",
            view=_ConfirmDeleteView(self._ev),
            ephemeral=True,
        )


class _ManageSelect(ui.Select):
    def __init__(self, events: list[Event]):
        options = [discord.SelectOption(label="全て表示", value="all", description="全イベントの参加者を表示")]
        options += [
            discord.SelectOption(
                label=ev.name[:100],
                value=str(ev.id),
                description=f"{ev.scheduled_start.strftime('%Y/%m/%d %H:%M')} 〜 {ev.scheduled_end.strftime('%H:%M')}"[:100],
            )
            for ev in events[:24]  # "全て表示" 分を引いた上限
        ]
        super().__init__(placeholder="イベントを選んでね", options=options)
        self._events = events

    async def callback(self, interaction: discord.Interaction) -> None:
        if self.values[0] == "all":
            embeds = [_build_participants_embed(ev) for ev in self._events]
            await interaction.response.send_message(embeds=embeds[:10], ephemeral=True)
        else:
            ev = next(e for e in self._events if str(e.id) == self.values[0])
            await interaction.response.send_message(
                embed=_build_participants_embed(ev),
                view=_DeleteView(ev),
                ephemeral=True,
            )


class _ManageView(ui.View):
    def __init__(self, events: list[Event]):
        super().__init__(timeout=180)
        self.add_item(_ManageSelect(events))


class _ConfirmCloseView(ui.View):
    def __init__(self, ev: Event):
        super().__init__(timeout=60)
        self._ev = ev

    @ui.button(label="受付を終了する", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction: discord.Interaction, _button: ui.Button) -> None:
        close_event(self._ev.id)
        await interaction.response.send_message(
            f"「{self._ev.name}」の受付を終了したよ", ephemeral=True
        )

    @ui.button(label="キャンセル", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, _button: ui.Button) -> None:
        await interaction.response.send_message("キャンセルしたよ", ephemeral=True)


class _CloseSelect(ui.Select):
    def __init__(self, events: list[Event]):
        options = [
            discord.SelectOption(
                label=ev.name[:100],
                value=str(ev.id),
                description=(
                    f"{ev.scheduled_start.strftime('%Y/%m/%d %H:%M')} 〜 "
                    f"{ev.scheduled_end.strftime('%H:%M')}　"
                    f"参加: {ev.min_participants}人以上"
                )[:100],
            )
            for ev in events[:25]
        ]
        super().__init__(placeholder="受付を終了するイベントを選んでね", options=options)
        self._event_map = {str(ev.id): ev for ev in events}

    async def callback(self, interaction: discord.Interaction) -> None:
        ev = self._event_map[self.values[0]]
        await interaction.response.send_message(
            f"「{ev.name}」の受付を本当に終了しますか？",
            view=_ConfirmCloseView(ev),
            ephemeral=True,
        )


class _CloseView(ui.View):
    def __init__(self, events: list[Event]):
        super().__init__(timeout=180)
        self.add_item(_CloseSelect(events))


class _ResultsSelect(ui.Select):
    def __init__(self, events: list[Event]):
        options = [
            discord.SelectOption(
                label=ev.name[:100],
                value=str(ev.id),
                description=ev.scheduled_start.strftime("%Y/%m/%d %H:%M")[:100],
            )
            for ev in events[:25]
        ]
        super().__init__(placeholder="結果を表示するイベントを選んでね", options=options)
        self._event_map = {str(ev.id): ev for ev in events}

    async def callback(self, interaction: discord.Interaction) -> None:
        ev = self._event_map[self.values[0]]
        await interaction.response.send_message(embed=_build_results_embed(ev))


class _ResultsView(ui.View):
    def __init__(self, events: list[Event]):
        super().__init__(timeout=180)
        self.add_item(_ResultsSelect(events))


class EventGroup(app_commands.Group, name="event", description="イベント管理"):
    @app_commands.command(name="add", description="イベントを登録する")
    async def add(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(EventModal())

    @app_commands.command(name="result", description="イベントの結果を表示する")
    async def result(self, interaction: discord.Interaction) -> None:
        events = get_finished_events()
        if not events:
            await interaction.response.send_message("結果が入力済みのイベントはないよ", ephemeral=True)
            return
        await interaction.response.send_message(
            "結果を表示するイベントを選んでね",
            view=_ResultsView(events),
            ephemeral=True,
        )

    @app_commands.command(name="manage", description="自分のイベントの参加者を確認する")
    async def manage(self, interaction: discord.Interaction) -> None:
        events = get_events_by_organizer(interaction.user.display_name)
        if not events:
            await interaction.response.send_message("あなたが立てたイベントはないよ", ephemeral=True)
            return
        await interaction.response.send_message(
            "確認するイベントを選んでね",
            view=_ManageView(events),
            ephemeral=True,
        )

    @app_commands.command(name="close", description="受付を終了する（主催者かつ下限人数を満たしたイベントのみ）")
    async def close(self, interaction: discord.Interaction) -> None:
        events = get_closeable_events(interaction.user.display_name)
        if not events:
            await interaction.response.send_message(
                "受付を終了できるイベントがないよ\n（条件: 自分が主催 かつ 下限人数を満たしている）",
                ephemeral=True,
            )
            return
        await interaction.response.send_message(
            "受付を終了するイベントを選んでね",
            view=_CloseView(events),
            ephemeral=True,
        )

    @app_commands.command(name="history", description="受付終了済みを含む全イベントを表示する")
    async def history(self, interaction: discord.Interaction) -> None:
        events = get_all_events_including_closed()
        if not events:
            await interaction.response.send_message("イベントがまだないよ", ephemeral=True)
            return

        embed = discord.Embed(title="全イベント履歴", color=discord.Color.greyple())
        for ev in events:
            cap = f"{ev.min_participants}〜{ev.max_participants if ev.max_participants else '∞'}人"
            status_label = _STATUS_LABEL.get(ev.status, ev.status)
            embed.add_field(
                name=f"#{ev.id}　{ev.name}　[{status_label}]",
                value=(
                    f"主催: {ev.organizer}\n"
                    f"日時: {ev.scheduled_start.strftime('%Y/%m/%d %H:%M')} 〜 "
                    f"{ev.scheduled_end.strftime('%H:%M')}\n"
                    f"参加人数: {cap}"
                ),
                inline=False,
            )
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="finish", description="イベントを完了させ結果を入力する（主催者のみ）")
    async def finish(self, interaction: discord.Interaction) -> None:
        events = get_closed_events_by_organizer(interaction.user.display_name)
        if not events:
            await interaction.response.send_message(
                "結果を入力できるイベントがないよ（条件: 自分が主催 かつ 受付終了済み）",
                ephemeral=True,
            )
            return
        await interaction.response.send_message(
            "結果を入力するイベントを選んでね",
            view=ResultEventSelectView(events),
            ephemeral=True,
        )

    @app_commands.command(name="list", description="登録済みイベントの一覧を表示する")
    async def list_events(self, interaction: discord.Interaction) -> None:
        events = get_all_events()
        if not events:
            await interaction.response.send_message(
                "登録されているイベントはないよ", ephemeral=True
            )
            return

        embed = discord.Embed(title="イベント一覧", color=discord.Color.blue())
        for ev in events:
            cap = f"{ev.min_participants}〜{ev.max_participants if ev.max_participants else '∞'}人"
            embed.add_field(
                name=f"#{ev.id}　{ev.name}",
                value=(
                    f"主催: {ev.organizer}\n"
                    f"日時: {ev.scheduled_start.strftime('%Y/%m/%d %H:%M')} 〜 "
                    f"{ev.scheduled_end.strftime('%H:%M')}\n"
                    f"参加人数: {cap}"
                ),
                inline=False,
            )
        await interaction.response.send_message(embed=embed)
