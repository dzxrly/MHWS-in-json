"""Partial request effects of cRequestActionDesireRecover.

The source GUID is not the final converted ACTION_ID. The caller may continue
only after the explicitly retained conversion/cache boundary returns normally.
"""

from copy import deepcopy
from functools import lru_cache
import json
import uuid

from ..config import (
    CONDITION_FIELDS as FIELDS,
    DESIRE_RECOVER_ARGUMENT as ARGUMENT,
    DESIRE_RECOVER_COMMAND as COMMAND,
    DESIRE_RECOVER_FIELDS,
    DESIRE_RECOVER_STATE_UPDATES as STATE_UPDATES,
    EVIDENCE_DIR,
    VOID_TYPE,
)
from ..native.symbols import method_stem
from ..resources.reader import typed
from .desire_conversion import desire_conversion
from .expressions import combined, compare, runtime
from .values import MissingState, scalar

EVIDENCE_FILE = "desire_recover.v1.json"


@lru_cache(maxsize=1)
def receipt():
    return json.loads((EVIDENCE_DIR / EVIDENCE_FILE).read_text(encoding="utf8"))


def _method(metadata, row):
    name = row["methodBaseName"]
    found = [
        (method, details)
        for method, details in (metadata.get(row["type"]) or {})
        .get("methods", {})
        .items()
        if method_stem(method) == name
        and [parameter.get("type") for parameter in details.get("params", [])]
        == row["parameters"]
        and [parameter.get("modifier") for parameter in details.get("params", [])]
        == row["parameterModifiers"]
        and details.get("returns", {}).get("type") == row["returns"]
        and details.get("impl_flags", "") == row["implFlags"]
    ]
    if len(found) != 1:
        raise ValueError(
            "部分恢复请求的方法身份或签名不唯一：" + row["type"] + "." + name
        )
    return found[0]


def verify_desire_recover(pe, metadata):
    """Check suffix-independent identities, current bytes, fields and enums."""
    proof = receipt()
    if {row["key"]: row["value"] for row in proof["tailWrites"]} != STATE_UPDATES:
        raise ValueError("部分恢复请求的尾部写入声明不一致")
    for row in proof["methods"]:
        _, details = _method(metadata, row)
        start, end = int(row["address"], 16), int(row["end"], 16)
        expected = bytes.fromhex(row["nativeBytes"])
        if (
            int(details.get("function", "0"), 16) != start
            or len(expected) != end - start
            or pe.read(start, end - start) != expected
        ):
            raise ValueError(
                "部分恢复请求的原生实现变化："
                + row["type"]
                + "."
                + row["methodBaseName"]
            )
    for row in proof["fieldChecks"]:
        field = metadata.fields(row["type"]).get(row["field"], {})
        if (
            field.get("type") != row["fieldType"]
            or field.get("offset_from_base") != row["offset"]
        ):
            raise ValueError(
                "部分恢复请求的字段布局变化：" + row["type"] + "." + row["field"]
            )
    for row in proof["enumChecks"]:
        field = (
            (metadata.get(row["type"]) or {}).get("fields", {}).get(row["field"], {})
        )
        if field.get("default") != row["value"]:
            raise ValueError("部分恢复请求的标志位枚举变化：" + row["field"])
    # Resolve the type-guard global through the checked method's RIP operand.
    # No absolute class-symbol slot becomes a second dispatch identity.
    from capstone import Cs, CS_ARCH_X86, CS_MODE_64, CS_OP_MEM

    decoder = Cs(CS_ARCH_X86, CS_MODE_64)
    decoder.detail = True
    for check in proof["classChecks"]:
        row = next(
            row
            for row in proof["methods"]
            if row["type"] == check["type"]
            and row["methodBaseName"] == check["methodBaseName"]
        )
        address = int(row["address"], 16) + check["instructionOffset"]
        instruction = next(decoder.disasm(pe.read(address, 15), address), None)
        if instruction is None or instruction.mnemonic != "cmp":
            raise ValueError("部分恢复请求的工作类型检查指令变化")
        operand = instruction.operands[check["operandIndex"]]
        if operand.type != CS_OP_MEM or instruction.reg_name(operand.mem.base) != "rip":
            raise ValueError("部分恢复请求的工作类型检查来源变化")
        slot = instruction.address + instruction.size + operand.mem.disp
        expected_type = (metadata.get(check["expectedType"]) or {}).get("address")
        if not expected_type or int.from_bytes(pe.read(slot, 8), "little") != int(
            expected_type, 16
        ):
            raise ValueError("部分恢复请求的工作类型检查身份变化")
    return True


def _evidence():
    return [
        {key: row[key] for key in ("type", "method", "address", "end")}
        for row in receipt()["methods"]
    ]


