from __future__ import annotations

from collections.abc import Iterator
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
_FILTER_FIELDS = (
    "filter0",
    "filter1",
    "filter2",
    "invalidFilter0",
    "invalidFilter1",
    "invalidFilter2",
)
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
        self._paths: dict[str, list[Path]] = defaultdict(list)

    @classmethod
    def load(cls, root: Path) -> "MotlistJsonCatalog":
        # Only decode the resources requested by the weapon MOTBANKs in build().
        root = root.expanduser().resolve()
        catalog = cls(documents=[])
        for path in root.rglob("*.motlist.992.json"):
            relative = path.relative_to(root).with_suffix("").as_posix()
            catalog._paths[_motlist_key(relative)].append(path)
        return catalog

    def find(self, motlist_path: str) -> MotlistIndexDocument | None:
        key = _motlist_key(motlist_path)
        if key in self._by_resource:
            return self._by_resource[key]
        paths = self._paths.get(key)
        if not paths:
            return None
        if len(paths) != 1:
            raise ValueError(f"重复的 MOTLIST JSON: {key}: {paths}")
        path = paths[0]
        document = json.loads(s=path.read_text(encoding="utf-8"))
        if not isinstance(document, dict) or document.get("_format") != MOTLIST_FORMAT:
            raise ValueError(f"不是 {MOTLIST_FORMAT} MOTLIST JSON: {path}")
        source_path = document.get("sourcePath")
        if not isinstance(source_path, str) or _motlist_key(source_path) != key:
            raise ValueError(f"MOTLIST sourcePath 与引用不一致: {path} / {source_path}")
        grouped: dict[int, list[MotlistRequestSetEvent]] = defaultdict(list)
        for mapping in _effective_mappings(
            document=document,
            path=path,
        ):
            for field in _FILTER_FIELDS:
                if field in mapping and (
                    type(mapping[field]) is not int
                    or not 0 <= mapping[field] <= 0xFFFFFFFF
                ):
                    raise ValueError(f"{path}: {field} 不是 UInt32: {mapping[field]!r}")
            grouped[mapping["motionId"]].append(
                MotlistRequestSetEvent(
                    motion_id=mapping["motionId"],
                    motion_name=_text(mapping.get("motionName")),
                    request_set_id=_int(mapping.get("requestSetId")),
                    clip_source=mapping["clipSource"],
                    clip_index=mapping["clipIndex"],
                    clip_category=mapping["clipCategory"],
                    main_track_name=_text(mapping.get("mainTrackName")),
                    track_index=_int(mapping.get("trackIndex")),
                    track_name=_text(mapping.get("trackName")),
                    track_data=tuple(
                        (field, mapping[field])
                        for field in (
                            "trackDataIndex",
                            "trackDataId",
                            *_FILTER_FIELDS,
                        )
                        if field in mapping
                    ),
                    start_frame=_float(mapping.get("startFrame")),
                    end_frame=(
                        _float(mapping["endFrame"])
                        if mapping.get("endFrame") is not None
                        else None
                    ),
                )
            )
        result = MotlistIndexDocument(
            source_path=source_path.replace("\\", "/"),
            motlist_name=_text(document.get("motlistName")),
            events_by_motion={mid: tuple(events) for mid, events in grouped.items()},
        )
        self.documents.append(result)
        self._by_resource[key] = result
        return result


def _effective_mappings(document: dict, path: Path) -> Iterator[dict]:
    error = f"{path}: MOTLIST 片段元数据缺失或无效，请重新转换 .992"
    motions = document.get("motions")
    mappings = document.get("requestSetMappings")
    if not isinstance(motions, list) or not isinstance(mappings, list):
        raise ValueError(error)
    # Index even the discarded clips so a broken mapping cannot silently
    # masquerade as an overridden request. Each bucket keeps its event order.
    buckets: dict[tuple[int, str, int, int], list[dict]] = {}
    selected: list[list[dict]] = []
    for motion in motions:
        if not isinstance(motion, dict):
            raise ValueError(error)
        mid = motion.get("motionId")
        mask = motion.get("sequenceCategoryMask")
        flags = motion.get("motionFlags")
        clips = motion.get("clips")
        if (
            type(mid) is not int
            or type(mask) is not int
            or not 0 <= mask <= 0xFFFF
            or type(flags) is not int
            or not 0 <= flags <= 0xFF
            or not isinstance(clips, list)
        ):
            raise ValueError(
                f"{error} (motionId={mid}, sequenceCategoryMask={mask}, motionFlags={flags})"
            )

        categories: dict[int, list[list[dict]]] = {}
        for clip in clips:
            if not isinstance(clip, dict):
                raise ValueError(error)
            source = clip.get("source")
            index = clip.get("index")
            category = clip.get("category")
            if (
                source not in ("motion", "override")
                or type(index) is not int
                or index < 0
                or type(category) is not int
                or category < 0
            ):
                raise ValueError(
                    f"{error} (motionId={mid}, clip={source}/{index}/{category})"
                )
            key = (mid, source, index, category)
            if key in buckets:
                raise ValueError(f"{error} (重复片段 {key})")
            bucket: list[dict] = []
            buckets[key] = bucket
            # 0x1404ac3bf..424 passes Reverse (flags & 4) to 0x140216080.
            # 0x140216105 skips base clips on Reverse; otherwise last wins.
            if source == "motion" and flags & 4:
                continue
            # 0x1402161df..311 tests the category bit at MotIndex +0x40.
            # An empty override replaces the entire category too, unless set.
            if source == "override" and (mask >> category) & 1:
                categories.setdefault(category, []).insert(0, bucket)
            else:
                categories[category] = [bucket]
        for group in categories.values():
            selected.extend(group)

    for mapping in mappings:
        if not isinstance(mapping, dict):
            raise ValueError(error)
        key = (
            mapping.get("motionId"),
            mapping.get("clipSource"),
            mapping.get("clipIndex"),
            mapping.get("clipCategory"),
        )
        if (
            type(key[0]) is not int
            or not isinstance(key[1], str)
            or type(key[2]) is not int
            or type(key[3]) is not int
            or key not in buckets
        ):
            raise ValueError(f"{error} (requestSetMappings 引用了无效片段 {key})")
        buckets[key].append(mapping)
    for bucket in selected:
        yield from bucket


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


def _int(value: object) -> int:
    return (
        int(value)
        if isinstance(value, (int, float)) and not isinstance(value, bool)
        else 0
    )


def _float(value: object) -> float:
    return (
        float(value)
        if isinstance(value, (int, float)) and not isinstance(value, bool)
        else 0.0
    )


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""
