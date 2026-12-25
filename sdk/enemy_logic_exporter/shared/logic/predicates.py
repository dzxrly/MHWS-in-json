"""Verified logical comparisons under a valid command-work context.

Missing state is unknown. These comparisons do not simulate native floating-point
vector arithmetic, target selection, or the game loop bit for bit.
"""

import json
from pathlib import Path
from ..config import (
    ENEMY_CONTEXT_TYPE,
    RULES_PATH,
)
from .values import scalar, enum_number, MissingState, Outcome, number, required
from .monster_rules import rule_kind
from .command_effects import _float32

# CheckStatus.execute_AIState dispatches on the argument enum, not the
# AI manager's enum. AREA_MOVE_COMBAT also accepts AREA_MOVE_CHILD.
AI_STATE_SELECTORS = {
    0: (1,),
    1: (2,),
    2: (3,),
    3: (6,),
    9: (7,),
    10: (8, 9),
    11: (4,),
    13: (10,),
}
AI_INTERRUPT_SELECTORS = {5: 5, 7: 24, 8: 25, 14: 14}


def _reviewed_variant(rule, values):
    """A reviewed dispatcher only certifies the cases traced to their result."""
    if rule["kind"] == "angle":
        return (
            enum_number(value=values["base"]) in (0, 1, 2, 3)
            and enum_number(value=values["option"]) == 0
            and enum_number(value=values["option2"]) == 0
        )
    if rule["kind"] == "distance":
        axis = enum_number(value=values["axis"])
        return enum_number(value=values["base"]) == 0 and (
            axis in (0, 1)
            and enum_number(value=values["compare"]) in (0, 1)
            or axis == 2
            and enum_number(value=values["height"]) in (0, 1, 2)
        )
    if rule["kind"] == "self_status":
        category = enum_number(value=values["category"])
        if category == 1:
            holder = values["stand"]
            return (
                enum_number(value=holder["STRUCT__Value_Type"]) in (0, 1, 2)
                and type(holder["STRUCT__Value_Value"]) is int
            )
        if category == 3:
            return (
                str(object=enum_number(value=values["status"]))
                in rule["statusBindings"]
            )
        if category == 5:
            selector = enum_number(value=values["ai"])
            return selector in AI_STATE_SELECTORS or selector in AI_INTERRUPT_SELECTORS
        return category == 4
    return True


