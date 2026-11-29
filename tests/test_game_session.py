"""GameSession 核心流程单测（使用 FakeSP 与确定性牌堆）。"""

import pytest

from astrbot_plugin_blackjack.game_logic import GamePhase, HandState, PlayerState
from astrbot_plugin_blackjack.game_session import GameSession
from astrbot_plugin_blackjack.models import BlackjackConfig


@pytest.fixture
def session(fake_context):
    cfg = BlackjackConfig(join_phase_timeout=3600, player_turn_timeout=3600)
    game = GameSession(fake_context, cfg, "channel-1")
    yield game
    game.destroy()


@pytest.mark.asyncio
async def test_init_and_join(session, fake_sp):
    await session.init(is_no_dealer=False)
    assert session.phase == GamePhase.JOINING

    msg = await session.join("u1", "alice", "qq", 100)
    assert "加入成功" in msg
    assert len(session.players) == 1
    assert fake_sp.store["blackjack_balance_u1"] == 900

    assert "已经加入" in await session.join("u1", "alice", "qq", 100)
    assert "最低下注" in await session.join("u2", "bob", "qq", 1)
    assert "余额不足" in await session.join("u2", "bob", "qq", 5000)


@pytest.mark.asyncio
async def test_pvp_requires_two_players(session):
    await session.init(is_no_dealer=True)
    await session.join("u1", "alice", "qq", 100)
    ok, err = await session.start()
    assert not ok and "至少" in err


@pytest.mark.asyncio
async def test_start_deals_cards(session):
    await session.init(is_no_dealer=False)
    await session.join("u1", "alice", "qq", 100)
    # 关闭 timer，避免 start 里 0.5s sleep 后残留定时任务。
    session._set_timer = lambda *a, **k: None
    ok, _ = await session.start()
    assert ok
    assert len(session.players[0].hands[0].cards) == 2
    assert len(session.dealer_hand) == 2


@pytest.mark.asyncio
async def test_hit_and_stand(session):
    await session.init(is_no_dealer=False)
    await session.join("u1", "alice", "qq", 100)
    session._set_timer = lambda *a, **k: None
    await session.start()

    session.phase = GamePhase.PLAYER_TURN
    hand = session.players[0].hands[0]
    hand.cards = ["♥️5", "♦️6"]
    hand.is_finished = False

    msg = await session.action_hit("u1")
    assert "要牌" in msg
    assert len(hand.cards) == 3

    hand.cards = ["♥️5", "♦️6"]
    msg = await session.action_stand("u1")
    assert "停牌" in msg
    assert hand.is_finished


@pytest.mark.asyncio
async def test_double_and_split_guards(session, fake_sp):
    await session.init(is_no_dealer=False)
    await session.join("u1", "alice", "qq", 100)
    session.phase = GamePhase.PLAYER_TURN

    hand = session.players[0].hands[0]
    hand.cards = ["♥️5"]
    assert "首轮" in await session.action_double("u1")

    hand.cards = ["♥️5", "♦️6"]
    assert not session._check_can_split(session.players[0])

    hand.cards = ["♥️5", "♦️5"]
    assert session._check_can_split(session.players[0])


@pytest.mark.asyncio
async def test_settle_pve_with_blackjack(session, fake_sp):
    await session.init(is_no_dealer=False)
    await session.join("u1", "alice", "qq", 100)
    player = session.players[0]
    player.hands = [HandState(cards=["♥️A", "♠️K"], bet=100)]
    session.dealer_hand = ["♦️9", "♣️7"]

    await session._settle_pve("📊 结算\n")
    assert fake_sp.store["blackjack_balance_u1"] == 900 + 250
    assert session.phase == GamePhase.ENDED
