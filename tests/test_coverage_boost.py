"""补充测试：覆盖 game_session.py 与 main.py 中尚未触达的分支。

所有用例使用内存桩，不依赖 AstrBot 宿主；后台定时器与延迟任务被替换为空操作，
避免测试结束后残留 pending task。
"""

from __future__ import annotations

import asyncio
import types

import pytest

from astrbot_plugin_blackjack import game_logic as gl_mod
from astrbot_plugin_blackjack import game_session as gs_mod
from astrbot_plugin_blackjack.game_logic import (
    CARDS_TEMPLATE,
    BlackjackStats,
    GamePhase,
    HandState,
    PlayerState,
    broadcast,
    payout,
    record_stat,
)
from astrbot_plugin_blackjack.game_session import GameSession
from astrbot_plugin_blackjack.main import BlackjackStar, register_star_instance
from astrbot_plugin_blackjack.models import BlackjackConfig
from tests.conftest import install_astrbot_stubs


class _DummyTask:
    """不真正调度协程的定时任务替身：关闭协程，避免 pending task 警告。"""

    def __init__(self, coro: object) -> None:
        close = getattr(coro, "close", None)
        if close:
            close()
        self.cancelled: bool = False

    def cancel(self) -> bool:
        self.cancelled = True
        return True

    def add_done_callback(self, callback: object) -> None:
        return None


@pytest.fixture
def no_bg_tasks(monkeypatch: pytest.MonkeyPatch) -> None:
    """将 game_session 模块内的 asyncio.create_task 替换为惰性替身。"""

    async def _no_sleep(delay: float) -> None:
        return None

    fake_asyncio = types.SimpleNamespace(
        create_task=lambda coro: _DummyTask(coro),
        sleep=_no_sleep,
        Task=asyncio.Task,
    )
    monkeypatch.setattr(gs_mod, "asyncio", fake_asyncio)


@pytest.fixture
def session(fake_context, no_bg_tasks) -> GameSession:
    """构造一个定时器不实际触发的会话，便于直接调用私有方法。"""
    cfg = BlackjackConfig(join_phase_timeout=3600, player_turn_timeout=3600)
    game = GameSession(fake_context, cfg, "channel-x")
    yield game
    game.destroy()


def make_player(
    user_id: str = "u1",
    username: str = "alice",
    bet: float = 100,
    cards: list[str] | None = None,
) -> PlayerState:
    """快速构造带一手牌的玩家。"""
    return PlayerState(
        user_id=user_id,
        username=username,
        platform="qq",
        bet=bet,
        hands=[HandState(cards=cards or [], bet=bet)],
    )


class RichEvent:
    """支持消息发送与读取发送者信息的事件替身。"""

    def __init__(
        self, session_id: str = "u1", name: str = "alice", platform: str = "qq"
    ) -> None:
        self.session_id = session_id
        self.result = None
        self.sent: list[object] = []
        self.name = name
        self.platform = platform

    def set_result(self, result) -> None:
        self.result = result

    def get_sender_name(self) -> str:
        return self.name

    def get_platform_id(self) -> str:
        return self.platform

    async def send(self, message_chain) -> None:
        self.sent.append(message_chain)


def make_broadcaster(seen: list[str]):
    """返回可注入的 broadcast 替身，记录所有广播文本。"""

    async def _record(msg: str) -> None:
        seen.append(msg)

    return _record


# ==================== game_logic.py 补充 ====================


@pytest.mark.asyncio
async def test_payout_non_positive(fake_sp) -> None:
    """非正数的赔付应直接跳过。"""
    await payout("u1", 0)
    await payout("u1", -5)
    assert fake_sp.store == {}


@pytest.mark.asyncio
async def test_record_stat_draw(fake_sp) -> None:
    """盈亏为零时记入平局。"""
    await record_stat("u1", "alice", 0)
    stat = BlackjackStats.from_dict(fake_sp.store["blackjack_stats_u1"])
    assert stat.draws == 1
    assert stat.total_profit == 0


