"""Game messages used by bowgun ammo and Ballistics skill tables."""

import re

from .catalog import REJECTED_LABEL, TextDB, TextPolicy, TextSource, content_at

_COMPRESSED_TEMPLATE = "MsgGUI020007_MR_Heavy_000"


def bowgun_message(
    *, text_source: TextSource, language_id: int, key: str, named: bool = True
) -> str:
    # Read only the requested language. TextSource.text can fall back to English.
    entries = text_source.name_contents if named else text_source.guid_contents
    text = content_at(
        contents=entries.get(key),
        language_id=language_id,
        policy=TextPolicy.DATABASE,
    ).strip()
    if not text or text.startswith(REJECTED_LABEL):
        raise ValueError(
            f"Missing or rejected bowgun text for language {language_id}: {key}"
        )
    return text


def compressed_ammo_template(*, text_source: TextSource, language_id: int) -> str:
    # Compressed item names are rejected. The game formats the paired ammo name.
    return _parse_template(
        value=bowgun_message(
            text_source=text_source,
            language_id=language_id,
            key=_COMPRESSED_TEMPLATE,
        ),
    )


def _parse_template(*, value: str) -> str:
    template = re.sub(
        pattern=r"</?COLOR\b[^>]*>",
        repl="",
        string=value,
    )
    if template.count("{0}") != 1:
        raise ValueError(f"Invalid {_COMPRESSED_TEMPLATE}: {template!r}")
    return template


def compressed_ammo_symbol(*, ordinary: str) -> str:
    return "COMP_DRAGON_CHARGE" if ordinary == "DRAGON" else f"COMP_{ordinary}"


def compressed_ammo_pairs(*, representatives):
    ammo = {
        binding.internal_name: binding
        for binding in representatives.values()
        if binding.scope == "Ammo"
        and binding.resource_role == "ammo"
        and binding.name_source == "weapon_gun_static_item_table"
    }
    ordinary = {
        compressed_ammo_symbol(ordinary=name): binding.name_guid
        for name, binding in ammo.items()
        if not name.startswith("COMP_")
    }
    pairs = {}
    for name, binding in ammo.items():
        if not name.startswith("COMP_"):
            continue
        if not ordinary.get(name):
            raise ValueError(f"Missing ordinary ammo name GUID for {name}")
        pairs[binding.scope, binding.identity] = ordinary[name], binding.suffix
    return pairs


def compressed_ammo_names(*, pairs, text: TextDB):
    if not pairs:
        return {}
    template = _parse_template(value=text.name_text[_COMPRESSED_TEMPLATE])
    names = {}
    for key, (guid, suffix) in pairs.items():
        base = (text.get(guid=guid) or "").strip()
        if not base or base.startswith(REJECTED_LABEL):
            raise ValueError(
                f"Missing or rejected ordinary ammo name for {key}: {guid}"
            )
        names[key] = f"{template.format(base)} {suffix}".strip()
    return names
