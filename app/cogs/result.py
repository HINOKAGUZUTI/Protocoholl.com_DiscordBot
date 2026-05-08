import discord
from discord import ui
from db.event_db import (
    Event, Participant,
    get_closed_events_by_organizer,
    get_participants_by_event,
    has_results,
    save_event_results,
)
from db.user_db import register_users_if_not_exist, get_rates, calc_pairwise_elo, update_rates

PAGE_SIZE = 5


# ── モーダル ──────────────────────────────────────────

class ResultModal(ui.Modal):
    def __init__(
        self,
        event: Event,
        all_participants: list[Participant],
        accumulated: dict[str, tuple[str, int]],
        page: int,
    ):
        page_participants = all_participants[page * PAGE_SIZE : (page + 1) * PAGE_SIZE]
        total_pages = (len(all_participants) + PAGE_SIZE - 1) // PAGE_SIZE
        super().__init__(title=f"順位入力 ({page + 1}/{total_pages})")

        self._event = event
        self._all_participants = all_participants
        self._accumulated = accumulated
        self._page = page
        self._page_participants = page_participants

        self._inputs: list[ui.TextInput] = []
        for p in page_participants:
            inp = ui.TextInput(label=p.username[:45], placeholder="1", max_length=3)
            self._inputs.append(inp)
            self.add_item(inp)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        errors: list[str] = []
        new_results: dict[str, tuple[str, int]] = {}

        total = len(self._all_participants)
        for p, inp in zip(self._page_participants, self._inputs):
            try:
                rank = int(inp.value.strip())
                if rank < 1 or rank > total:
                    errors.append(f"{p.username}: 1〜{total} の整数を入力してください")
                else:
                    new_results[p.discord_user_id] = (p.username, rank)
            except ValueError:
                errors.append(f"{p.username}: 数字を入力してください")

        if errors:
            view = _RetryPageView(
                event=self._event,
                all_participants=self._all_participants,
                accumulated=self._accumulated,
                page=self._page,
            )
            await interaction.response.send_message(
                "入力にエラーがあります：\n" + "\n".join(f"・{e}" for e in errors),
                view=view,
                ephemeral=True,
            )
            return

        accumulated = {**self._accumulated, **new_results}
        next_page = self._page + 1

        if next_page * PAGE_SIZE < len(self._all_participants):
            remaining = len(self._all_participants) - next_page * PAGE_SIZE
            next_count = min(PAGE_SIZE, remaining)
            view = _ContinueView(
                event=self._event,
                all_participants=self._all_participants,
                accumulated=accumulated,
                page=next_page,
            )
            await interaction.response.send_message(
                f"入力済み: {len(accumulated)}/{len(self._all_participants)}人　次の {next_count} 人を入力してね",
                view=view,
                ephemeral=True,
            )
        else:
            save_event_results(self._event.id, accumulated)

            # ユーザー登録（未登録なら rate=1000 で追加）
            register_users_if_not_exist(
                [(uid, username) for uid, (username, _) in accumulated.items()]
            )

            # レーティング更新
            current_rates = get_rates(list(accumulated.keys()))
            rate_changes = calc_pairwise_elo(accumulated, current_rates)
            update_rates(rate_changes)

            # 結果 embed
            sorted_results = sorted(
                accumulated.items(), key=lambda x: x[1][1]
            )
            embed = discord.Embed(
                title=f"「{self._event.name}」結果入力完了",
                color=discord.Color.gold(),
            )
            for uid, (username, rank) in sorted_results:
                change = rate_changes[uid]
                sign = "+" if change >= 0 else ""
                new_rate = current_rates[uid] + change
                embed.add_field(
                    name=f"{rank}位　{username}",
                    value=f"{new_rate}  ({sign}{change})",
                    inline=False,
                )
            await interaction.response.send_message(embed=embed, ephemeral=True)


# ── View ──────────────────────────────────────────────

class _RetryPageView(ui.View):
    def __init__(self, event: Event, all_participants: list[Participant],
                 accumulated: dict, page: int):
        super().__init__(timeout=180)
        self._event = event
        self._all_participants = all_participants
        self._accumulated = accumulated
        self._page = page

    @ui.button(label="やり直す", style=discord.ButtonStyle.primary)
    async def retry(self, interaction: discord.Interaction, _button: ui.Button) -> None:
        await interaction.response.send_modal(
            ResultModal(self._event, self._all_participants, self._accumulated, self._page)
        )


class _ContinueView(ui.View):
    def __init__(self, event: Event, all_participants: list[Participant],
                 accumulated: dict, page: int):
        super().__init__(timeout=180)
        self._event = event
        self._all_participants = all_participants
        self._accumulated = accumulated
        self._page = page

    @ui.button(label="次の5人を入力", style=discord.ButtonStyle.primary)
    async def next_page(self, interaction: discord.Interaction, _button: ui.Button) -> None:
        await interaction.response.send_modal(
            ResultModal(self._event, self._all_participants, self._accumulated, self._page)
        )


class _ResultStartView(ui.View):
    def __init__(self, event: Event, participants: list[Participant]):
        super().__init__(timeout=180)
        self._event = event
        self._participants = participants

    @ui.button(label="順位を入力する", style=discord.ButtonStyle.primary)
    async def start(self, interaction: discord.Interaction, _button: ui.Button) -> None:
        await interaction.response.send_modal(
            ResultModal(self._event, self._participants, {}, page=0)
        )


class _ResultEventSelect(ui.Select):
    def __init__(self, events: list[Event]):
        options = [
            discord.SelectOption(
                label=ev.name[:100],
                value=str(ev.id),
                description=ev.scheduled_start.strftime("%Y/%m/%d %H:%M")[:100],
            )
            for ev in events[:25]
        ]
        super().__init__(placeholder="結果を入力するイベントを選んでね", options=options)
        self._event_map = {str(ev.id): ev for ev in events}

    async def callback(self, interaction: discord.Interaction) -> None:
        ev = self._event_map[self.values[0]]

        if has_results(ev.id):
            await interaction.response.send_message(
                f"「{ev.name}」はすでに結果が入力済みだよ", ephemeral=True
            )
            return

        participants = get_participants_by_event(ev.id)
        if not participants:
            await interaction.response.send_message(
                f"「{ev.name}」に参加者がいないよ", ephemeral=True
            )
            return

        embed = discord.Embed(title=f"「{ev.name}」参加者一覧", color=discord.Color.blurple())
        names = "\n".join(f"{i+1}. {p.username}" for i, p in enumerate(participants))
        embed.add_field(name=f"参加者 {len(participants)}人", value=names, inline=False)

        await interaction.response.send_message(
            embed=embed,
            view=_ResultStartView(ev, participants),
            ephemeral=True,
        )


class ResultEventSelectView(ui.View):
    def __init__(self, events: list[Event]):
        super().__init__(timeout=180)
        self.add_item(_ResultEventSelect(events))