def _guid(argument, field):
    value = scalar(argument.get(field))
    if not isinstance(value, str):
        raise MissingState("部分恢复请求缺少来源 GUID：" + field)
    try:
        uuid.UUID(value)
    except ValueError as error:
        raise MissingState("部分恢复请求的来源 GUID 无效：" + field) from error
    return value


def bind_desire_recovery(node, boundary, table, resources, enemy_id):
    """Bind getActionID's input without promoting it to a converted request."""
    location = node["sourceResource"] + "#" + node["sourceBodyPointer"]
    source = node["requestSource"]
    if (
        node["commandType"] != COMMAND
        or node["argumentType"] != ARGUMENT
        or source["argumentType"] != ARGUMENT
        or boundary["kind"] != "unknown"
        or boundary.get("boundaryKind") != "partial_request_effects"
        or boundary.get("nativeSite") != node["nativeSite"]
        or boundary.get("requestSource") != source
        or boundary.get("convertedActionId") != node["convertedActionId"]
    ):
        raise ValueError(f"{location} 的恢复请求与紧邻转换边界不匹配")
    if any(
        row not in node["semanticEvidence"]
        for row in _evidence()
        if method_stem(name=row["method"]) in {"getActionID", "getActionCategory"}
    ):
        raise ValueError(f"{location} 缺少同版 getActionID 或 getActionCategory 证据")
    selection, _, _ = resources.action_record(
        table=table,
        argument=node["argument"],
        with_category=True,
    )
    overrides = desire_conversion(enemy_id=enemy_id)
    if overrides["rules"]:
        # Cross-check the native targets only in this holder's cached asset.
        # A matching class elsewhere cannot establish the same ACTION_ID.
        path = selection["source"]
        category = selection["actionCategory"]
        asset = resources.read(relative=path)
        records = typed(value=asset["_ActionIDArray"])[1]["_DataArray"]
        for rule in overrides["rules"]:
            target = rule["actionId"]
            index = target["index"]
            actual = (
                typed(value=records[index])[1].get("_Class")
                if 0 <= index < len(records)
                else "下标越界"
            )
            if category != target["category"] or actual != target["actionClass"]:
                raise ValueError(
                    f"{enemy_id} 受击转换目标与 {path} 的 _ActionIDArray[{index}] 不一致，"
                    f"原生证据为类别 {target['category']}、{target['actionClass']}，"
                    f"资源为类别 {category}、{actual}"
                )
    selection.update(
        sourceResource=node["sourceResource"],
        sourceBodyPointer=node["sourceBodyPointer"],
    )
    for key, value in selection.items():
        if key in source and source[key] != value:
            raise ValueError(
                f"{location} 的恢复请求来源 {key} 不一致：{source[key]} / {value}"
            )
    source.update(selection)
    source["finalActionIdentityKnown"] = False
    boundary["requestSource"] = deepcopy(x=source)

    # These are intermediate writes inside convertAction, never stateUpdates
    # or an action to enqueue. Later conversion stages retain their boundary.
    converted = node["convertedActionId"]
    converted["combatDamageOverrides"] = overrides
    boundary["convertedActionId"] = deepcopy(x=converted)

    # The cache belongs to this command argument, not to an action GUID shared
    # by several arguments. A missing holder bypasses even a populated cache.
    key = f"desire_action:{location}"
    node["argumentCacheBoundary"]["selection"] = {
        "guard": runtime(
            key=key + ":holder",
            source="ArgumentSetting.getActionID(_EditAssetIndex) != null",
        ),
        "false": dict(
            source="static_default",
            cacheWrite=False,
        ),
        "true": {
            "guard": runtime(
                key=key + ":has_value",
                source="cSelectActionArgBase._ActionID.HasValue (+0x30)",
            ),
            "true": {"source": "argument_cache", "cacheWrite": False},
            "false": {
                "source": "holder_lookup",
                "cacheWrite": True,
                "categorySource": "holder.getActionCategory()",
                "guard": runtime(
                    key=key + ":guid_found",
                    source="holder._ActionID GUID dictionary.TryGetValue(_EditActionGuid)",
                ),
                "true": {"indexSource": "TryGetValue"},
                "false": {"index": -1},
            },
        },
    }
    action_class = source["actionClass"]
    node["summary"] = f"登记部分已核实的动作恢复请求 · {action_class}"
    boundary["reason"] = node["implementationBoundary"] = (
        f"{action_class} · 没有动作持有者时使用静态默认值。有持有者时优先读取参数缓存，"
        "缓存为空才按动作 GUID 查表，连同持有者的类别一起缓存，未命中时下标为 -1。"
        "受击转换只给出中间结果，后续 SWIM、DYING 和 FieldPitfall 仍可能改写动作。"
        "最终 ACTION_ID 未知，仅在正常返回后应用尾部写入。"
    )


