"""Game messages used by bowgun ammo and Ballistics skill tables."""

import re

from .catalog import REJECTED_LABEL, TextPolicy, TextSource, content_at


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
    key = "MsgGUI020007_MR_Heavy_000"
    template = re.sub(
        pattern=r"</?COLOR\b[^>]*>",
        repl="",
        string=bowgun_message(
            text_source=text_source,
            language_id=language_id,
            key=key,
        ),
    )
    if template.count("{0}") != 1:
        raise ValueError(f"Invalid {key} for language {language_id}: {template!r}")
    return template
