"""Read original typed JSON, retaining enum numbers, GUIDs and action variants."""

import hashlib
import json
import re
from pathlib import Path, PurePosixPath
from ..logic.values import enum_number, scalar
from ..config import PARAMETER_SELECTION_EVIDENCE, STAGE_ENUM, UNFAIR_COMMON_DATA

EMPTY_GUID = "00000000-0000-0000-0000-000000000000"


class ActionBindingError(ValueError):
    """A known action request has no unique serialized parameter definition."""

    def __init__(self, message, *, reason, context):
        super().__init__(message)
        self.reason = reason
        self.context = {"reason": reason, **context}


def action_request_guid(record):
    """Reviewed cID.ActionGuid getter: nonempty base GUID, otherwise instance GUID."""
    base = record.get("_BaseActionGuid", EMPTY_GUID)
    return record["_InstanceGuid"] if base.casefold() == EMPTY_GUID else base


def typed(value):
    if not isinstance(value, dict) or len(value) != 1:
        raise ValueError("资源不是单一类型包装")
    name, body = next(iter(value.items()))
    if not isinstance(body, dict):
        raise ValueError("资源类型内容不是对象")
    return name, body


def structure_signature(body, factories):
    """Lock native slot layout, permitting edits to resource parameter values."""
    shape = {
        "exportType": body["_ExportBTableType"],
        "guid": body["_ThisGuid"],
        "useExportArgData": body["_UseExportArgData"],
        "argumentTypes": [typed(arg)[0] for arg in body["_CommandArgArray"]],
        "factories": [
            {k: f.get(k) for k in ("_OrderType", "_ArgumentType")} for f in factories
        ],
        "imports": body["_ImportBTableList"],
    }
    return hashlib.sha256(
        json.dumps(
            shape, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode()
    ).hexdigest()


class Resources:
    def __init__(self, natives):
        self.root = Path(natives).resolve()
        self.paths = {
            p.relative_to(self.root).as_posix().casefold(): p
            for p in self.root.rglob("*.json")
        }
        self.cache = {}
        self.accessed = set()

    def resolve(self, relative):
        raw = str(relative).replace("\\", "/")
        path = PurePosixPath(raw)
        if path.is_absolute() or ".." in path.parts or ":" in raw:
            raise ValueError("资源引用不能越出 natives 根目录")
        raw = path.as_posix()
        if not raw.startswith("STM/"):
            raw = "STM/" + raw
        if raw.endswith(".user"):
            raw += ".3.json"
        if not raw.endswith(".json"):
            raise ValueError("构建器只读取资源 JSON")
        key = raw.casefold()
        if key not in self.paths:
            raise FileNotFoundError(raw)
        actual = self.paths[key]
        if not actual.resolve().is_relative_to(self.root):
            raise ValueError("资源实际路径越出 natives 根目录")
        return actual.relative_to(self.root).as_posix()

    def read(self, relative):
        relative = self.resolve(relative)
        self.accessed.add(relative)
        if relative not in self.cache:
            raw = self.paths[relative.casefold()].read_bytes()
            data = json.loads(raw)
            if isinstance(data, list):
                if len(data) != 1:
                    raise ValueError("预期一个资源根对象")
                data = data[0]
            self.cache[relative] = typed(data)[1]
        return self.cache[relative]

    def reference(self, wrapper):
        return self.resolve(typed(wrapper)[1]["path"])

    def unfair_areas(self):
        """Match signed STAGE_Fixed values against this natives tree's own enums."""
        source = "Enums_Internal.json"
        self.accessed.add(source)
        if source not in self.cache:
            enums = json.loads(s=(self.root.parent / source).read_bytes())
            self.cache[source] = enums[STAGE_ENUM], enums[STAGE_ENUM + "_Fixed"]
        stages, fixed = self.cache[source]
        common = self.read(relative=UNFAIR_COMMON_DATA)
        rows = typed(value=common["Insurance"])[1]["UnfairDisableArea"]
        disabled = []
        for wrapper in rows:
            row = typed(value=wrapper)[1]
            value = enum_number(value=row["_Stage"])
            names = [name for name, number in fixed.items() if value == number]
            if len(names) != 1 or names[0] not in stages:
                raise ValueError(
                    f"{UNFAIR_COMMON_DATA} Insurance.UnfairDisableArea._Stage={value} "
                    f"无法唯一关联 {STAGE_ENUM}_Fixed 与 {STAGE_ENUM}"
                )
            disabled.append((stages[names[0]], row["_Area"]))
        packages = self.read(
            relative="STM/GameDesign/Stage/Common/AreaData/AreaPackages.user.3.json"
        )
        areas = sorted(
            {typed(value=row)[1]["_AreaNo"] for row in packages["_DataList"]}
        )
        return stages, areas, disabled

    def package_value(self, enemy_id, spec):
        """One value reached from the monster's own package resource.

        ``spec["package"]`` is the package path with ``{enemy}`` for the full
        ID spelled "Em0001_00_0"; ``spec["fields"]`` follows reference fields
        into other user files and plain or typed fields inside them, mirroring
        a runtime path such as ParamHolder._EmPackage._ParamPack._Basic.
        Returns the value and every resource read on the way.
        """
        source = spec["package"].format(enemy="Em" + enemy_id[2:])
        body, sources = self.read(source), [self.resolve(source)]
        for field in spec["fields"]:
            value = body[field]
            if isinstance(value, dict) and len(value) == 1:
                inner = typed(value)[1]
                if "path" in inner:
                    source = self.reference(value)
                    body = self.read(source)
                    sources.append(source)
                    continue
                value = inner
            body = value
        return body, sources

    def enemy_records(self):
        for suffix in ("", "_MR"):
            source = f"STM/GameDesign/Common/Enemy/EnemyData{suffix}.user.3.json"
            for wrapper in self.read(relative=source)["_Values"]:
                yield source, typed(value=wrapper)[1]

    def large_enemy_ids(self):
        from ..models.roster import build_roster

        return {entry["enemyId"] for entry in build_roster(resources=self)["enemies"]}

    def enemy_name(self, enemy_id, *, language=13):
        matches = [
            (source, row["_EnemyName"])
            for source, row in self.enemy_records()
            if row["_enemyId"].split()[-1] == enemy_id
        ]
        if len(matches) != 1:
            raise ValueError("EnemyData 无法唯一绑定怪物名称：" + enemy_id)
        data_source, guid = matches[0]
        sources = ["STM/GameDesign/Text/Excel_Data/EnemyText.msg.23.json"]
        mr = "STM/GameDesign/Text/Excel_Data/EnemyText_MR.msg.23.json"
        if mr.casefold() in self.paths:
            sources.append(mr)
        names = [
            (source, text)
            for source in sources
            if (
                text := self.message(
                    source=source,
                    guid=guid,
                    language=language,
                )
            )
        ]
        if len(names) != 1:
            raise ValueError("游戏消息的怪物名称或语言列无法唯一绑定：" + enemy_id)
        source, text = names[0]
        return dict(
            displayName=text,
            guid=guid,
            languageId=language,
            source=source,
            enemyDataSource=data_source,
        )

    def message(self, source, *, name=None, guid=None, language=13):
        """One official message text by entry name or GUID; None when absent or empty."""
        source = self.resolve(source)
        self.accessed.add(source)
        if source not in self.cache:
            raw = self.paths[source.casefold()].read_bytes()
            self.cache[source] = json.loads(raw)
        messages = self.cache[source]
        columns = [i for i, v in enumerate(messages["languages"]) if v == language]
        if len(columns) != 1:
            raise ValueError("游戏消息的语言列无法唯一绑定")
        rows = [
            v
            for v in messages["entries"]
            if (name is not None and v["name"] == name)
            or (guid is not None and v["guid"].casefold() == guid.casefold())
        ]
        return rows[0]["content"][columns[0]] or None if len(rows) == 1 else None

    def part_name(self, parts_type, *, language=13):
        """Follow the part type's name GUID; INVALID belongs to the base table."""
        name = str(parts_type).split("] ")[-1]
        for suffix in ("", "_MR"):
            source = (
                f"STM/GameDesign/Common/Enemy/EnemyPartsTypeData{suffix}.user.3.json"
            )
            for wrapper in self.read(relative=source)["_Values"]:
                row = typed(value=wrapper)[1]
                if row["_EmPartsType"].split("] ")[-1] == name:
                    text_source = f"STM/GameDesign/Text/Excel_Data/EnemyPartsTypeName{suffix}.msg.23.json"
                    return (
                        self.message(
                            source=text_source,
                            guid=row["_EmPartsName"],
                            language=language,
                        )
                        or name
                    )
        return name

    def table_references(self, value, *, allow_missing=False):
        if isinstance(value, dict):
            for name, body in value.items():
                if (
                    name == "ace.btable.user_data.BTable"
                    and isinstance(body, dict)
                    and body.get("path")
                ):
                    try:
                        yield self.resolve(body["path"])
                    except FileNotFoundError:
                        if not allow_missing:
                            raise
                else:
                    yield from self.table_references(body, allow_missing=allow_missing)
        elif isinstance(value, list):
            for item in value:
                yield from self.table_references(item, allow_missing=allow_missing)

    def factories(self, table):
        bank = self.read(self.reference(table["_OrderBank"]))
        result = []
        for item in bank["_OrderLists"]:
            orders = self.read(self.reference(typed(item)[1]["_OrderList"]))
            result.extend(typed(f)[1] for f in orders["_CommandFactories"])
        return result

    def factories_by_hash(self, table):
        """Resolve nested condition commands through this table's order bank."""
        bank = self.read(self.reference(table["_OrderBank"]))
        result = {}
        for item in bank["_OrderLists"]:
            orders = self.read(self.reference(typed(item)[1]["_OrderList"]))
            hashes, factories = orders["_CommandHashList"], orders["_CommandFactories"]
            if len(hashes) != len(factories):
                raise ValueError("命令哈希列表与工厂列表长度不一致")
            for identity, factory in zip(hashes, factories):
                factory = typed(factory)[1]
                if identity in result and result[identity] != factory:
                    raise ValueError("同一命令哈希对应不同工厂")
                result[identity] = factory
        return result

    def timer(self, table, guid):
        bank = self.read(self.reference(table["_OrderBank"]))
        sources = set()
        asset = bank["_VariableAsset"]
        if asset is not None:
            sources.add(self.reference(wrapper=asset))
        listed = bank["_VariableListAsset"]
        if listed is not None:
            variable_list = self.read(relative=self.reference(wrapper=listed))
            for item in variable_list["_VariableList"]:
                sources.add(self.reference(wrapper=typed(value=item)[1]["_Variable"]))
        matches = []
        for source in sorted(sources):
            asset = self.read(source)
            for index, item in enumerate(asset.get("TimerValueInfoList", [])):
                type_name, body = typed(item)
                if str(body["InstanceGUID"]).casefold() == str(guid).casefold():
                    matches.append(
                        {
                            "source": source,
                            "sourceBodyPointer": f"/TimerValueInfoList/{index}/{type_name}",
                            "definition": body,
                        }
                    )
        if len(matches) != 1:
            raise ValueError("计时器 GUID 无法唯一绑定")
        return matches[0]

    def action_parameter_entry(self, source, guid, visited=()):
        """Resolve serialized base-action placeholders along their declared owner link."""
        source = self.resolve(source)
        if source in visited:
            raise ValueError("基础动作参数引用成环")
        asset = self.read(source)
        matches = [
            (i, typed(r)[1])
            for i, r in enumerate(asset["_ActionInfoList"])
            if typed(r)[1]["_ActionGuid"].casefold() == str(guid).casefold()
        ]
        if not matches:
            raise ActionBindingError(
                "动作参数无法通过动作 GUID 唯一绑定",
                reason="missing_action_parameter_guid",
                context={
                    "actionGuid": guid,
                    "parameterAsset": source,
                    "parameterResolutionChain": [*visited, source],
                    "baseActionParamReference": asset.get("_BaseActionParam"),
                    "matchingParameterEntries": 0,
                    "parameterBindingEvidence": [dict(PARAMETER_SELECTION_EVIDENCE[1])],
                },
            )
        if len(matches) != 1:
            raise ValueError("动作参数无法通过动作 GUID 唯一绑定")
        index, info = matches[0]
        base = asset.get("_BaseActionParam")
        if (
            base
            and typed(base)[1].get("path")
            and info.get("_IsBaseAction")
            and not info.get("_OverrideOwnerAction")
        ):
            return self.action_parameter_entry(
                self.reference(base), guid, (*visited, source)
            )
        return source, asset, index, info, [*visited, source]

    def action(self, table, argument):
        index = scalar(argument["_EditAssetIndex"])
        guid = scalar(argument["_EditActionGuid"])
        variant = scalar(argument["_EditBranchedParamGuid"])
        bank = self.read(self.reference(table["_OrderBank"]))
        settings = [
            typed(s)[1]
            for s in bank["_CommandArgumentSettingList"]
            if typed(s)[0] == "app.btable.AppBTableUtil.cSelectActionArgSetting"
        ]
        if len(settings) != 1 or type(index) is not int:
            raise ValueError("动作资产索引无法唯一绑定")
        assets = settings[0]["_AssetDataList"]
        if not 0 <= index < len(assets):
            raise ValueError("动作资产索引越界")
        asset = typed(assets[index])[1]
        holder = typed(asset["_Asset"])[1]
        source = self.reference(holder["_ActionID"])
        data = self.read(source)
        records = typed(data["_ActionIDArray"])[1]["_DataArray"]
        matches = [
            typed(r)[1]
            for r in records
            if action_request_guid(typed(r)[1]).casefold() == str(guid).casefold()
        ]
        if len(matches) != 1:
            raise ValueError(f"动作 GUID 无法唯一绑定：{guid}")
        declared_parameter_source = self.reference(asset["_ParamAsset"])
        try:
            (
                parameter_source,
                parameter_asset,
                parameter_index,
                info,
                parameter_chain,
            ) = self.action_parameter_entry(declared_parameter_source, guid)
        except ActionBindingError as error:
            error.context.update(
                assetIndex=index,
                source=source,
                actionGuid=guid,
                parameterVariantGuid=variant,
                declaredParameterAsset=declared_parameter_source,
                actionIdRecord=dict(matches[0]),
                rawArgument=dict(argument),
                tableGuid=table.get("_ThisGuid"),
            )
            raise
        default_parameter = parameter_asset["_ActionClassList"][parameter_index]
        default_parameter_type, _ = typed(default_parameter)
        action_id_class = matches[0]["_Class"]
        requested_variant = str(variant).casefold() != EMPTY_GUID
        use_branched = parameter_asset.get("_IsUseBranchedParam")
        if requested_variant and type(use_branched) is not bool:
            raise ValueError("参数资产缺少已核实的变体启用状态")
        uses_variant = requested_variant and use_branched
        if not uses_variant:
            selected = default_parameter
            parameter_pointer = f"/_ActionClassList/{parameter_index}"
        else:
            variants = typed(parameter_asset["_BranchedParamsList"][parameter_index])[
                1
            ]["_Params"]
            selected_variants = [
                (i, typed(v)[1])
                for i, v in enumerate(variants)
                if typed(v)[1]["_Guid"].casefold() == str(variant).casefold()
            ]
            if len(selected_variants) != 1:
                raise ValueError("所选参数变体不属于请求的动作")
            variant_index, selected_variant = selected_variants[0]
            selected = selected_variant["_ActionClass"]
            parameter_pointer = (
                f"/_BranchedParamsList/{parameter_index}/_Params/{variant_index}"
            )
        parameter_type, parameters = typed(selected)
        parameter_class = parameter_type.split(".")[-1]
        classes_match = parameter_class == action_id_class
        result = {
            "assetIndex": index,
            "actionGuid": guid,
            "instanceActionGuid": matches[0]["_InstanceGuid"],
            "actionGuidBinding": (
                "instance_guid"
                if matches[0].get("_BaseActionGuid", EMPTY_GUID).casefold()
                == EMPTY_GUID
                else "base_guid"
            ),
            "parameterVariantGuid": variant,
            "actionClass": action_id_class,
            "actionIdClass": action_id_class,
            "parameterClass": parameter_class,
            "defaultParameterType": default_parameter_type,
            "parameterClassRelation": (
                "same_class"
                if classes_match
                else (
                    "distinct_branched_parameter_class"
                    if uses_variant
                    else "distinct_default_parameter_class"
                )
            ),
            "parameterSelection": "branched" if uses_variant else "default",
            "parameterBindingEvidence": (
                [dict(row) for row in PARAMETER_SELECTION_EVIDENCE]
                if uses_variant
                else (
                    [dict(PARAMETER_SELECTION_EVIDENCE[1])]
                    if requested_variant or not classes_match
                    else []
                )
            ),
            "source": source,
            "parameterAsset": parameter_source,
            "declaredParameterAsset": declared_parameter_source,
            "parameterResolutionChain": parameter_chain,
            "parameterBodyPointer": parameter_pointer,
            "parameterInfo": info,
            "parameterType": parameter_type,
            "parameters": parameters,
            "parameterOverridesResolved": info["_OverrideSourceActionParamGuid"]
            == "00000000-0000-0000-0000-000000000000",
        }
        if not classes_match:
            result["parameterApplicationReviewed"] = False
        return result