@pytest.mark.asyncio
async def test_broadcast_logs(monkeypatch: pytest.MonkeyPatch) -> None:
    """广播走项目 logger，带上统一前缀。"""
    seen: list[str] = []
    monkeypatch.setattr(gl_mod.logger, "info", lambda msg: seen.append(msg))
    await broadcast("测试广播")
    assert seen == ["[Blackjack] 测试广播"]


# ==================== game_session.py 补充 ====================


@pytest.mark.asyncio
async def test_join_guards(session: GameSession) -> None:
    """未初始化 / 互斥中有序拒绝加入。"""
    assert "已经开始" in await session.join("u1", "alice", "qq", 100)

    await session.init(False)
    session._processing = True
    assert await session.join("u1", "alice", "qq", 100) == ""
    session._processing = False
    assert "加入成功" in await session.join("u1", "alice", "qq", 100)


@pytest.mark.asyncio
async def test_start_guards(session: GameSession) -> None:
    """开始阶段的三类前置校验。"""
    ok, err = await session.start()
    assert not ok and "不在准备阶段" in err

    await session.init(False)
    ok, err = await session.start()
    assert not ok and "没有玩家" in err

    await session.init(True)
    await session.join("u1", "alice", "qq", 100)
    ok, err = await session.start()
    assert not ok and "至少需要2人" in err


@pytest.mark.asyncio
async def test_start_insurance_path(session: GameSession, monkeypatch) -> None:
    """庄家明牌为 A 时进入保险阶段。"""
    cards = ["♥️5", "♥️A", "♣️7", "♠️5"]
    monkeypatch.setattr(session, "_draw_card", lambda: cards.pop(0))
    await session.init(False)
    await session.join("u1", "alice", "qq", 100)
    ok, _ = await session.start()
    assert ok
    assert session.phase == GamePhase.INSURANCE
    assert session.dealer_hand[0].endswith("A")


@pytest.mark.asyncio
async def test_action_insurance_paths(session: GameSession, fake_sp) -> None:
    """保险的阶段、余额、重复购买分支。"""
    await session.init(False)
    player = make_player()
    session.players = [player]

    assert await session.action_insurance("u1") == ""

    session.phase = GamePhase.INSURANCE
    fake_sp.store["blackjack_balance_u1"] = 10
    assert "余额不足" in await session.action_insurance("u1")

    fake_sp.store["blackjack_balance_u1"] = 1000
    assert "购买了保险" in await session.action_insurance("u1")
    assert player.hands[0].insurance == 50
    assert await session.action_insurance("u1") == ""


@pytest.mark.asyncio
async def test_action_surrender_paths(session: GameSession) -> None:
    """投降的阶段、玩家存在性与重复投降分支。"""
    await session.init(False)
    player = make_player()
    session.players = [player]

    assert await session.action_surrender("u1") == ""

    session.phase = GamePhase.SURRENDER
    assert await session.action_surrender("nobody") == ""
    assert "投降" in await session.action_surrender("u1")
    assert player.hands[0].is_surrendered
    assert player.hands[0].is_finished
    assert await session.action_surrender("u1") == ""


@pytest.mark.asyncio
async def test_action_guards(session: GameSession) -> None:
    """要牌/停牌在非本回合与互斥状态下的短路分支。"""
    await session.init(False)
    session.players = [make_player(cards=["♥️5", "♦️6"])]

    session._processing = True
    assert await session.action_hit("u1") == ""
    assert await session.action_stand("u1") == ""
    session._processing = False

    assert await session.action_hit("u1") == ""
    assert await session.action_stand("u1") == ""

    session.phase = GamePhase.PLAYER_TURN
    assert await session.action_hit("other") == ""
    assert await session.action_stand("other") == ""


@pytest.mark.asyncio
async def test_action_double_paths(session: GameSession, fake_sp) -> None:
    """加倍的 from_split、余额不足与成功分支。"""
    await session.init(False)
    player = make_player(cards=["♥️5", "♦️6"])
    session.players = [player]
    session.phase = GamePhase.PLAYER_TURN

    player.hands[0].from_split = True
    assert "分牌后" in await session.action_double("u1")
    player.hands[0].from_split = False

    fake_sp.store["blackjack_balance_u1"] = 10
    assert "余额不足" in await session.action_double("u1")

    fake_sp.store["blackjack_balance_u1"] = 1000
    assert "加倍" in await session.action_double("u1")
    assert player.hands[0].bet == 200
    assert player.hands[0].is_doubled
    assert len(player.hands[0].cards) == 3
    assert player.hands[0].is_finished


