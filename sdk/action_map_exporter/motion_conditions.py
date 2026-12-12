"""Reviewed OBT motion filters and conditional HunterBasic events."""

from .models import ActionSeed, MotionTarget, MotlistRequestSetEvent, MotionSetHit
from .motion_catalogs import FILTER_FIELDS
from .pe import PeImage

# The four constructors set cChargeAttackBase's enable byte at +0x108.
# The unenhanced cSpiritVerticalSlash also uses 20/248 but lacks this write.
_DARK_WAVE = {
    "app.Wp00Action.cVerticalSlash": (20, 213, 0x1493905D9),
    "app.Wp00Action.cStrongVerticalSlash": (20, 237, 0x1497B90E9),
    "app.Wp00Action.cSpiritVerticalSlash2": (20, 248, 0x14C1FB21F),
    "app.Wp00Action.cSpiritVerticalSlashLv4": (520, 75, 0x14C1FB5E9),
}

_BRANCHES = {
    ("app.Wp03Action.cMikiriSlash", 20, 290): ("red", ("0x14b6212e8", "0x14b6214fb")),
    ("app.Wp05Action.cMStart1", 20, 267): (
        "horn_neutral",
        ("0x145ef9926", "0x145efa6a1", "0x145efa777", "0x145efa20d"),
    ),
    ("app.Wp05Action.cWpSlidingSpOn", 20, 267): (
        "horn_sliding",
        (
            "0x14801b086",
            "0x14801ae51",
            "0x145ef9926",
            "0x145efa6a1",
            "0x145efa777",
            "0x145efa20d",
        ),
    ),
    ("app.Wp05Action.cJumpM_StartLand", 20, 354): (
        "horn_landing",
        ("0x14be55456", "0x145ef9dcb", "0x145efa3f7", "0x145efa20d"),
    ),
}


def verify_motion_rules(*, image: PeImage) -> None:
    """Reject drift at OBT instruction sites outside the existing collider receipts."""
    for address, encoded in (
        # Sequence selection, then Player.pfb attack group.
        (0x140403443, "0fb740400fa3f80f82ea000000"),
        (0x140403474, "4c8928"),
        (0x14040354C, "e80f3c740e"),
        (0x140F50588, "c780a400000001000000"),
        # isWearActiveMantle(4), filter registration, charge and enhancement.
        (0x1402DF350, "41b804000000e845e63105"),
        (0x1402DF4FC, "e88fbc1f05"),
        (0x140BBDC3E, "e8ad050000"),
        (0x140BBDC66, "e825d59104"),
        (0x14C1FB08C, "e8ff002ef9"),
        # Enable, charge >= 3, checkSkillActive, _ShootTrg and createShell(1).
        (0x1493905D7, "b001888608010000"),
        (0x1497B90E7, "b001888608010000"),
        (0x14C1FB1EB, "b301"),
        (0x14C1FB21F, "889e08010000"),
        (0x14C1FB5E7, "b001888608010000"),
        (0x145F70F3C, "80be0801000000740d83bbc4010000030f8db6010000"),
        (0x145F71133, "41b8f1000000e852bf57ff84c00f840cfeffffc6860a01000001"),
        (0x140BBDC82, "80be0a010000000f8582010000"),
        (0x140BBDE27, "803800c600000f845cfeffff"),
        (0x140BBE1BE, "41b8010000004989d9e8c40feaff"),
    ):
        expected = bytes.fromhex(encoded)
        if (
            image.read_function_bytes(
                virtual_address=address,
                requested_length=len(expected),
            )
            != expected
        ):
            raise ValueError(f"OBT 动画或碰撞规则指令变化: {address:#x}")


def _filters(*, path: dict, track: dict, scope: str, proof: dict) -> None:
    if not track:
        return
    positive, p1, p2, negative, n1, n2 = (track[name] for name in FILTER_FIELDS)
    # WpCommon_MotSeqFilter.Active_ASkill005 is shared by every weapon.
    if (positive ^ negative) & 0x200000:
        path["mantle"] = bool(positive & 0x200000)
        proof["mantleAddresses"] = ["0x1402df316", "0x1402df356", "0x1402df4fc"]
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
            proof["chargeFilterAddresses"] = ["0x140bbdc3e", "0x140bbdc66"]
        if (positive ^ negative) & 0x200:
            path["enhanced"] = bool(positive & 0x200)
            proof["reinforcedFlagAddress"] = "0x14c1fb08c"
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
    )
    branch = _BRANCHES.get((action.class_name, target.bank_id, target.motion_id))
    if (
        action.scope == "Wp05"
        and (target.bank_id, target.motion_id) == (20, 267)
        and not branch
    ):
        branch = _BRANCHES[("app.Wp05Action.cMStart1", 20, 267)]
    if branch:
        path.update(
            branch=branch[0],
            actionClass=action.class_name,
        )
        proof["branchAddresses"] = list(branch[1])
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


def dark_wave_paths(*, action: ActionSeed, hit: MotionSetHit):
    rule = _DARK_WAVE.get(action.class_name)
    target = hit.target
    if (
        not rule
        or action.scope != "Wp00"
        or hit.action_class != action.class_name
        or (target.bank_id, target.motion_id) != rule[:2]
        or not hit.method_name.startswith(".ctor")
    ):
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
            "shellEnableAddress": hex(rule[2]),
            "chargeCheckAddress": "0x145f70f45",
            "skillCheckAddress": "0x145f71139",
            "shootTriggerAddress": "0x140bbde27",
            "shellIndexAddress": "0x140bbe1be",
            "createShellAddress": "0x140bbe1c7",
        }
        if target.motion_id == 248:
            proof["baseUpdateAddress"] = "0x14c1fb108"
        elif target.bank_id == 520:
            proof["baseUpdateAddress"] = "0x141051c6b"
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
        )
        yield path, proof
