"""Archicad menu commands are off unless the user allows them, read-only mode blocks them, and each one asks first."""

import pytest
from mcp import Client
from mcp.server.mcpserver.exceptions import ToolError
from test_user_confirmation import PROTOCOLS, User

from caracara_archicad_mcp import settings
from caracara_archicad_mcp.app import mcp
from caracara_archicad_mcp.context import multi_conn_instance
from caracara_archicad_mcp.server import parse_args
from caracara_archicad_mcp.tools.custom.command_discovery import archicad_list_commands

pytestmark = pytest.mark.asyncio

GUIDE_LINES = {"commandId": 7937, "developerId": 0, "productId": 0}
CALL = {"name": "menu_7937", "arguments": {"port": 19723, "params": {"desiredChecked": True}}}


@pytest.fixture(autouse=True)
def archicad(fake_archicad, monkeypatch):
    connection = multi_conn_instance.get()
    monkeypatch.setattr("caracara_archicad_mcp.app.MultiConn", lambda: connection)
    for name in ("ALLOW_MENU_ACTIONS", "READ_ONLY"):
        monkeypatch.delenv(f"CARACARA_MCP_{name}", raising=False)
        monkeypatch.delenv(f"TAPIR_MCP_{name}", raising=False)
    settings.set_menu_actions_allowed(None)
    settings.set_read_only(None)
    item = {
        "appCommandId": GUIDE_LINES,
        "text": "Guide Lines",
        "category": "02 View",
        "isChecked": False,
        "isEnabled": True,
        "opensDialog": False,
    }
    fake_archicad.on_tapir_command("GetAppCommands", {"appCommands": [item]})
    fake_archicad.on_tapir_command("ExecuteAppCommand", {"success": True})
    yield fake_archicad
    settings.set_menu_actions_allowed(None)
    settings.set_read_only(None)


def executed(archicad) -> bool:
    return "ExecuteAppCommand" in [command for command, _ in archicad.calls]


async def call(user: User | None, protocol: str, arguments: dict) -> tuple[bool, str]:
    async with Client(mcp, elicitation_callback=user, mode=protocol) as client:
        result = await client.call_tool("archicad_call_tool", {**CALL, "arguments": arguments})
    return result.is_error, result.content[0].text


@PROTOCOLS
async def test_menu_commands_are_refused_unless_the_user_allows_them(archicad, protocol):
    user = User("accept")

    is_error, text = await call(user, protocol, {**CALL["arguments"], "confirm": True})

    assert is_error
    assert "--allow-menu-actions" in text
    assert user.questions == []
    assert archicad.calls == []


async def test_search_offers_no_menu_commands_unless_allowed(archicad):
    page = archicad_list_commands(port=archicad.port, keywords=["guide lines"]).result

    assert not [hit for hit in page.matches if hit.name.startswith("menu_")]
    assert archicad.calls == []
    with pytest.raises(ToolError, match="--allow-menu-actions"):
        archicad_list_commands(port=archicad.port, groups=["menu"])


async def test_search_offers_menu_commands_once_allowed(archicad):
    settings.set_menu_actions_allowed(True)

    page = archicad_list_commands(port=archicad.port, keywords=["guide lines"]).result

    assert "menu_7937" in [hit.name for hit in page.matches]


@PROTOCOLS
async def test_read_only_mode_blocks_menu_commands_even_when_allowed(archicad, protocol):
    settings.set_menu_actions_allowed(True)
    settings.set_read_only(True)

    is_error, text = await call(User("accept"), protocol, {**CALL["arguments"], "confirm": True})

    assert is_error
    assert "read-only mode" in text
    assert not executed(archicad)


@PROTOCOLS
async def test_the_user_is_asked_by_the_menu_items_name_and_their_yes_runs_it(archicad, protocol):
    settings.set_menu_actions_allowed(True)
    user = User("accept")

    is_error, _ = await call(user, protocol, CALL["arguments"])

    assert user.questions == [
        "The AI wants to run the menu command 'Guide Lines' (menu_7937) in Archicad, which runs an Archicad menu "
        "command that the server cannot check in advance and Undo may not take back. Go ahead?"
    ]
    assert not is_error
    assert executed(archicad)


@PROTOCOLS
@pytest.mark.parametrize("answer", ["decline", "cancel"])
async def test_when_the_user_says_no_the_menu_command_does_not_run(archicad, protocol, answer):
    settings.set_menu_actions_allowed(True)

    is_error, text = await call(User(answer), protocol, {**CALL["arguments"], "confirm": True})

    assert is_error
    assert "the user said no" in text
    assert not executed(archicad)


@PROTOCOLS
async def test_without_a_client_that_asks_confirm_is_needed(archicad, protocol):
    settings.set_menu_actions_allowed(True)

    is_error, text = await call(None, protocol, CALL["arguments"])

    assert is_error
    assert 'call again with "confirm": true' in text
    assert not executed(archicad)

    is_error, _ = await call(None, protocol, {**CALL["arguments"], "confirm": True})

    assert not is_error
    assert executed(archicad)


def test_the_switch_is_off_by_default_and_the_flag_and_environment_turn_it_on(monkeypatch):
    monkeypatch.setattr("sys.argv", ["server.py"])
    assert not parse_args().allow_menu_actions
    monkeypatch.setattr("sys.argv", ["server.py", "--allow-menu-actions"])
    assert parse_args().allow_menu_actions

    assert not settings.menu_actions_allowed()
    monkeypatch.setenv("CARACARA_MCP_ALLOW_MENU_ACTIONS", "true")
    assert settings.menu_actions_allowed()