@pytest.mark.asyncio
async def test_action_split_paths(session: GameSession, fake_sp) -> None:
    """分牌的余额不足、普通对子与分 A 分支。"""
    await session.init(False)
    player = make_player(cards=["♥️5", "♦️5"])
    session.players = [player]
    session.phase = GamePhase.PLAYER_TURN

    fake_sp.store["blackjack_balance_u1"] = 10
    assert "余额不足" in await session.action_split("u1")

    fake_sp.store["blackjack_balance_u1"] = 1000
    assert "完成分牌" in await session.action_split("u1")
    assert len(player.hands) == 2
    assert not player.hands[0].is_finished
    assert all(hand.from_split for hand in player.hands)

    aces_player = make_player("u2", "bob", 100, ["♥️A", "♦️A"])
    session.players = [aces_player]
    assert "分A只发一张" in await session.action_split("u2")
    assert aces_player.hands[0].is_finished


@pytest.mark.asyncio
async def test_render_table_statuses(session: GameSession, monkeypatch) -> None:
    """牌桌渲染覆盖隐藏/亮底牌与各类手牌状态标记。"""
    seen: list[str] = []
    monkeypatch.setattr(gs_mod, "broadcast", make_broadcaster(seen))

    await session.init(False)
    player = make_player(cards=["♥️A", "♠️K"])
    hand = player.hands[0]
    hand.is_surrendered = True
    hand.is_doubled = True
    hand.insurance = 50
    hand.from_split = True
    session.players = [player]
    session.dealer_hand = ["♦️9", "♣️7"]

    session.phase = GamePhase.PLAYER_TURN
    await session._render_table("隐藏底牌")
    assert "🎴" in seen[-1]

    session.phase = GamePhase.SETTLEMENT
    await session._render_table("亮出底牌")
    assert "🏳️💰🛡️🔱" in seen[-1]


def test_draw_card_refills(session: GameSession) -> None:
    """空牌堆抽牌时自动重建并洗牌。"""
    session.deck = []
    card = session._draw_card()
    assert card in CARDS_TEMPLATE
    assert len(session.deck) == len(CARDS_TEMPLATE) * session.config.deck_count - 1


@pytest.mark.asyncio
async def test_process_turn_finished_and_bust(
    session: GameSession, monkeypatch
) -> None:
    """已完成手牌与爆牌自动推进到下一手。"""
    seen: list[str] = []
    monkeypatch.setattr(gs_mod, "broadcast", make_broadcaster(seen))

    await session.init(False)
    player = make_player(cards=["♥️A", "♠️K"])
    session.players = [player]
    session.phase = GamePhase.PLAYER_TURN

    # 初始 BJ：自动标记完成并推进
    await session._process_current_player_turn()
    assert player.hands[0].is_finished
    assert session.current_player_index == 1
    assert any("Blackjack" in msg for msg in seen)

    # 爆牌：广播并推进
    session.current_player_index = 0
    player.hands[0].cards = ["♥️K", "♦️Q", "♣️5"]
    player.hands[0].is_finished = False
    await session._process_current_player_turn()
    assert player.hands[0].is_finished
    assert any("爆牌" in msg for msg in seen)


@pytest.mark.asyncio
async def test_process_turn_normal_prompt(session: GameSession, monkeypatch) -> None:
    """正常回合广播可用动作，分牌场景提示手牌序号。"""
    seen: list[str] = []
    monkeypatch.setattr(gs_mod, "broadcast", make_broadcaster(seen))

    await session.init(False)
    player = make_player(cards=["♥️5", "♦️5"])
    session.players = [player]
    session.phase = GamePhase.PLAYER_TURN

    await session._process_current_player_turn()
    assert any("要牌" in msg and "分牌" in msg for msg in seen)

    player.hands.append(HandState(cards=["♣️8", "♠️9"], bet=100))
    player.current_hand_index = 1
    await session._process_current_player_turn()
    assert any("手牌 2/2" in msg for msg in seen)


