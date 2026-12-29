"""Monster battle logic from the published graphs and the game's message table.

Only what the pages read, split per monster so no file comes near GitHub's
file size limits:

  enemy_battle_logic/index.json             monster list of the overview page
  enemy_battle_logic/<enemyId>/tree.json    decision tree (player view) and names
  enemy_battle_logic/<enemyId>/tables.json  behaviour table nodes shown as raw data
  enemy_battle_logic/<enemyId>/flow.json    technical flow chart (loaded on demand)
  <locale>/enemy_battle_logic/index.json   localized monster list
  <locale>/enemy_battle_logic/<enemyId>/text.json   localized player text

The release download is one file with every monster's full graph instead
(export_battle_release).
"""

from collections import defaultdict
from functools import cache
import json
from pathlib import Path
import re

from src.processed_data.enemy_battle_logic.definitions import (
    EXPECTED_ENEMY_IDS,
    MODEL_DIR,
    read_models,
    require_model_set,
)
from src.processed_data.enemy_battle_logic.diagram import combined_diagram
from src.processed_data.enemy_battle_logic.model_io import load_model
from src.processed_data.enemy_battle_logic.validation import validate_graph

from .enemy_battle_text import (
    localized_battle_text,
    official_monster_names,
    part_types,
)
from .mission_catalog import load_monster_icons

BUNDLE_DIR = "enemy_battle_logic"
INDEX_NAME = f"{BUNDLE_DIR}/index.json"
PAGE_FILES = ("tree.json", "tables.json", "flow.json")
TREE_FIELDS = (
    "enemyId",
    "enemyName",
    "coverage",
    "entry",
    "playerView",
    "actionNameCatalog",
)
TABLE_FIELDS = ("tableGuid", "evidence", "nodes")
MUSIC_TABLE = "STM/Sound/UserData/50_Music/SoundMusicEmDefineListData.user.3.json"


@cache
def _missing_monsters():
    """Original enemy slot, music state name, and optional localized names."""
    path = Path(__file__).with_name(name="enemy_battle_missing.tsv")
    locales = ("zh-hans", "en", "ja", "zh-hant")
    result = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        enemy_id, music_key, *names = line.split(sep="\t")
        if enemy_id in result or (
            names and (len(names) != len(locales) or not all(names))
        ):
            raise ValueError(f"Invalid index-only monster row: {enemy_id}")
        if not names:
            names = [f"EM{music_key.removeprefix('em_')}"] * len(locales)
        result[enemy_id] = (music_key, dict(zip(locales, names, strict=True)))
    return result


def _wwise_state_id(*, music_key):
    """Wwise uses 32-bit FNV-1 over the lowercase state name."""
    value = 2166136261
    for byte in music_key.lower().encode(encoding="ascii"):
        value = ((value * 16777619) & 0xFFFFFFFF) ^ byte
    return value


def _missing_record(*, enemy_id, enemy_name):
    return dict(
        enemyId=enemy_id,
        enemyName=enemy_name,
        icon=160,  # E0000, unknown large monster
        logicStatus="missing",
    )


def page_files(graph):
    """The three files of one monster page, keyed by file name."""
    return {
        "tree.json": {key: graph[key] for key in TREE_FIELDS if key in graph},
        "tables.json": [
            {key: table[key] for key in TABLE_FIELDS if key in table}
            for table in graph["tables"]
        ],
        "flow.json": combined_diagram(
            graph, compact_details=bool(graph.get("playerView"))
        ),
    }


def page_names(enemy_id):
    return tuple(f"{BUNDLE_DIR}/{enemy_id}/{name}" for name in PAGE_FILES)


def localized_index_name(locale):
    return f"{locale}/{INDEX_NAME}"


def localized_text_name(locale, enemy_id):
    return f"{locale}/{BUNDLE_DIR}/{enemy_id}/text.json"


def monsters(models_dir=MODEL_DIR, *, template_path=None, preview=False):
    """Each validated model with its overview record, in model order."""
    specs = read_models(models_dir, template_path=template_path)
    if not preview:
        require_model_set(specs)
    for spec in specs:
        graph = load_model(spec.path)
        if graph.get("artifactKind") != "extracted_battle_graph":
            raise ValueError(
                "网页构建只接受 SDK 离线提取的图 JSON；请先在本机执行 extract 或 freeze"
            )
        # The pages drop most fields, so the full graph is checked here.
        validate_graph(graph)
        view = graph.get("playerView") or {}
        record = dict(
            enemyId=spec.enemy_id,
            enemyName=graph.get("enemyName", spec.enemy_id),
            logicStatus=graph.get("logicStatus", "recovered_with_boundaries"),
            coverage=graph["coverage"],
            behaviorTables=sum(
                entry.get("relation") != "unknown" for entry in view.get("entries", [])
            ),
            actions=len(
                {
                    node.get("technicalName") or node["title"]
                    for node in view.get("nodes", {}).values()
                    if node["kind"] == "action"
                }
            ),
        )
        yield spec.enemy_id, graph, record