def desire_recover_effect(bound, evidence, *, metadata=None, pe=None):
    """Return a guarded partial mutation and separately guarded tail writes.

    ``stateUpdates`` belong after normal return of the unresolved boundary,
    including when the actor/network guard skips the core request. They are
    instantaneous context facts, not persistent BTable history.
    """
    if bound.get("commandType") != COMMAND:
        return None
    command = receipt()["methods"][0]
    if (
        not evidence
        or evidence.get("type") != COMMAND
        or method_stem(evidence.get("method", "")) != command["methodBaseName"]
        or any(evidence.get(key) != command[key] for key in ("address", "end"))
    ):
        raise ValueError("部分恢复请求与已核实原生入口不匹配")
    if (metadata is None) != (pe is None):
        raise ValueError("核对部分恢复请求需要同时提供 PE 与元数据")
    if pe is not None:
        verify_desire_recover(pe, metadata)
    if bound.get("argumentType") != ARGUMENT:
        raise ValueError("部分恢复请求的参数类型不匹配")
    argument = bound.get("argument") or {}
    asset = scalar(argument.get(DESIRE_RECOVER_FIELDS["asset"]))
    if type(asset) is not int:
        raise MissingState("部分恢复请求缺少整数资产索引")
    source = dict(
        kind="resource_action_selection",
        assetIndex=asset,
        actionGuid=_guid(argument, DESIRE_RECOVER_FIELDS["action"]),
        # Serialized metadata only. getActionID does not require a variant.
        parameterVariantGuid=scalar(
            value=argument.get(DESIRE_RECOVER_FIELDS["variant"])
        ),
        argumentType=ARGUMENT,
        finalActionIdentityKnown=False,
        branchedParamGuidReadByCommand=False,
        editTypeReadByCommand=False,
    )
    guard = combined(
        "all",
        runtime("enemy_command_work_valid", FIELDS["command_work_valid_request"]),
        dict(
            kind="not",
            item=runtime("btable_request_action_mask", FIELDS["request_mask"]),
        ),
    )
    actor_guard = combined(
        "any",
        dict(
            kind="not",
            item=runtime("request_actor_net_info_exists", FIELDS["actor_net_info"]),
        ),
        compare(
            "request_actor_host_member_index", -1, source=FIELDS["actor_host_index"]
        ),
        dict(
            kind="compare",
            operator="eq",
            left=runtime("request_actor_host_member_index", FIELDS["actor_host_index"]),
            right=runtime(
                "request_actor_self_member_index", FIELDS["actor_self_index"]
            ),
        ),
    )
    flags = receipt()["tailWrites"]
    effects = [
        dict(
            field=row["field"],
            value=row["value"],
            offset=row["offset"],
            sourceKey=row["key"],
            applyWhen="requestGuard true and command returns normally; independent of actorRequestGuard",
        )
        for row in flags
    ]
    boundary = "请求来源经过参数缓存和 Extend.convertAction 后，最终 ACTION_ID 仍未知；转换可重定向动作并修改 FieldPitfall 状态。保留这一边界，正常返回后才应用已核实尾部写入并沿调用方真实 next 继续。"
    return dict(
        kind="mutation",
        effect="request_desire_recovery",
        summary="登记部分已核实的动作恢复请求",
        requestImplementation="desire_recovery_partial",
        requestGuard=guard,
        actorRequestGuard=actor_guard,
        requestSource=source,
        convertedActionId=dict(
            status="unknown",
            source="app.cEnemyExtendBase.convertAction output",
            resourceGuidIsFinalIdentity=False,
        ),
        requestEffects=effects,
        stateUpdates=dict(STATE_UPDATES),
        stateUpdateTiming="after_unresolved_boundary_normal_return",
        stateUpdatesPersistent=False,
        writeFacts=deepcopy(flags),
        actorRequestContract=deepcopy(receipt()["actorRequestContract"]),
        argumentCacheBoundary=deepcopy(receipt()["argumentCacheBoundary"]),
        conversionBoundary=deepcopy(receipt()["conversionBoundary"]),
        executionOrder=[
            "requestGuard",
            "getActionID cache/asset lookup",
            "Extend.convertAction",
            "actorRequestGuard controls requestActionCore only",
            "three tail writes after normal return",
            "native caller next",
        ],
        semanticEvidence=[dict(evidence), *_evidence()[1:]],
        commandEffectsComplete=False,
        implementationBoundary=boundary,
        invalidateSnapshot=True,
        returnType=VOID_TYPE,
        continuationStatus="native_caller_continuation",
        continuationAfterBoundary="only after normal return; no Boolean success and no action-completion guarantee",
    )