class RuleRegistry:
    def __init__(self, data):
        if data.get("schemaVersion") != 1:
            raise ValueError("不支持的行动判断规则版本")
        self.data = data
        self.by_command = {r["commandType"]: r for r in data["rules"]}
        self.by_argument = {
            r["argumentType"]: r for r in data["rules"] if r["argumentType"]
        }
        if len(self.by_command) != len(data["rules"]):
            raise ValueError("规则存在重复命令类型")

    @classmethod
    def load(cls, path=None):
        path = Path(path) if path is not None else RULES_PATH
        return cls(json.loads(Path(path).read_text(encoding="utf-8")))

    def bind(self, command_type, argument_type, argument):
        rule = self.by_command.get(command_type)
        if rule is None:
            return {
                "status": "unknown",
                "commandType": command_type,
                "argumentType": argument_type,
                "argument": argument,
                "summary": "尚未核实此命令的原生判断语义",
            }
        if rule["argumentType"] != argument_type:
            raise ValueError(f"命令与参数类型不匹配：{command_type} / {argument_type}")
        missing = set(rule["bindings"].values()) - argument.keys()
        if missing:
            raise ValueError(f"判断参数缺少字段：{sorted(missing)}")
        values = {
            role: scalar(argument[field]) for role, field in rule["bindings"].items()
        }
        if not _reviewed_variant(
            rule=rule,
            values=values,
        ):
            return dict(
                status="unknown",
                commandType=command_type,
                argumentType=argument_type,
                argument=argument,
                summary="此命令的参数分支尚未核实",
            )
        return {
            "status": "verified",
            "commandType": command_type,
            "argumentType": argument_type,
            "kind": rule["kind"],
            "scope": rule["scope"],
            "summary": rule["summary"],
            "values": values,
            "argument": argument,
            "contextBinding": rule["contextBinding"],
            "evidence": rule["evidence"],
        }

    def evaluate(self, bound, context):
        if bound.get("status") != "verified":
            return Outcome(None, bound.get("summary", "未知判断"))
        if context.get("valid_command_work") is False:
            return Outcome(False, "命令上下文无效")
        try:
            truth = self._evaluate(bound, context)
        except (MissingState, KeyError, TypeError, ValueError) as error:
            return Outcome(None, str(error))
        return Outcome(bool(truth), bound["summary"])

    def _scaled_threshold(self, bound, context):
        """Resource threshold * scale + offset; COMBAT_EM uses the CombatEm fields."""
        modifiers = self.by_command[bound["commandType"]]["distanceModifiers"]
        trigger = modifiers["triggerAIState"]
        current = (
            enum_number(context["ai_state_current"])
            if "ai_state_current" in context
            else None
        )
        pending = (
            enum_number(context["ai_state_pending"])
            if "ai_state_pending" in context
            else None
        )
        if current == trigger or pending == trigger:
            module = required(required(context, "objects"), modifiers["moduleType"])
            scale = number(required(module, modifiers["scaleField"]))
            offset = number(required(module, modifiers["offsetField"]))
        elif current is not None and pending is not None:
            scale, offset = modifiers["defaultScale"], modifiers["defaultOffset"]
        else:
            scale = number(required(context, "distance_scale"))
            offset = number(required(context, "distance_offset"))
        # Native loads single-precision fields, computes the product and sum
        # in double precision, then converts the threshold back to Single.
        threshold = _float32(value=number(value=bound["values"]["threshold"]))
        return _float32(
            value=threshold * _float32(value=scale) + _float32(value=offset)
        )

    def _evaluate(self, bound, context):
        kind, values = bound["kind"], bound["values"]
        if kind == "occlusion_hits":
            from .navigation_conditions import occlusion_hits

            return occlusion_hits(context)
        if kind == "eat_height":
            # cCheckEatDistance: h = target.y - self.y, as cCheckDistance axis 2.
            measured = number(required(context, "distance:2:0"))
            threshold = self._scaled_threshold(bound, context)
            mode = self.by_command[bound["commandType"]]["heightCompare"].get(
                str(enum_number(values["height"]))
            )
            tests = {
                "abs_gt": lambda: abs(measured) > threshold,
                "gt": lambda: measured > threshold,
                "neg_gt": lambda: -measured > threshold,
                "abs_le": lambda: abs(measured) <= threshold,
            }
            if mode not in tests:
                return False
            return tests[mode]()
        if kind == "distance":
            axis, base = enum_number(values["axis"]), enum_number(values["base"])
            if axis not in (0, 1, 2) or base not in (0, 1):
                raise MissingState("不支持的距离轴或基准位置")
            distance = required(
                mapping=context,
                key=f"distance:{axis}:{base}",
            )
            measured = number(value=distance)
            threshold = self._scaled_threshold(bound, context)
            if axis == 2:
                # HIGH and LOW subtract the two coordinates as doubles.
                # Only IN_SIDE takes the absolute value of a Single delta.
                height = enum_number(values["height"])
                if height == 0:
                    return measured > threshold
                if height == 1:
                    return -measured > threshold
                if height == 2:
                    return abs(_float32(value=measured)) < threshold
                raise MissingState("不支持的高度比较")
            compare = enum_number(values["compare"])
            if compare not in (0, 1):
                raise MissingState("不支持的近远比较")
            measured = _float32(value=measured)
            return measured < threshold if compare == 0 else measured > threshold
        if kind == "angle":
            if enum_number(values["option"]) or enum_number(values["option2"]):
                raise MissingState("角度 Option 特殊分支尚未固化")
            base = enum_number(values["base"])
            if base not in (0, 1, 2, 3):
                raise MissingState("不支持的角度基准")
            vectors_valid = required(context, "angle_vectors_valid")
            if type(vectors_valid) is not bool:
                raise MissingState("角度向量有效性必须是布尔值")
            if not vectors_valid:
                return False
            angle = number(required(context, f"angle:{base}"))
            if not 0 <= angle <= 180:
                raise MissingState("相对夹角必须在 0 到 180 度之间")
            return angle <= number(values["width"]) * 0.5
        if kind == "timer":
            timer = required(required(context, "timers"), str(values["variable"]))
            return number(timer) <= 0
        if kind == "variable_bool":
            actual = required(required(context, "variables"), str(values["variable"]))
            expected = values["value"]
            if type(actual) is not bool or type(expected) is not bool:
                raise MissingState("布尔变量或期望值不是布尔值")
            return actual == expected
        if kind == "variable_float":
            actual = number(
                required(required(context, "variables"), str(values["variable"]))
            )
            target = number(values["value"])
            tolerance = self.by_command[bound["commandType"]]["equalityTolerance"]
            compare = enum_number(values["compare"])
            result = {
                0: lambda: abs(actual - target) < tolerance,
                1: lambda: abs(actual - target) >= tolerance,
                2: lambda: actual > target,
                3: lambda: actual < target,
                4: lambda: actual >= target,
                5: lambda: actual <= target,
            }.get(compare)
            if result is None:
                raise MissingState("不支持的浮点比较方式")
            return result()
        if kind == "self_status":
            category = enum_number(values["category"])
            if context.get("enemy_context_enabled") is False:
                return False
            if category == 3:
                selector = enum_number(scalar(bound["argument"]["Status"]))
                status = (
                    self.by_command[bound["commandType"]]
                    .get("statusBindings", {})
                    .get(str(selector))
                )
                if status is None:
                    raise MissingState("此状态子分类尚未固化")
                state = required(required(context, "objects"), ENEMY_CONTEXT_TYPE)
                value = required(state, status["contextKey"])
                if type(value) is not bool:
                    raise MissingState("怒或疲劳输入须是原生 getter 的最终布尔结果")
                return value
            if category == 4:
                ratio = number(required(context, "self_health_ratio"))
                return ratio <= number(values["health"]) / 100
            if category == 1:
                state = required(required(context, "objects"), ENEMY_CONTEXT_TYPE)
                holder = values["stand"]
                holder_type = enum_number(holder["STRUCT__Value_Type"])
                expected = number(holder["STRUCT__Value_Value"])
                fixed = required(state, "UniqueStateFixedID")
                if holder_type == 2:
                    return fixed is not None and fixed == expected
                if fixed is not None:
                    return False
                extra = required(state, "ExtraState")
                if holder_type == 1:
                    return extra == expected
                if holder_type == 0:
                    return extra == -1 and required(state, "StandState") == expected
                raise MissingState("不支持的站立状态分类")
            if category == 5:
                selector = enum_number(values["ai"])
                # LEAD/ENTRY/EXIT/RIDE read the next or an existing AI interrupt.
                interrupt = AI_INTERRUPT_SELECTORS.get(selector)
                if interrupt is not None:
                    if context.get("ai_interrupt_next") == interrupt:
                        return True
                    exists = required(context, f"ai_interrupt_exists:{interrupt}")
                    if type(exists) is not bool:
                        raise MissingState("中断存在标志必须是布尔值")
                    return exists or required(context, "ai_interrupt_next") == interrupt
                targets = AI_STATE_SELECTORS.get(selector)
                if targets is None:
                    raise MissingState("此 AI 状态分支尚未固化")
                if (
                    context.get("ai_state_current") in targets
                    or context.get("ai_state_pending") in targets
                ):
                    return True
                current = required(context, "ai_state_current")
                pending = required(context, "ai_state_pending")
                return current in targets or pending in targets
            raise MissingState("此自身状态分类尚未固化")
        binding = bound["contextBinding"]
        state = required(required(context, "objects"), binding["type"])
        if state.get("valid") is False:
            return False
        handler = rule_kind(kind)
        if handler is not None:
            # Monster-specific kinds are evaluated by their own monster module.
            return handler["evaluate"](
                self.by_command[bound["commandType"]], bound, context, state
            )
        if kind == "unique_state":
            return context_value(state, binding) == enum_number(values["value"])
        raise MissingState(f"尚未实现规则：{kind}")


def context_value(state, binding):
    """The integer Extend field named by a verified rule's context binding."""
    actual = number(required(state, binding["field"]))
    if type(actual) is not int:
        raise MissingState("专用内部状态必须是整数")
    return actual
