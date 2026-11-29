"""main.py 命令层单测：验证命令注册与基本交互。"""

import pytest

from astrbot_plugin_blackjack import main as main_mod
from astrbot_plugin_blackjack.main import BlackjackStar
from tests.conftest import install_astrbot_stubs


class FakeEvent:
    def __init__(self, session_id="u1"):
        self.session_id = session_id
        self.result = None

    def set_result(self, result):
        self.result = result


@pytest.mark.asyncio
async def test_create_and_force_end(fake_context):
    install_astrbot_stubs()
    star = BlackjackStar(fake_context)
    event = FakeEvent()

    await star.cmd_blackjack_create(event)
    assert "21点游戏已创建" in event.result.parts[0]
    assert event.session_id in star.games

    await star.cmd_blackjack_force_end(event)
    assert "强制结束" in event.result.parts[0]
    assert event.session_id not in star.games


@pytest.mark.asyncio
async def test_stats_empty(fake_context):
    install_astrbot_stubs()
    star = BlackjackStar(fake_context)
    event = FakeEvent()
    await star.cmd_blackjack_stats(event)
    assert "还没有玩过" in event.result.parts[0]


@pytest.mark.asyncio
async def test_help_and_rank_empty(fake_context):
    install_astrbot_stubs()
    star = BlackjackStar(fake_context)
    event = FakeEvent()

    await star.cmd_blackjack(event)
    assert "21点" in event.result.parts[0]

    await star.cmd_blackjack_rank(event)
    assert "暂时没有排名数据" in event.result.parts[0]
