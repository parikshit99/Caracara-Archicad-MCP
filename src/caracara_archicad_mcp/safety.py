"""Read-only mode: the user's switch that keeps the AI from changing anything.

When it is on, every Archicad command that is not known to only read is refused
before it reaches Archicad. Commands are judged by name against an allowlist, so a
command added by a future Tapir release is refused until it is reviewed here.
"""

from __future__ import annotations

from mcp.server.mcpserver.exceptions import ToolError

from caracara_archicad_mcp.settings import menu_actions_allowed, read_only, session_commands_allowed

# Commands starting with these verbs only read the model.
READ_ONLY_PREFIXES = ("Get", "Is", "Filter")
# Commands that change only what is shown on screen, never the model or files.
DISPLAY_ONLY_COMMANDS = frozenset({"HighlightElements", "ChangeSelectionOfElements", "FitInWindow", "RebuildView"})
# Commands that write a picture of the Archicad window into the server's output directory and change
# nothing in the project, so screenshots still work in read-only mode.
WINDOW_IMAGE_COMMANDS = frozenset({"SaveCurrentWindowAsImage"})
# Commands allowed in read-only mode besides the reading verbs, each reviewed by name.
REVIEWED_COMMANDS = DISPLAY_ONLY_COMMANDS | WINDOW_IMAGE_COMMANDS

# Commands that end the open project and discard whatever was not saved. Archicad cannot report unsaved
# changes, so they stay refused until the user allows them.
SESSION_COMMANDS = frozenset({"CloseProject", "NewProject"})

# Archicad menu commands are named per connection (menu_<id>) and can do anything a menu can, so nothing about
# them can be reviewed in advance: they are off unless the user allows them, and each asks the user first.
MENU_ACTION_PREFIX = "menu_"
MENU_ACTION_REASON = "runs an Archicad menu command that the server cannot check in advance and Undo may not take back"

_RESERVATION = "changes what other Teamwork users can edit and cannot be undone"
# Commands Archicad's Undo cannot take back, or that reach other people; each runs only with the user's go-ahead.
IRREVERSIBLE_COMMANDS = {
    "TeamworkSend": "sends your changes to the rest of the Teamwork team and cannot be undone",
    "TeamworkReceive": "brings in the team's changes and cannot be undone",
    **dict.fromkeys(
        (
            "ReserveElements",
            "ReleaseElements",
            "ReserveLockableObjectSet",
            "ReleaseLockableObjectSet",
            "ReserveHotlinkCacheManagement",
            "ReleaseHotlinkCacheManagement",
            "ReserveProjectData",
            "ReleaseProjectData",
            "RequestProjectData",
            "GrantElements",
            "GrantProjectData",
        ),
        _RESERVATION,
    ),
    "SaveProject": "overwrites the project file and cannot be undone",
    "OpenProject": "replaces the open project in this Archicad",
    "PublishPublisherSet": "publishes drawings, possibly to other people, and cannot be undone",
    "PrintView": "prints on paper",
    "UploadLibrariesToBIMcloud": "puts libraries on the BIMcloud server for other projects and cannot be undone",
    "ResetLibraries": "reloads the project's libraries and cannot be undone",
    **dict.fromkeys(
        (
            "SetLibraryPartPictures",
            "SetLibraryPartMetadata",
            "SetLibraryPartCustomSection",
        ),
        "changes a library part file and cannot be undone",
    ),
}


def is_menu_action(command: str) -> bool:
    """True for an Archicad menu command, such as 'menu_1283'."""
    return command.startswith(MENU_ACTION_PREFIX)


def irreversible_reason(command: str) -> str | None:
    """Why the Archicad command cannot be taken back, or None when Undo can take it back."""
    if is_menu_action(command):
        return MENU_ACTION_REASON
    return IRREVERSIBLE_COMMANDS.get(command.removeprefix("API."))


def is_reading_command(command: str) -> bool:
    """True when the Archicad command (e.g. 'GetLayers', 'API.GetAllElements') only reads the model."""
    name = command.removeprefix("API.")
    # The verb must end at a word boundary: 'GetLayers' and 'Get3DBoundingBoxes' read, 'Getaway' would not.
    return any(
        name.startswith(prefix) and len(name) > len(prefix) and not name[len(prefix)].islower()
        for prefix in READ_ONLY_PREFIXES
    )


def is_read_only_command(command: str) -> bool:
    """True when the Archicad command cannot change the project: a reading command or a reviewed one."""
    return command.removeprefix("API.") in REVIEWED_COMMANDS or is_reading_command(command)


def ensure_allowed(command: str, *, can_preview: bool = False) -> None:
    """Refuse a command that could change the model, files or Teamwork state while in read-only mode.

    can_preview: the command is an archicad_mutate action, which a dry run can preview instead.
    """
    if is_menu_action(command) and not menu_actions_allowed():
        raise ToolError(
            f"'{command}' is an Archicad menu command, and menu commands are switched off. Only the user can allow "
            "them, with --allow-menu-actions or the matching setting. Use an API command instead, or ask the user "
            "to choose the menu item themselves."
        )
    if command.removeprefix("API.") in SESSION_COMMANDS and not session_commands_allowed():
        raise ToolError(
            f"'{command}' closes or replaces the open project and Archicad discards unsaved changes, so it is "
            "switched off. Only the user can allow it, with --allow-session-commands or the matching setting. "
            "Ask the user to save the project and close or create it themselves."
        )
    if read_only() and not is_read_only_command(command):
        preview = " To preview this change, call archicad_mutate with dry_run=true." if can_preview else ""
        raise ToolError(
            f"'{command}' can change the project or write files, and this server runs in read-only mode, which "
            f"the user switched on. Only reading is allowed.{preview}"
        )
