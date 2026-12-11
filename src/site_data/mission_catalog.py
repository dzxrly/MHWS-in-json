"""Quest counter categories and monster cells in the exported 100 px icon atlas."""

import json
from pathlib import Path

from src.database.missions.build import QuestRecord
from PIL import Image
from config import BASE_DIR, SUPPORT_FILES
from src.shared.source.repository import SourceRepository

# Quest counter labels, in the order used by the site.
QUEST_CATEGORIES = {
    "MAINSTORY": "RefQuest_0009_000",
    "FREEQUEST": "RefQuest_0009_001",
    "STREAM_EVENTQUEST": "RefQuest_0009_004",
    "TOURNAMENTQUEST": "RefQuest_0009_005",
    "STREAM_CHALLENGEQUEST": "RefQuest_0009_006",
    "TA_FREEQUEST": "RefQuest_0009_012",
}


def quest_category(record: QuestRecord) -> str:
    stem = record.source.name.removesuffix("_QuestData.user.3.json")
    if record.stream_text is not None:
        source = record.source.with_name(name=f"{stem}_StreamQuestData.user.3.json")
        data_type = "app.user_data.StreamQuestData"
    else:
        directory = record.source.parent
        if directory.name == "_Quest":
            directory = directory.parent
        source = directory / f"{stem}_MsData.user.3.json"
        data_type = "app.user_data.MissionData"
    with source.open(encoding="utf-8") as handle:
        data = json.load(fp=handle)[0][data_type]
    return data["_MissionTypeSerial"].split()[-1]


def load_monster_icons(repository: SourceRepository) -> dict[str, int]:
    rows = repository.table(relative_path=SUPPORT_FILES["enemy"])
    with Image.open(fp=BASE_DIR / "web/public/quest-icons.webp") as atlas:
        alpha = atlas.convert(mode="RGBA").getchannel(channel="A")
    icons = {}
    for row in rows:
        boss = row["BossIconType"]
        small = row["ZakoIconType"]
        # E0000 (unknown large monster) starts row 8; S0000 starts row 13.
        # The 2048 px atlas packs twenty 100 px cells per row.
        if boss:
            cell = 160 + int(boss[1:])
        elif small:
            cell = 260 + int(small[1:])
        else:
            continue
        x, y = cell % 20 * 100, cell // 20 * 100
        if alpha.crop(box=(x, y, x + 100, y + 100)).getbbox():
            icons[row["enemyId"]] = cell
    return icons