def export_battle_data(
    output_dir,
    *,
    models_dir=MODEL_DIR,
    template_path=None,
    research_preview=False,
    repository=None,
    text_source=None,
):
    output_dir = Path(output_dir)
    preview = template_path is not None or research_preview
    if (repository is None) != (text_source is None):
        raise ValueError(
            "Monster localization requires both the resource repository and text source"
        )
    names = {}
    icons = None
    if text_source is not None:
        icons = load_monster_icons(repository=repository)
        names = official_monster_names(
            repository=repository,
            text_source=text_source,
        )
    records, results = [], []
    localized_records = {locale: [] for locale in names}
    for enemy_id, graph, record in monsters(
        models_dir=models_dir,
        template_path=template_path,
        preview=preview,
    ):
        if icons is not None:
            record["icon"] = icons[enemy_id]
        files = page_files(graph=graph)
        for name, content in files.items():
            results.append((f"{BUNDLE_DIR}/{enemy_id}/{name}", content))
        parts = (
            part_types(
                tree=files["tree.json"],
                tables=files["tables.json"],
                repository=repository,
            )
            if names
            else {}
        )
        for locale, monster_names in names.items():
            enemy_name = monster_names.get(
                enemy_id,
                enemy_id,
            )
            localized_records[locale].append(
                dict(
                    record,
                    enemyName=enemy_name,
                )
            )
            results.append(
                (
                    localized_text_name(
                        locale=locale,
                        enemy_id=enemy_id,
                    ),
                    localized_battle_text(
                        tree=files["tree.json"],
                        flow=files["flow.json"],
                        locale=locale,
                        enemy_name=enemy_name,
                        monster_names=monster_names,
                        parts=parts,
                        text_source=text_source,
                    ),
                )
            )
        records.append(record)
    if not preview:
        if repository is None:
            raise ValueError("正式怪物行动索引需要游戏资源表校验音乐状态")
        states_by_enemy = defaultdict(list)
        for row in repository.table(relative_path=MUSIC_TABLE):
            if row["IsUnique"] is True:
                states_by_enemy[row["EmId"]].append(row["UniqueStateId"])
        for enemy_id, (music_key, localized_names) in _missing_monsters().items():
            state_id = _wwise_state_id(music_key=music_key)
            if states_by_enemy[enemy_id] != [state_id]:
                raise ValueError(
                    f"怪物 {enemy_id} 的独有音乐状态与 {music_key} "
                    f"({state_id}) 不一致：{states_by_enemy[enemy_id]}"
                )
            records.append(
                _missing_record(
                    enemy_id=enemy_id,
                    enemy_name=localized_names["zh-hans"],
                )
            )
            for locale, localized in localized_records.items():
                localized.append(
                    _missing_record(
                        enemy_id=enemy_id,
                        enemy_name=localized_names[locale],
                    )
                )
    index = dict(
        schemaVersion=1,
        releaseReady=not preview,
        monsters=records,
    )
    results.append((INDEX_NAME, index))
    for locale, localized in localized_records.items():
        results.append(
            (
                localized_index_name(locale=locale),
                dict(
                    index,
                    monsters=localized,
                ),
            )
        )
    for folder in (
        output_dir / BUNDLE_DIR,
        *(output_dir / locale / BUNDLE_DIR for locale in names),
    ):
        if folder.exists() and any(folder.iterdir()):
            raise ValueError("行动图输出目录必须为空，避免混入旧版或范围不一致的文件")
    for relative, content in results:
        path = output_dir / relative
        path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )
        path.write_text(
            json.dumps(content, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
    validate_bundle(output_dir, require_release=not preview)
    return [output_dir / relative for relative, _ in results]


def export_battle_release(path, models_dir=MODEL_DIR):
    """One file for the release download: every monster's full graph."""
    data = dict(
        schemaVersion=1,
        monsters=[
            dict(record, graph=graph) for _, graph, record in monsters(models_dir)
        ],
    )
    path = Path(path)
    path.write_text(
        json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )
    return path


def validate_bundle(output_dir, *, require_release=True):
    """File set and index agree; contents are checked against the models by
    regenerating them (tests/site_data)."""
    output_dir = Path(output_dir)
    index = json.loads((output_dir / INDEX_NAME).read_text(encoding="utf-8"))
    if index.get("schemaVersion") != 1 or not index.get("monsters"):
        raise ValueError("怪物索引无效")
    expected = {INDEX_NAME}
    missing_monsters = _missing_monsters() if require_release else {}
    seen, missing_ids = set(), set()
    for item in index["monsters"]:
        enemy_id = item["enemyId"]
        if enemy_id in seen:
            raise ValueError(f"怪物索引标识重复：{enemy_id}")
        seen.add(enemy_id)
        if item.get("logicStatus") == "missing":
            if enemy_id not in missing_monsters or item != _missing_record(
                enemy_id=enemy_id,
                enemy_name=missing_monsters[enemy_id][1]["zh-hans"],
            ):
                raise ValueError(f"无行动图的怪物索引无效：{enemy_id}")
            missing_ids.add(enemy_id)
            continue
        if enemy_id in missing_monsters or not re.fullmatch(
            pattern=r"EM\d{4}_\d{2}_\d+",
            string=enemy_id,
        ):
            raise ValueError(f"行动图的怪物索引标识无效：{enemy_id}")
        expected.update(page_names(enemy_id=enemy_id))
        tree = json.loads(
            (output_dir / BUNDLE_DIR / enemy_id / "tree.json").read_text(
                encoding="utf-8"
            )
        )
        if (
            tree.get("enemyId") != enemy_id
            or tree.get("enemyName") != item["enemyName"]
            or tree.get("coverage") != item["coverage"]
        ):
            raise ValueError("怪物索引与怪物数据不一致")
    folder = output_dir / BUNDLE_DIR
    actual = {
        path.relative_to(output_dir).as_posix()
        for path in folder.rglob("*")
        if path.is_file()
    }
    if actual != expected:
        raise ValueError("行动图数据目录只允许索引与各怪物的三个 JSON")
    if require_release and (
        seen - missing_ids != set(EXPECTED_ENEMY_IDS)
        or missing_ids != missing_monsters.keys()
    ):
        raise ValueError("怪物行动索引必须包含完整的行动图名单和无图名单")
    return index
