"""Native shell-trigger and child-shell relation scanner for Wp08, Wp11, and Wp13."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .il2cpp_methods import Il2CppMethodCatalog
from .models import ActionSeed
from .motion_catalogs import MotionTargetCatalog
from .pe import PeImage
from .request_sets import RequestSetCatalog
from .shell_requests import ShellRequestResolution
from .shell_trigger_common import NativeCodeCache, ShellGraph
from .shell_trigger_wp08 import EXTRA_TYPES_WP08, scan_wp08
from .shell_trigger_wp11 import EXTRA_TYPES_WP11, scan_wp11
from .shell_trigger_wp13 import EXTRA_TYPES_WP13, resolve_shoot_pipeline, scan_wp13
from .shells import ShellCatalog
from .track_colliders import TrackColliderCatalog

EXTRA_TYPES: set[str] = EXTRA_TYPES_WP08 | EXTRA_TYPES_WP11 | EXTRA_TYPES_WP13


def scan(
    *,
    image: PeImage,
    methods: Il2CppMethodCatalog,
    records: dict[str, dict[str, Any]],
    actions: list[ActionSeed],
    shells: ShellCatalog,
    resolution: ShellRequestResolution,
    motion_targets: MotionTargetCatalog,
    track_colliders: TrackColliderCatalog,
    request_sets: RequestSetCatalog,
    natives_directory: Path,
) -> list[dict[str, Any]]:
    """Trace native Wp08, Wp11, and Wp13 shell emissions and child-shell chains."""
    code_cache = NativeCodeCache(
        image=image,
        function_addresses=methods.function_addresses,
    )
    graph = ShellGraph(
        shells=shells,
        natives_directory=natives_directory,
        resolution=resolution,
    )

    paths = scan_wp08(
        image=image,
        code_cache=code_cache,
        methods=methods,
        records=records,
        actions=actions,
        graph=graph,
        motion_targets=motion_targets,
        track_colliders=track_colliders,
        request_sets=request_sets,
    )
    if not any(action.scope in ("Wp11", "Wp13") for action in actions):
        return paths
    pipeline = resolve_shoot_pipeline(
        records=records,
        code_cache=code_cache,
    )
    return [
        *paths,
        *scan_wp11(
            vtable_bias=pipeline.vtable_bias,
            image=image,
            code_cache=code_cache,
            methods=methods,
            records=records,
            actions=actions,
            graph=graph,
        ),
        *scan_wp13(
            pipeline=pipeline,
            image=image,
            code_cache=code_cache,
            methods=methods,
            records=records,
            actions=actions,
            graph=graph,
        ),
    ]
