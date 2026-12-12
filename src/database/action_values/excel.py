from __future__ import annotations

from src.shared.excel.cells import safe_cell as _safe_cell, text_width as _text_width
from pathlib import Path
import math

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.hyperlink import Hyperlink
from src.shared.action_values.action_map import parse_mapping_conditions
from src.shared.action_values.boost_labels import boost_label, localized_boost_row
from src.shared.action_values.motion_paths import (
    motion_path_conditions,
    motion_path_frames,
    motion_path_label,
    motion_path_stage,
)
from src.shared.excel.styles import StylePalette

from src.database.action_values.build import (
    ActionValueWorkbookData,
    REFERENCE_NAME_COLUMN,
    RowGroup,
)

HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
MAPPED_FILLS = (
    PatternFill("solid", fgColor="EAF2F8"),
    PatternFill("solid", fgColor="EDF7ED"),
)
MAPPED_ACTION_FILLS = (
    PatternFill("solid", fgColor="D6E4F0"),
    PatternFill("solid", fgColor="DDEEDC"),
)
UNMAPPED_FILL = PatternFill("solid", fgColor="FCE4D6")
UNMAPPED_ACTION_FILL = PatternFill("solid", fgColor="F4B183")

HEADER_BORDER = Border(bottom=Side(style="medium", color="17365D"))
VERTICAL_SIDE = Side(style="thin", color="D9E2F3")
GROUP_SIDE = Side(style="medium", color="7F8C8D")

CENTER_COLUMNS = {
    "MappingKind",
    "ResourceRole",
    "MappingConfidence",
    "sourceRequestSetOrdinal",
    "requestSetID",
    "groupIndex",
    "status",
    "requestSetIndex",
    "keyHash",
    "KeyNameMMHash",
    "userDataType",
}

FIXED_WIDTHS = {
    REFERENCE_NAME_COLUMN: 34.0,
    "MappingName": 34.0,
    "MappingKind": 12.0,
    "MappingIdentity": 42.0,
    "MappingInternalName": 28.0,
    "MappingNameSource": 24.0,
    "ResourceRole": 16.0,
    "MappingConfidence": 16.0,
    "MappingCondition": 38.0,
    "MappingSource": 36.0,
    "sourceRequestSetOrdinal": 14.0,
    "requestSetID": 14.0,
    "groupIndex": 12.0,
    "status": 10.0,
    "requestSetIndex": 14.0,
    "keyHash": 14.0,
    "KeyNameMMHash": 16.0,
    "name": 14.0,
    "keyName": 18.0,
    "userDataType": 22.0,
}

WRAPPED_COLUMNS = {
    REFERENCE_NAME_COLUMN,
    "MappingName",
    "MappingIdentity",
    "MappingInternalName",
    "MappingCondition",
    "MappingSource",
    "name",
    "keyName",
}


def write_action_value_workbook(
    path: Path,
    data: ActionValueWorkbookData,
    *,
    locale: str | None = None,
) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    workbook = Workbook()
    for sheet_index, (sheet_name, rows) in enumerate(data.sheets.items()):
        sheet = workbook.active if sheet_index == 0 else workbook.create_sheet()
        sheet.title = sheet_name
        columns = data.columns[sheet_name]
        sheet.append([_source_line(data.sources[sheet_name])])
        sheet.append(list(columns))
        for row in rows:
            sheet.append([_safe_cell(row.get(column)) for column in columns])

    style_action_value_workbook(workbook, data)
    locale = locale or path.parent.name
    if data.boost_modifiers:
        _write_boost_sheet(
            workbook=workbook,
            data=data,
            locale=locale,
        )
    _write_motion_path_sheet(workbook=workbook, data=data, locale=locale)
    workbook.save(path)
    return path


