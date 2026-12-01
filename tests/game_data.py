"""Share read-only game inputs across source-backed tests."""

from functools import cache

from config import NATIVES_DIR
from sdk.enemy_logic_exporter.shared.resources.reader import Resources
from src.shared.text.catalog import TextSource


@cache
def game_text() -> TextSource:
    return TextSource.from_natives(natives_dir=NATIVES_DIR)


@cache
def enemy_resources() -> Resources:
    return Resources(natives=NATIVES_DIR)