@pytest.mark.asyncio
async def test_next_hand_or_player(session: GameSession) -> None:
    """多手牌时先切手牌，再切玩家。"""
    await session.init(False)
    player = make_player(cards=["♥️5", "♦️6"])
    player.hands.append(HandState(cards=["♣️8", "♠️9"], bet=100))
    session.players = [player]

    await session._next_hand_or_player()
    assert player.current_hand_index == 1

    await session._next_hand_or_player()
    assert session.current_player_index == 1


@pytest.mark.asyncio
async def test_auto_stand(session: GameSession, monkeypatch) -> None:
    """超时自动停牌。"""
    seen: list[str] = []
    monkeypatch.setattr(gs_mod, "broadcast", make_broadcaster(seen))

    await session.init(False)
    player = make_player(cards=["♥️5", "♦️6"])
    session.players = [player]
    session.phase = GamePhase.PLAYER_TURN

    await session._auto_stand("alice")
    assert any("超时" in msg for msg in seen)
    assert player.hands[0].is_finished


@pytest.mark.asyncio
async def test_start_dealer_turn_pvp(session: GameSession, monkeypatch) -> None:
    """PVP 无庄家，直接进入结算。"""
    await session.init(True)
    session.players = [
        make_player("u1", "alice", 100, ["♥️5", "♦️6"]),
        make_player("u2", "bob", 100, ["♣️8", "♠️9"]),
    ]
    await session._start_dealer_turn()
    assert session.phase == GamePhase.ENDED


@pytest.mark.asyncio
async def test_start_dealer_turn_draws_until_17(
    session: GameSession, monkeypatch
) -> None:
    """庄家点数低于 17 时持续补牌直到达标。"""
    seen: list[str] = []
    monkeypatch.setattr(gs_mod, "broadcast", make_broadcaster(seen))

    await session.init(False)
    session.players = [make_player(cards=["♥️5", "♦️6"])]
    session.dealer_hand = ["♣️5", "♠️6"]
    session.deck = ["♦️10", "♥️2", "♣️9"]

    await session._start_dealer_turn()
    assert any("庄家要牌" in msg for msg in seen)
    assert session.phase == GamePhase.ENDED


@pytest.mark.asyncio
async def test_join_timeout_no_players(session: GameSession, monkeypatch) -> None:
    """无人加入时取消游戏。"""
    seen: list[str] = []
    monkeypatch.setattr(gs_mod, "broadcast", make_broadcaster(seen))

    await session.init(False)
    await session._handle_join_timeout()
    assert session.phase == GamePhase.ENDED
    assert any("无人加入" in msg for msg in seen)


@pytest.mark.asyncio
async def test_join_timeout_pvp_refund(
    session: GameSession, fake_sp, monkeypatch
) -> None:
    """PVP 人数不足时退还注金。"""
    seen: list[str] = []
    monkeypatch.setattr(gs_mod, "broadcast", make_broadcaster(seen))

    await session.init(True)
    await session.join("u1", "alice", "qq", 100)
    await session._handle_join_timeout()
    assert fake_sp.store["blackjack_balance_u1"] == 1000
    assert session.phase == GamePhase.ENDED
    assert any("人数不足" in msg for msg in seen)


@pytest.mark.asyncio
async def test_join_timeout_auto_start(session: GameSession) -> None:
    """准备时间结束后自动发牌。"""
    await session.init(False)
    await session.join("u1", "alice", "qq", 100)
    await session._handle_join_timeout()
    # 庄家明牌随机，可能是 A 进保险阶段，否则进投降阶段
    assert session.phase in (GamePhase.SURRENDER, GamePhase.INSURANCE)


