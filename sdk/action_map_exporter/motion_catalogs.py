from __future__ import annotations

from collections import defaultdict
import json
from pathlib import Path
import re

from .models import (
    MotbankEntryRecord,
    MotlistIndexDocument,
    MotlistRequestSetEvent,
    MotionTarget,
)

MOTLIST_FORMAT = "re_engine_motlist_action_tracks_v1"
MOTBANK_FORMAT = "re_engine_motbank_v1"
_WEAPON_BANK = re.compile(
    r"(?:^|/)Motion/Player/Weapon/(Wp(?:0[0-9]|1[0-3]))/wp\d{2}\.motbank(?:\.\d+)?$",
    re.IGNORECASE,
)
_MOTLIST_SUFFIX = re.compile(r"\.motlist(?:\.\d+)?$", re.IGNORECASE)


class MotbankCatalog:
    def __init__(self, entries: list[MotbankEntryRecord]) -> None:
        self.entries = entries

    @classmethod
    def load_from_directory(cls, directory: Path) -> "MotbankCatalog":
        root = directory.expanduser().resolve()
        records: list[MotbankEntryRecord] = []
        paths = sorted(
            root.rglob("*.motbank.4.json"),
            key=lambda path: str(path).casefold(),
        )
        for path in paths:
            relative = path.relative_to(root).as_posix()
            match = _WEAPON_BANK.search(relative.removesuffix(".json"))
            if match is None:
                continue
            scope = f"Wp{int(match.group(1)[2:]):02d}"
            document = json.loads(path.read_text(encoding="utf-8"))
            if (
                not isinstance(document, dict)
                or document.get("_format") != MOTBANK_FORMAT
            ):
                raise ValueError(f"不是 {MOTBANK_FORMAT} MOTBANK JSON: {path}")
            source = document.get("sourcePath")
            source_match = (
                _WEAPON_BANK.search(source.replace("\\", "/"))
                if isinstance(source, str)
                else None
            )
            if (
                source_match is None
                or source_match.group(1).casefold() != scope.casefold()
            ):
                raise ValueError(f"MOTBANK sourcePath 与武器目录不一致: {path}")
            entries = document.get("motlists")
            if not isinstance(entries, list):
                raise ValueError(f"MOTBANK JSON 缺少 motlists: {path}")
            for entry in entries:
                if (
                    not isinstance(entry, dict)
                    or any(
                        type(entry.get(k)) is not int for k in ("bankId", "bankType")
                    )
                    or not isinstance(entry.get("path"), str)
                    or not entry["path"].strip()
                ):
                    raise ValueError(f"MOTBANK 条目字段无效: {path}")
                records.append(
                    MotbankEntryRecord(
                        scope=scope,
                        bank_id=entry["bankId"],
                        bank_type=entry["bankType"],
                        motlist_path=normalize_motlist_resource_path(entry["path"]),
                        source_path=source.replace("\\", "/"),
                    )
                )

        _validate_banks(records, root)
        records.sort(
            key=lambda item: (
                item.scope,
                item.bank_id,
                item.motlist_path.casefold(),
            )
        )
        return cls(records)


class MotlistJsonCatalog:
    def __init__(self, documents: list[MotlistIndexDocument]) -> None:
        self.documents = documents
        self._by_resource = {
            _motlist_key(document.source_path): document for document in documents
        }

    @classmethod
    def load(
        cls, root: Path, *, banks: MotbankCatalog | None = None
    ) -> "MotlistJsonCatalog":
        documents: list[MotlistIndexDocument] = []
        referenced = (
            {_motlist_key(entry.motlist_path) for entry in banks.entries}
            if banks is not None
            else None
        )
        root = root.expanduser().resolve()
        paths = sorted(
            (
                path
                for path in root.rglob("*.motlist.*.json")
                if _is_player_motion_path(path)
                or (
                    referenced is not None
                    and _motlist_key(
                        path.relative_to(root).as_posix().removesuffix(".json")
                    )
                    in referenced
                )
            ),
            key=lambda path: str(path).casefold(),
        )
        for path in paths:
            document = json.loads(path.read_text(encoding="utf-8"))
            if (
                not isinstance(document, dict)
                or document.get("_format") != MOTLIST_FORMAT
            ):
                continue
            source_path = document.get("sourcePath")
            if not isinstance(source_path, str) or not source_path.strip():
                raise ValueError(f"MOTLIST JSON 缺少 sourcePath: {path}")
            events_by_motion, triggers = {}, {}
            if referenced is None or _motlist_key(source_path) in referenced:
                try:
                    events_by_motion, triggers = _selected_events(
                        document=document,
                    )
                except (KeyError, TypeError, ValueError) as exc:
                    raise ValueError(
                        f"MOTLIST 片段或轨道字段缺失或无效: {path}: {exc}"
                    ) from exc
            documents.append(
                MotlistIndexDocument(
                    source_path=source_path.replace("\\", "/"),
                    motlist_name=_text(document.get("motlistName")),
                    events_by_motion=events_by_motion,
                    shoot_triggers=triggers,
                )
            )

        keys: set[str] = set()
        for document in documents:
            key = _motlist_key(document.source_path)
            if key in keys:
                raise ValueError(f"重复的 MOTLIST JSON sourcePath: {key}")
            keys.add(key)
        return cls(documents)

    def find(self, motlist_path: str) -> MotlistIndexDocument | None:
        return self._by_resource.get(_motlist_key(motlist_path))


