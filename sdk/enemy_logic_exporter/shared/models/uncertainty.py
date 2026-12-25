"""Measure which player-tree conditions stay undecided, to steer rule work.

A condition is uncertain when its outcome cannot be decided even after every
player-settable input (distance, angle, anger, timers ...) is known: it still
depends on an ``unknown`` leaf or on a runtime key the scenario does not fix.
Random draws are probabilities, not uncertainty, and are counted separately.
"""

from collections import Counter, defaultdict
import json
from pathlib import Path
import re

INPUT = "input"
GROUP = "与玩家战斗"


def evaluate(expression, scenario, inputs):
    op = expression.get("op")
    if op == "table_history_interval":
        from ..logic.table_history_formula import evaluate_interval

        if all(expression[key] in scenario for key in ("drawKey", "maxKey", "minKey")):
            return evaluate_interval(expression, scenario)
        return (
            INPUT
            if all(
                expression[key] in scenario or expression[key] in inputs
                for key in ("maxKey", "minKey")
            )
            else None
        )
    if op == "compare":
        key = expression["key"]
        if key in scenario:
            value, expected = scenario[key], expression["value"]
            if type(value) is not type(expected) and not (
                isinstance(value, (int, float)) and isinstance(expected, (int, float))
            ):
                return None
            return {
                "eq": value == expected,
                "ne": value != expected,
                "lt": value < expected,
                "le": value <= expected,
                "gt": value > expected,
                "ge": value >= expected,
            }[expression["operator"]]
        return INPUT if key in inputs else None
    if op == "not":
        result = evaluate(expression["item"], scenario, inputs)
        return result if result in (None, INPUT) else not result
    if op in ("all", "any"):
        results = [evaluate(item, scenario, inputs) for item in expression["items"]]
        dominant = op == "any"
        if dominant in results:
            return dominant
        if None in results:
            return None
        return INPUT if INPUT in results else not dominant
    return None


def reachable(view, group=GROUP):
    nodes, seen = view["nodes"], set()
    pending = [e["id"] for e in view["entries"] if e.get("group") == group]
    while pending:
        key = pending.pop()
        if key in seen or key not in nodes:
            continue
        seen.add(key)
        node = nodes[key]
        for role in (
            "true",
            "false",
            "next",
            "target",
            "resume",
            "fallback",
            "dispatch",
        ):
            if node.get(role):
                pending.append(node[role])
        pending.extend(c["target"] for c in node.get("candidates", []))
    return seen


def _player_conditions(view):
    scenario, inputs = view["scenario"]["inputs"], view["inputs"]
    for key in reachable(view=view):
        node = view["nodes"][key]
        if node["kind"] == "condition":
            random = (
                node.get(
                    "presentation",
                    {},
                ).get("category")
                == "random"
            )
            uncertain = (
                not random
                and evaluate(
                    expression=node["condition"],
                    scenario=scenario,
                    inputs=inputs,
                )
                is None
            )
            yield key, random, uncertain


def measure(model):
    view = model["playerView"]
    raw = {
        f"{t['tableGuid']}/{n['id']}": n for t in model["tables"] for n in t["nodes"]
    }
    result = dict(conditions=0, random=0, uncertain=0, commands=Counter())
    for key, random, uncertain in _player_conditions(view=view):
        result["conditions"] += 1
        if random:
            result["random"] += 1
        elif uncertain:
            node = view["nodes"][key]
            result["uncertain"] += 1
            source = raw.get(key, {})
            command = (
                source.get("commandType") or source.get("summary") or node["title"]
            )
            result["commands"][str(command).rsplit(".", 1)[-1]] += 1
    return result


def uncertainty_report(models_dir, top=30):
    total = Counter()
    commands = Counter()
    monsters = {}
    for path in sorted(Path(models_dir).glob("em*.v*.json")):
        model = json.loads(path.read_text(encoding="utf8"))
        if model.get("storage"):
            raise ValueError("不确定性报告需要 .tmp 中的完整研究模型")
        result = measure(model)
        commands.update(result.pop("commands"))
        total.update(result)
        monsters[model["enemyId"]] = result
    return dict(
        total=dict(total),
        monsters=monsters,
        topCommands=commands.most_common(top),
    )


def _unknown_reasons(expression, out):
    kind = expression.get("kind")
    if kind == "unknown":
        out.add(expression.get("reason", ""))
    elif kind == "predicate" and expression["predicate"].get("status") != "verified":
        out.add("规则未核实：" + str(expression["predicate"].get("status")))
    elif kind in ("all", "any"):
        for item in expression["items"]:
            _unknown_reasons(item, out)
    elif kind == "not":
        _unknown_reasons(expression["item"], out)