@pytest.mark.asyncio
async def test_refund_all(session: GameSession, fake_sp) -> None:
    """公共退注接口退还全部玩家注金。"""
    await session.init(False)
    await session.join("u1", "alice", "qq", 100)
    await session.join("u2", "bob", "qq", 200)
    await session.refund_all()
    assert fake_sp.store["blackjack_balance_u1"] == 1000
    assert fake_sp.store["blackjack_balance_u2"] == 1000


@pytest.mark.parametrize(
    "cards,dealer_cards,insurance,expected_balance",
    [
        (["♥️K", "♦️Q", "♣️5"], ["♦️9", "♣️7"], 0, 900),  # 玩家爆牌
        (["♥️A", "♠️K"], ["♦️A", "♣️K"], 0, 1000),  # 双方 BJ 平局
        (["♥️10", "♦️8"], ["♦️A", "♣️K"], 0, 900),  # 庄家 BJ
        (["♥️10", "♦️8"], ["♦️K", "♣️Q", "♠️5"], 0, 1100),  # 庄家爆牌
        (["♥️K", "♦️Q"], ["♦️9", "♣️7"], 0, 1100),  # 点数胜
        (["♥️10", "♦️8"], ["♦️9", "♣️9"], 0, 1000),  # 平局
        (["♥️10", "♦️7"], ["♦️9", "♣️9"], 0, 900),  # 点数败
        (["♥️A", "♠️K"], ["♦️A", "♣️K"], 50, 1150),  # 保险命中 BJ
        (["♥️10", "♦️8"], ["♦️9", "♣️9"], 50, 1000),  # 保险落空
    ],
)
@pytest.mark.asyncio
async def test_settle_pve_branches(
    session: GameSession,
    fake_sp,
    monkeypatch,
    cards: list[str],
    dealer_cards: list[str],
    insurance: float,
    expected_balance: float,
) -> None:
    """PVE 结算的爆牌、BJ、胜负平与保险分支。"""
    monkeypatch.setattr(gs_mod, "broadcast", make_broadcaster([]))

    await session.init(False)
    await session.join("u1", "alice", "qq", 100)
    player = session.players[0]
    player.hands[0].cards = cards
    player.hands[0].insurance = insurance
    session.dealer_hand = dealer_cards

    await session._settle_pve("📊 结算\n")
    assert fake_sp.store["blackjack_balance_u1"] == expected_balance
    assert session.phase == GamePhase.ENDED


@pytest.mark.asyncio
async def test_settle_pve_surrender(session: GameSession, fake_sp, monkeypatch) -> None:
    """投降返还一半注金。"""
    monkeypatch.setattr(gs_mod, "broadcast", make_broadcaster([]))

    await session.init(False)
    await session.join("u1", "alice", "qq", 100)
    session.players[0].hands[0].is_surrendered = True
    session.dealer_hand = ["♦️9", "♣️7"]

    await session._settle_pve("📊 结算\n")
    assert fake_sp.store["blackjack_balance_u1"] == 950


@pytest.mark.asyncio
async def test_settle_pvp_all_bust(session: GameSession, fake_sp, monkeypatch) -> None:
    """PVP 全员爆牌时系统收回注金。"""
    fake_sp.store.update(
        {
            "blackjack_balance_u1": 1000,
            "blackjack_balance_u2": 1000,
            "blackjack_balance_u3": 1000,
        }
    )

    seen: list[str] = []
    monkeypatch.setattr(gs_mod, "broadcast", make_broadcaster(seen))

    await session.init(True)
    session.players = [
        make_player("u1", "alice", 100, ["♥️K", "♦️Q", "♣️5"]),
        make_player("u2", "bob", 100, ["♠️K", "♣️Q", "♦️7"]),
    ]
    await session._settle_pvp("📊 ")
    assert any("全员爆牌" in msg for msg in seen)
    assert fake_sp.store["blackjack_balance_u1"] == 1000


