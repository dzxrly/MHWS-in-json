"""Common voxel veto before EnemyCharacter dispatches to the current Extend."""

from functools import lru_cache
import json

from ..config import EVIDENCE_DIR, EVIDENCE_KEYS
from .expressions import combined, invert, runtime
from .field_checks import reviewed_condition
from .navigation_conditions import _verify_chain


@lru_cache(maxsize=1)
def _proof():
    return json.loads(
        s=(EVIDENCE_DIR / "dive_condition_evidence.v1.json").read_text(encoding="utf8")
    )


def verify_dive(pe, metadata, branch, command, extend):
    proof = _proof()
    for key in ("common", branch):
        _verify_chain(
            pe=pe,
            metadata=metadata,
            document=proof,
            key=key,
            prefix=key,
        )
    entry, override = proof["evidence"][branch][:2]
    if (
        entry["type"] != command
        or override["type"] != extend
        or metadata.get(name=extend)["methods"][override["method"]].get("vtable_index")
        != 164
    ):
        raise ValueError(f"{command} 的潜地命令或 Extend 虚槽变化")
    return True


def dive_condition(branch, expression, inputs, summary, ray):
    rows = _proof()["evidence"]
    success = "dive_voxel_query_succeeded"
    bit = "dive_voxel_ground_attr_bit5"
    found = runtime(
        key=success,
        source="VoxelDataManager.getDataInfoEm 返回值",
    )
    # A failed query bypasses getVoxelData. Only a successful query has a bit.
    voxel_pass = combined(
        "any",
        invert(item=found),
        combined(
            "all",
            found,
            invert(
                item=runtime(
                    key=bit,
                    source="getVoxelData 返回的 _GroundAttr & 0x20 非零",
                )
            ),
        ),
    )
    result = reviewed_condition(
        expression=combined(
            "all",
            voxel_pass,
            expression,
        ),
        evidence=[
            {key: row[key] for key in EVIDENCE_KEYS}
            for group in (branch, "common")
            for row in rows[group]
        ],
        summary=summary,
        inputs={
            success: dict(
                label="怪物当前位置的体素查询成功",
                boolean=True,
            ),
            bit: dict(
                label="查询所得体素带有禁止潜地标记",
                boolean=True,
                hint="只在体素查询成功时读取地面属性的第 5 位（EM_DIVE_NG）。",
            ),
            **inputs,
        },
    )
    result["queryContracts"] = [
        dict(
            query="VoxelDataManager.getDataInfoEm(out info, EnemyCharacter._Context, false, 50, 5, true, null)",
            positionSource="ContextHolder.Transform.Position",
            resultFields=dict(
                querySucceeded=success,
                groundAttrBit5=bit,
            ),
            attributeTest=dict(
                field="getVoxelData(info)._GroundAttr",
                mask=0x20,
                name="EM_DIVE_NG",
            ),
        ),
        ray,
    ]
    return result