def unknown_census(models_dir, top=40, *, baseline=None):
    """Group every condition with an unknown part by command and by reason.

    Unlike ``uncertainty_report`` this covers all tables (ecology, other
    monsters, unattached parts), so it shows the largest classes to work on.
    The total equals the summed ``coverage.unknownConditions``.
    """
    from ..logic.expressions import expression_unknown

    if baseline is not None:
        return _compare_census(
            models_dir=models_dir,
            baseline=baseline,
            top=top,
        )

    commands, reasons, total = Counter(), Counter(), 0
    for path in sorted(Path(models_dir).glob("em*.v*.json")):
        model = json.loads(path.read_text(encoding="utf8"))
        if model.get("storage"):
            raise ValueError("分类统计需要 .tmp 中的完整研究模型")
        for table in model["tables"]:
            for node in table["nodes"]:
                if node["kind"] != "condition":
                    continue
                expression = node.get("expression")
                if expression is None:
                    if node["predicate"].get("status") == "verified":
                        continue
                    found = {"规则未核实：" + str(node["predicate"].get("status"))}
                elif expression_unknown(expression):
                    found = set()
                    _unknown_reasons(expression, found)
                else:
                    continue
                total += 1
                command = node.get("commandType") or node.get("expectedCommandType")
                commands[str(command or "（命令外的流程条件）").rsplit(".", 1)[-1]] += 1
                reasons.update(reason[:80] for reason in found)
    return dict(
        unknownConditions=total,
        topCommands=commands.most_common(top),
        topReasons=reasons.most_common(top),
    )


def _native_position(table, node):
    """Compare offsets within the table method, keeping distinct call contexts."""
    evidence = table.get("evidence") or {}
    identity = re.fullmatch(
        pattern=r"(0x[0-9a-fA-F]+)((?:-variant-[0-9]+)?(?:-[a-z]+)*)",
        string=node.get("nativeNodeIdentity") or "",
    )
    if (
        not identity
        or identity[1] != node.get("nativeSite")
        or not evidence.get("type")
    ):
        return None
    try:
        start = int(
            evidence["address"],
            base=16,
        )
        end = int(
            evidence["end"],
            base=16,
        )
        site = int(
            identity[1],
            base=16,
        )
    except (KeyError, TypeError, ValueError):
        return None
    if start <= site < end:
        return evidence["type"], site - start, identity[2]
    return None


def _snapshots(directory, *, baseline, counts_only=False):
    """Keep condition identities and outcomes, never both sets of full graphs."""
    from ..logic.expressions import expression_unknown
    from .io import expand_shared_values
    from .roster import PUBLISHED_ROSTER_NAME

    models = {}
    for path in sorted(Path(directory).glob(pattern="em*.v*.json")):
        document = json.loads(s=path.read_text(encoding="utf8"))
        compact = "storage" in document
        if compact and not baseline:
            raise ValueError(f"--models 需要完整研究模型：{path}")
        if baseline:
            if models and compact != counts_only:
                raise ValueError(f"基准目录混用了完整模型和精简模型：{directory}")
            counts_only = compact
        model = expand_shared_values(document=document)
        enemy = model["enemyId"]
        if enemy in models:
            raise ValueError(f"重复怪物 {enemy}：{path}")
        view = model.get("playerView")
        if not view or not any(
            entry.get("group") == GROUP
            and entry["id"]
            in view.get(
                "nodes",
                {},
            )
            for entry in view.get(
                "entries",
                [],
            )
        ):
            raise ValueError(f"比较需要含 playerView 的玩家模型：{path}")
        if not model.get("tables") or not model.get("sources"):
            raise ValueError(f"缺少行为表或资源来源：{path}")
        player = {key: uncertain for key, _, uncertain in _player_conditions(view=view)}
        metrics = dict(
            unknownConditions=0,
            unknownFlowNodes=model["coverage"]["unknownFlowNodes"],
            weightedSelections=model["coverage"]["weightedSelections"],
            playerConditions=len(player),
            uncertain=sum(player.values()),
            connectedActions=view["coverage"]["connectedActions"],
            unattachedEntries=view["coverage"]["unattachedEntries"],
        )
        sites = defaultdict(list)
        for table in model["tables"]:
            guid, resource = table["tableGuid"], table.get("resource")
            if not table.get("sharedCombatEvent") and (
                not resource or resource not in model["sources"]
            ):
                raise ValueError(f"{path} 行为表 {guid} 缺少来源资源：{resource}")
            for node in table["nodes"]:
                if node["kind"] != "condition":
                    continue
                unknown = (
                    expression_unknown(expression=node["expression"])
                    if "expression" in node
                    else node["predicate"].get("status") != "verified"
                )
                metrics["unknownConditions"] += unknown
                command = node.get("commandType")
                binding = None
                if not counts_only:
                    command = command or node.get("expectedCommandType")
                    if resource and command:
                        binding = (
                            node.get("commandIndex"),
                            node.get("argumentIndex"),
                            _native_position(
                                table=table,
                                node=node,
                            ),
                        )
                # Local IDs only join the player view within this one model.
                key = f"{guid}/{node['id']}"
                sites[guid, resource, command, binding].append(
                    (
                        node["id"],
                        unknown,
                        player.get(key),
                        node.get("nativeNodeIdentity"),
                    )
                )
        if sum(len(t["nodes"]) for t in model["tables"]) != len(view["nodes"]):
            raise ValueError(f"玩家视图与行为表的节点数不一致：{path}")
        models[enemy] = metrics, sites
    if not models:
        raise ValueError(f"没有怪物模型 em*.v*.json：{directory}")
    roster = Path(directory) / PUBLISHED_ROSTER_NAME
    if roster.is_file():
        missing = (
            set(json.loads(s=roster.read_text(encoding="utf8"))["enemyIds"])
            - models.keys()
        )
        if missing:
            raise ValueError(f"{directory} 缺少名单中的怪物模型：{sorted(missing)}")
    return models, counts_only


