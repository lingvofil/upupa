"""Plain-text commands for the chat's New Year tree."""

import re

from aiogram import Router
from aiogram.types import Message

from core.settings import BLOCKED_USERS
from features.new_year_tree import draw_tree
from infrastructure.ai.execution import ai_feature


router = Router(name="new_year_tree")
_SHOW_TREE = re.compile(r"[её]лка", re.IGNORECASE)
_ADD_ORNAMENT = re.compile(r"(?:повесить|повешать) на [её]лку(?: (.+))?", re.IGNORECASE)


def _tree_command(message: Message) -> bool | dict[str, str | None]:
    if not message.from_user or message.from_user.id in BLOCKED_USERS:
        return False
    command = " ".join((message.text or "").split())
    if _SHOW_TREE.fullmatch(command):
        return {"ornament": None}
    match = _ADD_ORNAMENT.fullmatch(command)
    if match:
        return {"ornament": match.group(1) or ""}
    return False


@router.message(_tree_command)
@ai_feature("новогодняя ёлка")
async def new_year_tree(message: Message, ornament: str | None) -> None:
    await draw_tree(message, ornament)