class MotionTargetCatalog:
    def __init__(
        self,
        targets: dict[tuple[str, int], MotionTarget],
        unmatched_banks: list[MotbankEntryRecord],
    ) -> None:
        self.targets = targets
        self.unmatched_banks = unmatched_banks

    @classmethod
    def build(
        cls,
        banks: MotbankCatalog,
        motlists: MotlistJsonCatalog,
    ) -> "MotionTargetCatalog":
        targets: dict[tuple[str, int], MotionTarget] = {}
        unmatched: list[MotbankEntryRecord] = []
        for bank in banks.entries:
            document = motlists.find(bank.motlist_path)
            if document is None:
                unmatched.append(bank)
                continue
            for motion_id, events in document.events_by_motion.items():
                if not 0 <= motion_id <= 0xFFF or not 0 <= bank.bank_id <= 0xFFFFF:
                    continue
                motion_set_id = (bank.bank_id << 12) | motion_id
                key = (bank.scope, motion_set_id)
                target = MotionTarget(
                    scope=bank.scope,
                    motion_set_id=motion_set_id,
                    bank_id=bank.bank_id,
                    motion_id=motion_id,
                    motlist_source_path=document.source_path,
                    motlist_name=document.motlist_name,
                    events=events,
                    shoot_triggers=document.shoot_triggers.get(motion_id, ()),
                )
                current = targets.get(key)
                if (
                    current is not None
                    and current.motlist_source_path.casefold()
                    != target.motlist_source_path.casefold()
                ):
                    raise ValueError(
                        f"MotionSet 冲突 {bank.scope}/0x{motion_set_id:x}: "
                        f"{current.motlist_source_path} 与 {target.motlist_source_path}"
                    )
                targets[key] = target
        return cls(targets, unmatched)

    def find(self, scope: str, motion_set_id: int) -> MotionTarget | None:
        return self.targets.get((scope, motion_set_id))


def normalize_motlist_resource_path(path: str) -> str:
    value = path.replace("\\", "/").lstrip("/")
    if value.casefold().startswith("natives/"):
        value = value[len("natives/") :]
    if value.casefold().startswith("stm/"):
        value = value[len("STM/") :]
    return _MOTLIST_SUFFIX.sub(".motlist", value)


def _motlist_key(path: str) -> str:
    return normalize_motlist_resource_path(path).casefold()


def _validate_banks(records: list[MotbankEntryRecord], source: Path) -> None:
    paths_by_key: dict[tuple[str, int], set[str]] = defaultdict(set)
    for record in records:
        paths_by_key[(record.scope, record.bank_id)].add(record.motlist_path.casefold())
    conflict = next(
        (key for key, values in paths_by_key.items() if len(values) > 1), None
    )
    if conflict is not None:
        raise ValueError(f"MOTBANK 条目冲突 {conflict[0]}/Bank {conflict[1]}: {source}")
    missing = [
        f"Wp{index:02d}"
        for index in range(14)
        if not any(record.scope == f"Wp{index:02d}" for record in records)
    ]
    if missing:
        raise ValueError(f"缺少武器 MOTBANK: {', '.join(missing)}")


def _is_player_motion_path(path: Path) -> bool:
    normalized = path.as_posix().casefold()
    return "/motion/player/" in normalized and ".motlist." in normalized


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""


FILTER_FIELDS = (
    "filter0",
    "filter1",
    "filter2",
    "invalidFilter0",
    "invalidFilter1",
    "invalidFilter2",
)


def _integer(record: dict, key: str) -> int:
    value = record[key]
    if type(value) is not int:
        raise ValueError(f"{key} 必须为整数，实际为 {value!r}")
    return value


def _track_data(*, mask: int, clip: dict, track: dict, mapping: dict) -> dict:
    fields = {
        key: _integer(
            record=mapping,
            key=key,
        )
        for key in ("trackDataIndex", "trackDataId", *FILTER_FIELDS)
    }
    if any(track.get(key) != value for key, value in fields.items()):
        raise ValueError(f"轨道与映射的 TrackData 不一致: {track['index']}")
    return {
        "sequenceCategoryMask": mask,
        "clipSource": clip["source"],
        "clipIndex": clip["index"],
        "clipCategory": clip["category"],
        "mainTrackName": clip["mainTrackName"],
        "trackIndex": track["index"],
        "trackName": track["name"],
        **fields,
        "trackProperties": {
            prop["path"]: prop["keys"]
            for prop in track["properties"]
            if prop["name"]
            in {"_On", "_HitIDGroup", "_IsHoldGroup", "_UseBodyHitGroup", "_ShootTrg"}
        },
    }


