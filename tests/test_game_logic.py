"""game_logic.py 的纯逻辑单测。"""

import pytest

from astrbot_plugin_blackjack.game_logic import (
    BlackjackStats,
    calc_score,
    charge,
    get_card_rank,
    get_card_value,
    is_blackjack,
    payout,
    record_stat,
)
from astrbot_plugin_blackjack.models import BlackjackConfig
from astrbot_plugin_blackjack.game_logic import HandState


@pytest.mark.parametrize(
    "cards,expected",
    [
        (["♥️A", "♥️K"], 21),
        (["♥️A", "♦️9"], 20),
        (["♥️A", "♦️A", "♣️9"], 21),
        (["♥️10", "♦️Q", "♣️2"], 22),
        (["♥️5", "♦️6", "♣️7"], 18),
        ([], 0),
    ],
)
def test_calc_score(cards, expected):
    assert calc_score(cards) == expected


@pytest.mark.parametrize(
    "card,rank,value",
    [
        ("♥️A", "A", 11),
        ("♦️10", "0", 10),
        ("♣️K", "K", 10),
        ("♠️7", "7", 7),
    ],
)
def test_card_rank_and_value(card, rank, value):
    assert get_card_rank(card) == rank
    assert get_card_value(card) == value


def test_is_blackjack():
    assert is_blackjack(HandState(cards=["♥️A", "♠️K"]))
    assert not is_blackjack(HandState(cards=["♥️A", "♠️K", "♣️2"]))
    assert not is_blackjack(HandState(cards=["♥️A", "♠️K"], from_split=True))


@pytest.mark.asyncio
async def test_charge_and_payout(fake_sp):
    assert await charge("u1", 100)
    assert fake_sp.store["blackjack_balance_u1"] == 900
    assert not await charge("u1", 1000)
    await payout("u1", 50)
    assert fake_sp.store["blackjack_balance_u1"] == 950


@pytest.mark.asyncio
async def test_record_stat(fake_sp):
    await record_stat("u1", "alice", 100)
    await record_stat("u1", "alice", -50)
    stat = BlackjackStats.from_dict(fake_sp.store["blackjack_stats_u1"])
    assert stat.wins == 1
    assert stat.loses == 1
    assert stat.total_profit == 50


def test_config_defaults():
    cfg = BlackjackConfig()
    assert cfg.min_bet == 10
    assert cfg.deck_count == 4
