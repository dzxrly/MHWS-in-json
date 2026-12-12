from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import struct
import tempfile
import unittest

from sdk.action_map_exporter.il2cpp_methods import Il2CppMethodCatalog, MotionField
from sdk.action_map_exporter.models import Il2CppMethod, MotionTarget
from sdk.action_map_exporter.motion_catalogs import MotionTargetCatalog
from sdk.action_map_exporter.motion_fields import ConstructorMotionScanner
from sdk.action_map_exporter.scanners import MotionSetScanner


@dataclass
class CodeImage:
    functions: dict[int, bytes]

    def read_function_bytes(self, address: int, size: int) -> bytes:
        return self.functions.get(address, b"")[:size]

    def read_rdata(self, *, address: int, size: int) -> bytes:
        if address != 0x3000:
            return b""
        return bytes.fromhex("ffffffff 00000000 01400100 02400100")[:size]


def store(offset: int, value: int) -> bytes:
    return b"\xc7\x82" + struct.pack("<II", offset, value)


def branch(address: int, target: int, opcode: bytes = b"\xe8") -> bytes:
    return opcode + struct.pack("<i", target - address - 5)


class ConstructorMotionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.method = Il2CppMethod("Child", ".ctor1", 0x1000)
        self.parent = Il2CppMethod("Parent", ".ctor2", 0x2000)
        self.members = (
            MotionField("Parent", "_LeftMotionID", 0x100),
            MotionField("Parent", "_RightMotionID", 0x104),
        )
        self.targets = MotionTargetCatalog(
            {
                ("Wp00", n): MotionTarget(
                    "Wp00", n, 20, n & 0xFFF, "test.json", "test", ()
                )
                for n in range(0x14001, 0x14005)
            },
            [],
        )

    def scan(self, child: bytes, parent: bytes = b"\xc3", *, members=None, others=()):
        methods = {
            "Child": [self.method],
            "Parent": [self.parent],
            **{m.type_name: [m] for m in others},
        }
        catalog = Il2CppMethodCatalog(
            methods,
            [0x1000, 0x2000, 0x3000],
            {"Child": "Parent"},
            {"Parent": self.members if members is None else members},
        )
        scanner = ConstructorMotionScanner(
            CodeImage({0x1000: child, 0x2000: parent}), catalog, self.targets, 4096
        )
        return scanner.scan("Wp00", self.method)

    def test_recovers_both_typed_lanes_through_register_move(self) -> None:
        code = (
            b"\x48\x89\xd6\x48\xb8"
            + struct.pack("<Q", 0x1400200014001)
            + b"\x49\x89\xc0\x4c\x89\x86\x00\x01\x00\x00\xc3"
        )
        hits = self.scan(code)
        self.assertEqual([h.target.motion_set_id for h in hits], [0x14001, 0x14002])
        self.assertEqual(dict(hits[1].field_evidence)["laneByteOffset"], 4)
        self.assertEqual(dict(hits[1].field_evidence)["fieldName"], "_RightMotionID")

    def test_does_not_split_pointer_or_untyped_neighbor(self) -> None:
        code = (
            b"\x48\xb8"
            + struct.pack("<Q", 0x1400200014001)
            + b"\x48\x89\x82\x00\x01\x00\x00\xc3"
        )
        self.assertEqual(self.scan(code, members=self.members[:1]), [])
        self.assertEqual(
            self.scan(b"\x48\xb8" + struct.pack("<Q", 0x1400200014001) + b"\xc3"), []
        )

    def test_adjacent_vector_load_only_surviving_typed_lanes(self) -> None:
        # vmovaps xmm0,[rip+...] / vmovups [rdx+0xf8],xmm0
        load = bytes.fromhex("c5 f8 28 05 f8 1f 00 00")
        write = bytes.fromhex("c5 f8 11 82 f8 00 00 00")
        hits = self.scan(child=load + write + b"\xc3")
        self.assertEqual(
            first=[
                (
                    h.target.motion_set_id,
                    dict(h.field_evidence)["writeWidth"],
                    dict(h.field_evidence)["laneByteOffset"],
                )
                for h in hits
            ],
            second=[(0x14001, 16, 8), (0x14002, 16, 12)],
        )
        changed = self.scan(
            child=load
            + write
            + store(
                offset=0x100,
                value=0,
            )
            + b"\xc3"
        )
        self.assertEqual(
            first=[h.target.motion_set_id for h in changed],
            second=[0x14002],
        )
        self.assertFalse(expr=self.scan(child=load + b"\x90" + write + b"\xc3"))
        self.assertFalse(
            expr=self.scan(child=load + write.replace(b"\x82", b"\x8a") + b"\xc3")
        )
        # A second predecessor can bypass the load, even though it is adjacent.
        split = bytes.fromhex("85 c0 74 08 c5 f8 28 05 f4 1f 00 00")
        self.assertFalse(expr=self.scan(child=split + write + b"\xc3"))

    def test_scalar_motion_comparison_is_not_playback(self) -> None:
        # cmp eax,14001h / test eax,14002h / mov r8d,14003h
        code = bytes.fromhex("3d 01400100 a9 02400100 41 b8 03400100 c3")
        scanner = MotionSetScanner(
            image=CodeImage(functions={0x1000: code}),
            targets=self.targets,
            function_addresses=[0x1000],
            max_function_bytes=4096,
        )
        hits = scanner.scan(
            scope="Wp00",
            method=self.method,
        )
        self.assertEqual(
            first=[h.target.motion_set_id for h in hits],
            second=[0x14003],
        )

    def test_parent_initialization_child_override_and_shared_address(self) -> None:
        code = (
            b"\x48\x89\xd6"
            + branch(0x1003, 0x2000)
            + b"\x48\x89\xf2"
            + store(0x104, 0x14003)
            + b"\xc3"
        )
        parent = store(0x100, 0x14001) + store(0x104, 0x14002) + b"\xc3"
        hits = self.scan(
            code, parent, others=(Il2CppMethod("Unrelated", ".ctor0", 0x2000),)
        )
        self.assertEqual([h.target.motion_set_id for h in hits], [0x14001, 0x14003])
        self.assertEqual(dict(hits[0].field_evidence)["initializerType"], "Parent")
        self.assertEqual(hits[0].constructor_chain[0][3], 0x1003)
        self.assertEqual(hits[1].constructor_chain, ())

    def test_tail_constructor_preserves_untouched_child_field(self) -> None:
        code = store(0x104, 0x14002) + branch(0x100A, 0x2000, b"\xe9")
        hits = self.scan(code, store(0x100, 0x14001) + b"\xc3")
        self.assertEqual([h.target.motion_set_id for h in hits], [0x14001, 0x14002])

    def test_other_object_constructor_does_not_inherit(self) -> None:
        code = b"\x48\x89\xc2" + branch(0x1003, 0x2000) + b"\xc3"
        self.assertEqual(self.scan(code, store(0x100, 0x14001) + b"\xc3"), [])

    def test_partial_or_unknown_write_invalidates_field(self) -> None:
        for overwrite in (b"\xc6\x82\x01\x01\x00\x00\x00", b"\x89\x82\x00\x01\x00\x00"):
            self.assertEqual(self.scan(store(0x100, 0x14001) + overwrite + b"\xc3"), [])

    def test_branch_disagreement_is_unknown(self) -> None:
        code = (
            store(0x100, 0x14001)
            + b"\x85\xc0\x74\x0a"
            + store(0x100, 0x14002)
            + b"\xc3"
        )
        self.assertEqual(self.scan(code), [])

    def test_unknown_call_on_this_invalidates_values(self) -> None:
        code = store(0x100, 0x14001) + branch(0x100A, 0x3000) + b"\xc3"
        self.assertEqual(self.scan(code), [])

    def test_recursive_constructor_and_loop_terminate(self) -> None:
        self.assertEqual(self.scan(branch(0x1000, 0x1000) + b"\xc3"), [])
        self.assertEqual(self.scan(b"\xeb\xfe"), [])

    def test_metadata_loads_parent_closure_and_filters_width_and_static(self) -> None:
        def member(name, type_name="System.UInt32", flags="Private"):
            return {"type": type_name, "flags": flags, "offset_from_base": "0x100"}

        document = {
            "Child": {"parent": "Parent", "methods": {".ctor1": {"function": "1000"}}},
            "Unrelated": {"methods": {".ctor3": {"function": "2000"}}},
            "Parent": {
                "parent": "Child",
                "methods": {".ctor2": {"function": "2000"}},
                "fields": {
                    "_LandMotionID": member("valid"),
                    "_PointerMotionID": member("pointer", "System.UInt64"),
                    "_StaticMotionID": member("static", flags="Static"),
                    "_MotionFrameCount": member("count"),
                },
            },
        }
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "dump.json"
            path.write_text(json.dumps(document), encoding="utf8")
            catalog = Il2CppMethodCatalog.load(path, {"Child"})
        self.assertEqual(set(catalog.target_methods), {"Child", "Parent"})
        self.assertEqual(catalog.lineage("Child"), ("Child", "Parent"))
        self.assertEqual(catalog.motion_fields("Child")[0x100].name, "_LandMotionID")


if __name__ == "__main__":
    unittest.main()
