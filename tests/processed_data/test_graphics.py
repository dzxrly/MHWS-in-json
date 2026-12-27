import unittest

from openpyxl import Workbook

from src.processed_data.graphics.exporter import (
    _create_mesh_limit_sheet,
    _expand,
    _names,
)


class GraphicsPresetTests(unittest.TestCase):
    def test_expand_supports_new_graphics_preset_fields(self) -> None:
        row = {
            "ContactShadowThickness": 0.05,
            "DynamicResolutionMode": 12,
            "ShadowCastDistanceType": 3,
            "StreamingMeshMinimumLOD": 1,
        }
        root = {
            "_DynamicResolutionParamList": [
                {
                    "Mode": 12,
                    "ManualResolution": [[1920.0, 1080.0], [1280.0, 720.0]],
                }
            ],
            "_ShadowDistanceSettings": [
                {
                    "Type": 3,
                    "CascadeNum": 2,
                    "DynamicShadowCascadeRange": 2,
                    "WorldPartition": [6.0, 20.0, 30.0, 40.0],
                    "CullingScaler": [1.0, 1.0, 2.0, 4.0],
                }
            ],
            "_StreamingMeshLimitList": [
                {
                    "StreamingMeshMinimumLodLimit": 1,
                    "DownVramThresholdMB": 800,
                    "UpVramThresholdMB": 650,
                }
            ],
        }

        expanded = _expand(row, root)

        self.assertEqual(expanded["ContactShadowThickness"], 0.05)
        self.assertEqual(
            expanded["DynamicResolution_ManualResolution"],
            "[[1920.0, 1080.0], [1280.0, 720.0]]",
        )
        self.assertEqual(expanded["ShadowDistance_CascadeNum"], 2)
        self.assertEqual(expanded["ShadowDistance_DynamicShadowCascadeRange"], 2)
        self.assertEqual(
            expanded["ShadowDistance_WorldPartition"],
            "[6.0, 20.0, 30.0, 40.0]",
        )
        self.assertEqual(
            expanded["ShadowDistance_CullingScaler"],
            "[1.0, 1.0, 2.0, 4.0]",
        )
        self.assertEqual(
            first=expanded["StreamingMeshMinimumLOD"],
            second=1,
        )
        self.assertFalse(
            expr=any(key.startswith("StreamingMeshLimit_") for key in expanded)
        )

    def test_mesh_limits_keep_source_order_and_zero_thresholds(self) -> None:
        limits = [
            {
                "StreamingMeshMinimumLodLimit": 2,
                "StreamingMeshletMinimumLodLimit": 2,
                "MeshQuality": quality,
                "DownVramThresholdMB": 0,
                "UpVramThresholdMB": threshold,
            }
            for quality, threshold in ((0, 750), (1, 550), (2, 0))
        ]
        wb = Workbook()
        _create_mesh_limit_sheet(
            wb=wb,
            limits=limits,
            names=_names(),
        )
        sheet = wb["StreamingMeshLimit"]
        self.assertEqual(
            first=list(sheet.values),
            second=[tuple(limits[0]), *(tuple(limit.values()) for limit in limits)],
        )
        self.assertEqual(
            first=sheet["C1"].comment.text,
            second="流式网格限制_网格质量",
        )


if __name__ == "__main__":
    unittest.main()