def _selected_events(
    *, document: dict
) -> tuple[dict[int, tuple[MotlistRequestSetEvent, ...]], dict[int, tuple[dict, ...]]]:
    mappings = defaultdict(list)
    for item in document["requestSetMappings"]:
        request = _integer(
            record=item,
            key="requestSetId",
        )
        if not 0 <= request < 0xFFFFFFFF:
            continue
        mappings[
            _integer(
                record=item,
                key="motionId",
            )
        ].append(item)
    events = {}
    triggers = {}
    for motion in document["motions"]:
        motion_id = _integer(
            record=motion,
            key="motionId",
        )
        rows = mappings.pop(motion_id, [])
        if not rows:
            continue
        mask = _integer(
            record=motion,
            key="sequenceCategoryMask",
        )
        if not 0 <= mask <= 0xFFFF:
            raise ValueError(
                f"motionId={motion_id} sequenceCategoryMask 超出 16 位范围"
            )
        # OBT 0x140403443 tests the category bit. Each ordinary clip sets
        # one slot. An override replaces it (0x140403474) or prepends
        # (0x14040354c), even if it has no exported attack tracks.
        by_category = defaultdict(list)
        descriptors = {}
        for clip in motion["clips"]:
            key = (
                clip["source"],
                _integer(
                    record=clip,
                    key="index",
                ),
            )
            category = _integer(
                record=clip,
                key="category",
            )
            if (
                key[0] not in ("motion", "override")
                or key in descriptors
                or not 0 <= category <= 15
            ):
                raise ValueError(
                    f"motionId={motion_id} 片段无效: {key}, category={category}"
                )
            descriptors[key] = clip
        for key, clip in sorted(descriptors.items()):
            category = clip["category"]
            if key[0] == "override" and mask & (1 << category):
                by_category[category].insert(0, key)
            else:
                by_category[category] = [key]
        by_clip = defaultdict(list)
        for row in rows:
            key = (
                row["clipSource"],
                _integer(
                    record=row,
                    key="clipIndex",
                ),
            )
            if (
                key not in descriptors
                or _integer(
                    record=row,
                    key="clipCategory",
                )
                != descriptors[key]["category"]
            ):
                raise ValueError(f"motionId={motion_id} 映射片段或类别不匹配: {key}")
            by_clip[key].append(row)
        selected = []
        shots = []
        for keys in by_category.values():
            for key in keys:
                clip = descriptors[key]
                tracks = {track["index"]: track for track in clip["tracks"]}
                for row in by_clip[key]:
                    track_index = _integer(
                        record=row,
                        key="trackIndex",
                    )
                    track = tracks.get(track_index)
                    if track is None or track["name"] != row["trackName"]:
                        raise ValueError(
                            f"motionId={motion_id} {key} 无匹配轨道 trackIndex={track_index}"
                        )
                    selected.append(
                        MotlistRequestSetEvent(
                            motion_id=motion_id,
                            motion_name=row["motionName"],
                            request_set_id=row["requestSetId"],
                            clip_source=key[0],
                            clip_index=key[1],
                            main_track_name=clip["mainTrackName"],
                            track_index=track_index,
                            track_name=track["name"],
                            start_frame=float(row["startFrame"]),
                            end_frame=(
                                float(row["endFrame"])
                                if row.get("endFrame") is not None
                                else None
                            ),
                            track_data=_track_data(
                                mask=mask,
                                clip=clip,
                                track=track,
                                mapping=row,
                            ),
                        )
                    )
                for track in tracks.values():
                    if track["name"] != "app.motion_track.HunterBasic":
                        continue
                    for prop in track["properties"]:
                        if prop["name"] != "_ShootTrg":
                            continue
                        for trigger in prop["keys"]:
                            if not trigger["extra"] and trigger["value"] is True:
                                shots.append(
                                    {
                                        **_track_data(
                                            mask=mask,
                                            clip=clip,
                                            track=track,
                                            mapping=track,
                                        ),
                                        "triggerFrame": float(trigger["frame"]),
                                        "motionName": motion["motionName"],
                                    }
                                )
        if selected:
            events[motion_id] = tuple(selected)
            if shots:
                triggers[motion_id] = tuple(shots)
    if mappings:
        raise ValueError(f"缺少映射对应的 motions 条目: {sorted(mappings)}")
    return events, triggers