@pytest.mark.asyncio
async def test_settle_pvp_surrender_and_winner(
    session: GameSession, fake_sp, monkeypatch
) -> None:
    """PVP 有人投降时，奖池由胜者独得。"""
    fake_sp.store.update(
        {
            "blackjack_balance_u1": 1000,
            "blackjack_balance_u2": 1000,
            "blackjack_balance_u3": 1000,
        }
    )

    seen: list[str] = []
    monkeypatch.setattr(gs_mod, "broadcast", make_broadcaster(seen))

    await session.init(True)
    surrender = make_player("u1", "alice", 100, ["♥️5", "♦️6"])
    surrender.hands[0].is_surrendered = True
    session.players = [
        surrender,
        make_player("u2", "bob", 100, ["♥️A", "♠️K"]),
        make_player("u3", "carol", 100, ["♣️10", "♦️8"]),
    ]
    await session._settle_pvp("📊 ")
    assert fake_sp.store["blackjack_balance_u1"] == 1050
    assert fake_sp.store["blackjack_balance_u2"] == 1250
    assert fake_sp.store["blackjack_balance_u3"] == 1000
    assert any("🏆" in msg for msg in seen)


@pytest.mark.asyncio
async def test_settle_pvp_tie(session: GameSession, fake_sp, monkeypatch) -> None:
    """PVP 平分时并列玩家各自拿回注金。"""
    fake_sp.store.update(
        {
            "blackjack_balance_u1": 1000,
            "blackjack_balance_u2": 1000,
            "blackjack_balance_u3": 1000,
        }
    )

    monkeypatch.setattr(gs_mod, "broadcast", make_broadcaster([]))

    await session.init(True)
    session.players = [
        make_player("u1", "alice", 100, ["♥️10", "♦️8"]),
        make_player("u2", "bob", 100, ["♣️10", "♠️8"]),
    ]
    await session._settle_pvp("📊 ")
    assert fake_sp.store["blackjack_balance_u1"] == 1100
    assert fake_sp.store["blackjack_balance_u2"] == 1100


# ==================== main.py 补充 ====================


@pytest.mark.asyncio
async def test_handle_message_joining(fake_context, no_bg_tasks) -> None:
    """加入阶段的下注与开始消息分发。"""
    install_astrbot_stubs()
    star = BlackjackStar(fake_context)
    event = RichEvent()
    await star.cmd_blackjack_create(event)

    await star.handle_message(event, "下注")
    assert event.sent == []

    await star.handle_message(event, "下注 100")
    assert any("加入成功" in chain.parts[0] for chain in event.sent)

    # 已有玩家后再开始，进入投降或保险阶段
    await star.handle_message(event, "开始")
    game = star.games[event.session_id]
    assert game.phase in (GamePhase.SURRENDER, GamePhase.INSURANCE)


@pytest.mark.asyncio
async def test_handle_message_start_error(fake_context, no_bg_tasks) -> None:
    """无人下注时开始会回包错误。"""
    install_astrbot_stubs()
    star = BlackjackStar(fake_context)
    event = RichEvent()
    await star.cmd_blackjack_create(event)
    await star.handle_message(event, "start")
    assert any("🚫" in chain.parts[0] for chain in event.sent)


@pytest.mark.asyncio
async def test_handle_message_insurance(fake_context, no_bg_tasks) -> None:
    """保险阶段的购买与跳过消息分发。"""
    install_astrbot_stubs()
    star = BlackjackStar(fake_context)
    event = RichEvent()
    await star.cmd_blackjack_create(event)
    game = star.games[event.session_id]
    game.phase = GamePhase.INSURANCE
    game.players = [make_player()]

    before = len(event.sent)
    await star.handle_message(event, "保险")
    assert len(event.sent) == before + 1
    assert "购买了保险" in event.sent[-1].parts[0]

    before = len(event.sent)
    await star.handle_message(event, "跳过")
    assert len(event.sent) == before


@pytest.mark.asyncio
async def test_handle_message_surrender(fake_context, no_bg_tasks) -> None:
    """投降阶段的投降与继续消息分发。"""
    install_astrbot_stubs()
    star = BlackjackStar(fake_context)
    event = RichEvent()
    await star.cmd_blackjack_create(event)
    game = star.games[event.session_id]
    game.phase = GamePhase.SURRENDER
    game.players = [make_player()]

    await star.handle_message(event, "投降")
    assert "投降" in event.sent[-1].parts[0]

    await star.handle_message(event, "继续")
    assert game.phase in (GamePhase.PLAYER_TURN, GamePhase.ENDED)