def _write_motion_path_sheet(
    *, workbook: Workbook, data: ActionValueWorkbookData, locale: str
) -> None:
    widths = {
        "source_row": 32,
        "move": 35,
        "requestSetID": 15,
        "_Attack": 12,
        "animation": 20,
        "stage": 17,
        "hit_start": 17,
        "hit_end": 17,
        "trigger_header": 20,
        "conditions": 70,
    }
    sheet = None
    detail_row = 1
    separator = motion_path_label(key="and", locale=locale)
    body_alignment = Alignment(horizontal="left", vertical="center")
    wrapped_alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
    for sheet_name, rows in data.sheets.items():
        source_sheet = sheet_name.replace("'", "''")
        for source_row, row in enumerate(rows, start=3):
            for condition in parse_mapping_conditions(cell=row.get("MappingCondition")):
                if condition["kind"] != "motion_paths":
                    continue
                if sheet is None:
                    sheet = workbook.create_sheet(
                        title=motion_path_label(key="sheet", locale=locale)
                    )
                    sheet.append(
                        [
                            (
                                key
                                if key in ("requestSetID", "_Attack")
                                else motion_path_label(key=key, locale=locale)
                            )
                            for key in widths
                        ]
                    )
                for path in condition["paths"]:
                    start, end, trigger = motion_path_frames(path=path)
                    description = separator.join(
                        motion_path_conditions(path=path, locale=locale)
                    )
                    sheet.append(
                        [
                            f"{sheet_name}!{source_row}",
                            _safe_cell(row["MappingName"]),
                            row["requestSetID"],
                            row["_Attack"],
                            f"{path['bankId']}/{path['motionId']}",
                            motion_path_stage(path=path, locale=locale),
                            start,
                            end,
                            trigger,
                            description or None,
                        ]
                    )
                    detail_row += 1
                    source = sheet.cell(row=detail_row, column=1)
                    source.hyperlink = Hyperlink(
                        ref=source.coordinate,
                        location=f"'{source_sheet}'!A{source_row}",
                    )
                    source.style = "Hyperlink"
                    for cell in sheet[detail_row]:
                        cell.alignment = body_alignment
                    sheet.cell(row=detail_row, column=len(widths)).alignment = (
                        wrapped_alignment
                    )
                    if description:
                        lines = math.ceil(
                            _text_width(description) / (widths["conditions"] - 2)
                        )
                        sheet.row_dimensions[detail_row].height = max(
                            21, 15 * lines + 6
                        )
    if sheet is None:
        return
    for cell in sheet[1]:
        cell.fill = HEADER_FILL
        cell.font = Font(bold=True, color="FFFFFF")
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    for index, width in enumerate(widths.values(), start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    sheet.row_dimensions[1].height = 32
    sheet.freeze_panes = "C2"
    sheet.auto_filter.ref = sheet.dimensions


def style_action_value_workbook(
    workbook: Workbook,
    data: ActionValueWorkbookData,
) -> None:
    styles = _body_styles(StylePalette(workbook, "action"))
    for sheet in workbook.worksheets:
        _style_sheet(
            sheet,
            data.columns[sheet.title],
            data.groups[sheet.title],
            styles,
        )


def _style_sheet(
    sheet,
    columns: tuple[str, ...],
    groups: tuple[RowGroup, ...],
    styles: dict,
) -> None:
    # Freeze the mapping names and the two attack columns.
    sheet.freeze_panes = f"{get_column_letter(columns.index('_FixAttack') + 2)}3"
    name_columns = [
        columns.index(name) + 1
        for name in (REFERENCE_NAME_COLUMN, "MappingName")
        if name in columns
    ]
    metadata_start = columns.index("MappingKind") + 1
    sheet.sheet_view.showGridLines = False
    sheet.sheet_view.zoomScale = 85
    sheet.sheet_properties.tabColor = "ED7D31" if sheet.title == "Ammo" else "5B9BD5"
    sheet.row_dimensions[1].height = 30
    sheet.row_dimensions[2].height = 48

    if len(columns) > 1:
        sheet.merge_cells(
            start_row=1,
            start_column=1,
            end_row=1,
            end_column=len(columns),
        )
    source_cell = sheet.cell(1, 1)
    source_cell.fill = PatternFill("solid", fgColor="D9EAF7")
    source_cell.font = Font(italic=True, color="1F4E78")
    source_cell.alignment = Alignment(
        horizontal="left",
        vertical="center",
        wrap_text=True,
    )
    source_cell.border = Border(bottom=Side(style="thin", color="9EADBA"))

    for cell in sheet[2]:
        cell.fill = HEADER_FILL
        cell.font = Font(bold=True, color="FFFFFF")
        cell.alignment = Alignment(
            horizontal="center",
            vertical="center",
            wrap_text=True,
        )
        cell.border = HEADER_BORDER

    wrapped_columns = [
        (columns.index(name) + 1, FIXED_WIDTHS[name] - 2.0)
        for name in ("MappingInternalName", "MappingCondition")
    ]
    for row_index in range(3, sheet.max_row + 1):
        wrapped_lines = max(
            sum(
                max(1, math.ceil(_text_width(line) / width))
                for line in str(sheet.cell(row_index, column).value or "").splitlines()
            )
            for column, width in wrapped_columns
        )
        sheet.row_dimensions[row_index].height = min(
            409.0, max(21.0, 15.0 * wrapped_lines + 6.0)
        )
    column_styles = [
        (
            index in name_columns,
            header in CENTER_COLUMNS,
            header in WRAPPED_COLUMNS or index == metadata_start - 1,
        )
        for index, header in enumerate(columns, start=1)
    ]
    mapped_index = 0
    for group in groups:
        if group.unmapped:
            color_index = 2
        else:
            color_index = mapped_index % len(MAPPED_FILLS)
            mapped_index += 1
        _style_group(sheet, group, styles, color_index, column_styles)

        for name_column in name_columns:
            if not group.unmapped and group.end_row > group.start_row:
                sheet.merge_cells(
                    start_row=group.start_row,
                    start_column=name_column,
                    end_row=group.end_row,
                    end_column=name_column,
                )
            action_cell = sheet.cell(group.start_row, name_column)
            action_cell.font = Font(
                bold=True, color="9C5700" if group.unmapped else "1F1F1F"
            )
            action_cell.alignment = Alignment(
                horizontal="center",
                vertical="center",
                wrap_text=True,
            )

    _set_column_widths(sheet, columns)


def _style_group(
    sheet,
    group: RowGroup,
    styles: dict,
    color_index: int,
    column_styles: list,
) -> None:
    for row_index in range(group.start_row, group.end_row + 1):
        top, bottom = row_index == group.start_row, row_index == group.end_row
        for column_index, column_style in enumerate(column_styles, start=1):
            sheet.cell(row_index, column_index).style = styles[
                (color_index, top, bottom, *column_style)
            ]


def _body_styles(palette: StylePalette) -> dict:
    styles = {}
    for color_index, (row_fill, action_fill) in enumerate(
        zip(
            (*MAPPED_FILLS, UNMAPPED_FILL),
            (*MAPPED_ACTION_FILLS, UNMAPPED_ACTION_FILL),
        )
    ):
        for top in (False, True):
            for bottom in (False, True):
                border = Border(
                    left=VERTICAL_SIDE,
                    right=VERTICAL_SIDE,
                    top=GROUP_SIDE if top else Side(),
                    bottom=GROUP_SIDE if bottom else Side(),
                )
                for highlighted, centered, wrapped in (
                    (False, False, False),
                    (False, False, True),
                    (False, True, False),
                    (False, True, True),
                    (True, False, True),
                ):
                    key = (color_index, top, bottom, highlighted, centered, wrapped)
                    styles[key] = palette.get(
                        key,
                        fill=action_fill if highlighted else row_fill,
                        border=border,
                        alignment=Alignment(
                            horizontal="center" if centered else "left",
                            vertical="center",
                            wrap_text=wrapped,
                        ),
                    )
    return styles


def _set_column_widths(sheet, columns: tuple[str, ...]) -> None:
    last_sample_row = min(sheet.max_row, 251)
    for column_index, header in enumerate(columns, start=1):
        letter = get_column_letter(column_index)
        if header in FIXED_WIDTHS:
            sheet.column_dimensions[letter].width = FIXED_WIDTHS[header]
            continue

        width = max(10.0, _text_width(header) + 2.0)
        for row_index in range(3, last_sample_row + 1):
            width = max(
                width, _text_width(sheet.cell(row_index, column_index).value) + 2.0
            )
        sheet.column_dimensions[letter].width = min(width, 24.0)


def _source_line(sources: tuple[str, ...]) -> str:
    if not sources:
        return "RCOL sources: [none]"
    return f"RCOL sources ({len(sources)}): " + " | ".join(sources)


def _write_boost_sheet(
    workbook: Workbook, data: ActionValueWorkbookData, locale: str
) -> None:
    sheet = workbook.create_sheet(title=boost_label(key="title", locale=locale))
    widths = {
        "scope": 24,
        "condition": 40,
        "subject": 29,
        "move": 36,
        "level": 14,
        "channel": 23,
        "operation": 24,
        "value": 13,
        "ordinary": 16,
        "duration": 16,
        "note": 58,
        "field": 54,
        "source": 80,
    }
    sheet.append([boost_label(key=key, locale=locale) for key in widths])
    for cell in sheet[1]:
        cell.fill = HEADER_FILL
        cell.font = Font(bold=True, color="FFFFFF")
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    sheet.row_dimensions[1].height = 30
    note_column = tuple(widths).index("note") + 1
    for modifier in data.boost_modifiers:
        row = localized_boost_row(
            modifier=modifier,
            locale=locale,
            names=data.boost_names,
        )
        sheet.append([row[key] for key in widths])
        sheet.cell(row=sheet.max_row, column=note_column).alignment = Alignment(
            vertical="center", wrap_text=True
        )
        if row["note"]:
            sheet.row_dimensions[sheet.max_row].height = (
                60 if modifier.operation == "pending" else 32
            )
    for index, width in enumerate(widths.values(), start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    sheet.freeze_panes = "C2"
    sheet.auto_filter.ref = sheet.dimensions
