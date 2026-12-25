"""Reviewed OBT motion filters and conditional HunterBasic events."""

from .models import ActionSeed, MotionTarget, MotlistRequestSetEvent, MotionSetHit
from .motion_catalogs import FILTER_FIELDS
from .motion_native import MotionProof


def _filters(
    *,
    path: dict,
    track: dict,
    scope: str,
    proof: dict,
    motion_proof: MotionProof | None,
) -> None:
    if not track:
        return
    positive, p1, p2, negative, n1, n2 = (track[name] for name in FILTER_FIELDS)
    if motion_proof is None:
        if any((positive, p1, p2, negative, n1, n2)):
            raise ValueError("动画过滤条件缺少本次原生验证结果")
        return
    # WpCommon_MotSeqFilter.Active_ASkill005 is shared by every weapon.
    if (positive ^ negative) & 0x200000:
        path["mantle"] = bool(positive & 0x200000)
        proof["mantleAddresses"] = list(motion_proof.mantle)
        positive &= ~0x200000
        negative &= ~0x200000
    if scope == "Wp00":
        # Wp00Def.getMotSeqFilterID_ChageLv selects a one-hot internal level.
        if positive & 0x1F in (1, 2, 4, 8, 16):
            path["chargeLevel"] = (positive & 0x1F).bit_length() - 1
            positive &= ~0x1F
        if negative & 0x1F:
            path["excludeChargeMask"] = negative & 0x1F
            negative &= ~0x1F
        if "chargeLevel" in path or "excludeChargeMask" in path:
            proof["chargeFilterAddresses"] = list(motion_proof.charge)
        if (positive ^ negative) & 0x200:
            path["enhanced"] = bool(positive & 0x200)
            proof["reinforcedFlagAddress"] = motion_proof.enhanced
            positive &= ~0x200
            negative &= ~0x200
    if any((positive, p1, p2, negative, n1, n2)):
        path["unknownFilters"] = True


def motion_path(
    *,
    action: ActionSeed,
    target: MotionTarget,
    event: MotlistRequestSetEvent,
    proof: dict,
    motion_proof: MotionProof | None,
) -> dict:
    path = {
        "bankId": target.bank_id,
        "motionId": target.motion_id,
        "startFrame": event.start_frame,
        "endFrame": event.end_frame,
    }
    _filters(
        path=path,
        track=event.track_data,
        scope=action.scope,
        proof=proof,
        motion_proof=motion_proof,
    )
    branch = (
        motion_proof.branches.get((action.class_name, target.motion_set_id))
        if motion_proof is not None
        else None
    )
    if branch:
        name, addresses = branch
        path.update(
            branch=name,
            actionClass=action.class_name,
        )
        proof["branchAddresses"] = list(addresses)
    if action.scope == "Wp00":
        if path.get("mantle"):
            path["stage"] = "additional"
        elif "enhanced" in path:
            path["stage"] = "second"
        elif "chargeLevel" in path:
            # The LV4 motion contains parallel hits. Only the ordinary true
            # charge has a second group selected by the enhancement flag.
            path["stage"] = (
                "first"
                if any(
                    (
                        other.track_data.get("filter0", 0)
                        | other.track_data.get("invalidFilter0", 0)
                    )
                    & 0x200
                    for other in target.events
                )
                else "main"
            )
    return path


def dark_wave_paths(
    *,
    action: ActionSeed,
    hit: MotionSetHit,
    motion_proof: MotionProof | None,
):
    target = hit.target
    if (
        action.scope != "Wp00"
        or hit.action_class != action.class_name
        or not hit.method_name.startswith(".ctor")
    ):
        return
    if motion_proof is None:
        raise ValueError("DARK_WAVE 缺少本次原生验证结果")
    addresses = motion_proof.dark_wave.get((action.class_name, target.motion_set_id))
    if addresses is None:
        return
    if not target.shoot_triggers:
        raise ValueError(
            f"{target.motlist_source_path} motionId={target.motion_id} 缺少有效 HunterBasic._ShootTrg"
        )
    for trigger in target.shoot_triggers:
        frame = trigger["triggerFrame"]
        proof = {
            **trigger,
            "startFrame": frame,
            "endFrame": None,
            "propertyPath": "_ShootTrg",
            **addresses,
        }
        path = {
            "bankId": target.bank_id,
            "motionId": target.motion_id,
            "startFrame": frame,
            "endFrame": None,
            "triggerFrame": frame,
            "stage": "shell",
            "actionClass": action.class_name,
            "minChargeLevel": 3,
            "skill": "HunterSkill_240",
        }
        _filters(
            path=path,
            track=trigger,
            scope=action.scope,
            proof=proof,
            motion_proof=motion_proof,
        )
        yield path, proof