@pytest.mark.asyncio
async def test_handle_message_player_turn(fake_context, no_bg_tasks) -> None:
    """玩家回合的四种动作与非法玩家消息分发。"""
    install_astrbot_stubs()
    star = BlackjackStar(fake_context)
    event = RichEvent()
    await star.cmd_blackjack_create(event)
    game = star.games[event.session_id]
    game.phase = GamePhase.PLAYER_TURN
    game.players = [make_player(cards=["♥️5", "♦️6"])]

    await star.handle_message(event, "要牌")
    assert "要牌" in event.sent[-1].parts[0]

    await star.handle_message(event, "停牌")
    assert "停牌" in event.sent[-1].parts[0]

    await star.handle_message(event, "加倍")
    assert "加倍" in event.sent[-1].parts[0]

    game.players[0].hands[0].cards = ["♥️5", "♦️5"]
    await star.handle_message(event, "分牌")
    assert "分牌" in event.sent[-1].parts[0]

    before = len(event.sent)
    await star.handle_message(event, "要牌".replace("要", "其"))
    assert len(event.sent) == before

    other = RichEvent(session_id="other")
    await star.handle_message(other, "要牌")
    assert other.sent == []


@pytest.mark.asyncio
async def test_handle_message_no_game(fake_context) -> None:
    """没有进行中的游戏时消息被忽略。"""
    install_astrbot_stubs()
    star = BlackjackStar(fake_context)
    event = RichEvent()
    await star.handle_message(event, "下注 100")
    assert event.sent == []


@pytest.mark.asyncio
async def test_commands_with_data(fake_context, fake_sp) -> None:
    """已有战绩与排行榜数据时的命令回包。"""
    install_astrbot_stubs()
    star = BlackjackStar(fake_context)
    event = RichEvent()

    await star.cmd_blackjack_stats(event)
    assert "还没有玩过" in event.result.parts[0]

    await record_stat("u1", "alice", 100)
    await record_stat("u2", "bob", -50)
    await star.cmd_blackjack_stats(event)
    assert "alice" in event.result.parts[0]
    assert "胜率" in event.result.parts[0]

    await star.cmd_blackjack_rank(event, limit=1)
    assert "Top 1" in event.result.parts[0]
    assert "alice" in event.result.parts[0]

    await star.cmd_blackjack_rank(event, limit=30)
    assert "Top 2" in event.result.parts[0]


@pytest.mark.asyncio
async def test_command_create_duplicate_and_pvp(fake_context) -> None:
    """重复创建被拒绝，PVP 模式正确标注。"""
    install_astrbot_stubs()
    star = BlackjackStar(fake_context)
    event = RichEvent()
    await star.cmd_blackjack_create(event)

    duplicate = RichEvent()
    await star.cmd_blackjack_create(duplicate)
    assert "已有游戏" in duplicate.result.parts[0]

    pvp_event = RichEvent(session_id="pvp-channel")
    await star.cmd_blackjack_create(pvp_event, nodealer=True)
    assert "PVP" in pvp_event.result.parts[0]
    assert star.games["pvp-channel"].is_no_dealer_mode

    assert await star.get_session("pvp-channel") is star.games["pvp-channel"]
    assert await star.get_session("missing") is None


@pytest.mark.asyncio
async def test_force_end_without_game(fake_context) -> None:
    """没有游戏时强制结束给出提示。"""
    install_astrbot_stubs()
    star = BlackjackStar(fake_context)
    event = RichEvent()
    await star.cmd_blackjack_force_end(event)
    assert "没有进行中的游戏" in event.result.parts[0]


def test_register_star_instance(fake_context) -> None:
    """全局插件实例可被注册。"""
    install_astrbot_stubs()
    star = BlackjackStar(fake_context)
    register_star_instance(star)
    from astrbot_plugin_blackjack import main as main_module

    assert main_module.blackjack_star is star
