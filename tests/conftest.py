"""测试固件：为插件注入最小 AstrBot API 桩，避免依赖宿主环境。"""

from __future__ import annotations

import asyncio
import sys
import types
from pathlib import Path
from typing import Any

import pytest

# 让 `python -m tests.run_coverage` 从仓库根目录导入时也能找到插件模块。
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class FakeSP:
    """内存版 AstrBot 持久化存储。"""

    def __init__(self) -> None:
        self.store: dict[str, Any] = {}

    async def global_get(self, key: str | None, default: Any = None) -> Any:
        if key is None:
            return list(self.store.keys())
        return self.store.get(key, default)

    async def global_put(self, key: str, value: Any) -> None:
        self.store[key] = value


@pytest.fixture
def fake_sp() -> FakeSP:
    """返回已注入到 astrbot.api 的 sp 实例，与被测代码共享同一份存储。"""
    return get_stub_sp()


class FakeContext:
    """AstrBot Context 的最小替身，仅承载 session_id。"""

    def __init__(self, session_id: str = "test-session") -> None:
        self.session_id = session_id


@pytest.fixture
def fake_context() -> FakeContext:
    return FakeContext()


@pytest.fixture(autouse=True)
def _reset_stub_sp():
    """每个测试前清空持久化桩，避免用例间串数据。"""
    install_astrbot_stubs()
    sp = sys.modules["astrbot.api"].sp
    sp.store.clear()
    yield
    sp.store.clear()


def get_stub_sp() -> FakeSP:
    """获取（必要时先安装）注入到 astrbot.api 的持久化桩。"""
    install_astrbot_stubs()
    return sys.modules["astrbot.api"].sp


def pytest_configure(config):
    """在 pytest 收集用例前注入 astrbot 桩模块。"""
    install_astrbot_stubs()


def install_astrbot_stubs() -> None:
    """把 astrbot.api 的最小接口装进 sys.modules（幂等）。"""
    if "astrbot.api" in sys.modules:
        return
    sp = FakeSP()

    api = types.ModuleType("astrbot.api")
    api.sp = sp
    api.logger = types.SimpleNamespace(
        info=lambda *a, **k: None,
        warning=lambda *a, **k: None,
        error=lambda *a, **k: None,
        debug=lambda *a, **k: None,
    )

    event_pkg = types.ModuleType("astrbot.api.event")
    event_pkg.AstrMessageEvent = type("AstrMessageEvent", (), {})
    event_pkg.MessageChain = _make_message_chain()

    class MessageEventResult:
        def __init__(self):
            self.parts = []

        def message(self, text):
            self.parts.append(text)
            return self

        def use_t2i(self, flag):
            return self

    event_pkg.MessageEventResult = MessageEventResult

    filter_mod = types.ModuleType("astrbot.api.event.filter")

    def command(name, **kwargs):
        def deco(func):
            func.command_name = name
            return func

        return deco

    filter_mod.command = command

    star_mod = types.ModuleType("astrbot.api.star")

    class Star:
        def __init__(self, context, config=None):
            self.context = context
            self.config = config

    star_mod.Star = Star

    pkg = types.ModuleType("astrbot")
    pkg.__path__ = []
    api_pkg = types.ModuleType("astrbot.api")
    api_pkg.__path__ = []
    api_pkg.sp = sp
    api_pkg.logger = api.logger
    api_pkg.event = event_pkg
    api_pkg.star = star_mod
    event_pkg.filter = filter_mod

    # 插件源码使用相对导入（from .models import ...），需作为包加载。
    plugin_pkg = types.ModuleType("astrbot_plugin_blackjack")
    plugin_pkg.__path__ = [str(ROOT)]

    sys.modules.update(
        {
            "astrbot_plugin_blackjack": plugin_pkg,
            "astrbot": pkg,
            "astrbot.api": api_pkg,
            "astrbot.api.event": event_pkg,
            "astrbot.api.event.filter": filter_mod,
            "astrbot.api.star": star_mod,
        }
    )


def _make_message_chain():
    class MessageChain:
        def __init__(self, *args, **kwargs):
            self.parts = []

        def message(self, text):
            self.parts.append(text)
            return self

    return MessageChain