def _changes(before, after):
    return {
        key: dict(
            before=before[key],
            after=after[key],
            delta=after[key] - before[key],
        )
        for key in dict.fromkeys([*before, *after])
    }


def _unknown_changes(before, after, *, player, top):
    """Compare unknowns within each enemy and source before aggregating."""
    groups = {"increased": {}, "decreased": {}}
    totals = {direction: Counter() for direction in groups}
    affected = set()
    field = 2 if player else 1
    for enemy in sorted(before.keys() | after.keys()):
        old = before.get(
            enemy,
            (None, {}),
        )[1]
        new = after.get(
            enemy,
            (None, {}),
        )[1]
        for site in dict.fromkeys([*old, *new]):
            guid, resource, command, binding = site
            left, right = old.get(
                site,
                [],
            ), new.get(
                site,
                [],
            )
            was = [row for row in left if row[field]]
            now = [row for row in right if row[field]]
            counts_only = binding is None or binding[2] is None
            if len(was) == len(now) and (
                not was or len(left) == len(right) or counts_only
            ):
                continue
            if counts_only:
                change = "countOnly"
                was, now = was[len(now) :], now[len(was) :]
            elif len(left) > 1 or len(right) > 1:
                change = "ambiguous"
            elif (
                left
                and right
                and left[0][field] is not None
                and right[0][field] is not None
            ):
                change = "samePosition"
            else:
                change = "unmatched"
            affected.add(enemy)
            for direction, rows in (("increased", now), ("decreased", was)):
                if not rows:
                    continue
                totals[direction][change] += len(rows)
                commands = groups[direction]
                if command not in commands:
                    example = dict(
                        enemyId=enemy,
                        tableGuid=guid,
                        resource=resource,
                        nodeId=rows[0][0],
                        change=change,
                    )
                    if binding is not None:
                        example.update(
                            commandIndex=binding[0],
                            argumentIndex=binding[1],
                            nativeNodeIdentity=rows[0][3],
                        )
                    commands[command] = dict(
                        commandType=command,
                        count=0,
                        byMatch=Counter(),
                        monsters=Counter(),
                        example=example,
                    )
                group = commands[command]
                group["count"] += len(rows)
                group["byMatch"][change] += len(rows)
                group["monsters"][enemy] += len(rows)
    report = {}
    for direction, commands in groups.items():
        report[direction] = dict(
            count=sum(totals[direction].values()),
            byMatch=totals[direction],
            commandCount=len(commands),
            topCommands=sorted(
                commands.values(),
                key=lambda row: -row["count"],
            )[
                : max(
                    0,
                    top,
                )
            ],
        )
    return report, affected


def _compare_census(models_dir, baseline, top):
    before, compact = _snapshots(
        directory=baseline,
        baseline=True,
    )
    after, _ = _snapshots(
        directory=models_dir,
        baseline=False,
        counts_only=compact,
    )
    all_tables, changed = _unknown_changes(
        before=before,
        after=after,
        player=False,
        top=top,
    )
    battle, player_changed = _unknown_changes(
        before=before,
        after=after,
        player=True,
        top=top,
    )
    monsters = {}
    old_total, new_total = Counter(), Counter()
    for enemy in sorted(before.keys() | after.keys()):
        old = Counter(before[enemy][0]) if enemy in before else Counter()
        new = Counter(after[enemy][0]) if enemy in after else Counter()
        old_total.update(old)
        new_total.update(new)
        if (
            old != new
            or enemy in changed
            or enemy in player_changed
            or enemy not in before
            or enemy not in after
        ):
            monsters[enemy] = _changes(
                before=old,
                after=new,
            )
    return dict(
        comparison="countsOnly" if compact else "positionsAndCounts",
        addedEnemies=sorted(after.keys() - before.keys()),
        removedEnemies=sorted(before.keys() - after.keys()),
        total=_changes(
            before=old_total,
            after=new_total,
        ),
        monsters=monsters,
        allTables=all_tables,
        playerBattle=battle,
    )
