<div align="center">

# MHWS-in-json

[日本語](README.ja.md) | [English](../README.md) | 繁體中文 | [简体中文](README.zh-Hans.md)

</div>

> [!IMPORTANT]
> 需要《Monster Hunter Wilds: Ascendance》的資料庫嗎？請參閱 <https://github.com/dzxrly/MHWS-in-json/blob/MHWAOBT/docs/README.zh-Hant.md>。

將儲存庫中的 MHWS JSON 資料轉換為 Excel 活頁簿和發布壓縮檔。JSON 目錄結構參考 [eigeen/mhws-data-dump-scripts](https://github.com/eigeen/mhws-data-dump-scripts) 和 [dtlnor/MHWs-in-json](https://github.com/dtlnor/MHWs-in-json)。

<div align="center">

<a href="https://github.com/dzxrly/PyREUser3">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/dzxrly/PyREUser3/branding/powered-by-pyreuser3-dark.svg">
    <img alt="Powered by PyREUser3" src="https://raw.githubusercontent.com/dzxrly/PyREUser3/branding/powered-by-pyreuser3-light.svg">
  </picture>
</a>

</div>

## 網站

[開啟網站](https://mhws-info.eggtargaryen.com/)

- **任務資訊**：依分類、星級與歷戰狀態篩選或搜尋，列表與各分類皆依星級由高至低排列。每個任務設有獨立頁面，可查看目標體力分布、不同狀態與人數等條件下的戰鬥倍率與報酬。
- **魔物行動邏輯**：共 34 隻大型魔物，變種各有獨立頁面。提供可依距離、角度與狀態篩選的出招決策樹（支援搜尋與匯出 SVG），以及原始流程圖與動作名稱對照表。一般戰鬥選招與尚未證實上游排程的局部入口分開列出。特殊應對判斷涵蓋特定繩索懸掛／擺盪動作、目標附近的導航情況或指定戰鬥區邊界分隔等場景，後續行為依各魔物原表執行。位置引用異常或場景資訊不足時保持未知並保留兩條分支。
- **技能效果數值**：查看每個技能在各等級下的效果數值、計算方式與發動條件，支援依類別篩選與關鍵字搜尋。每個技能設有獨立頁面，附帶適用情形與程式碼依據。
- **武器動作值**：涵蓋全部 14 種武器與彈藥，可依武器切換並搜尋動作名稱。列出各命中判定的動作值、固定屬性及數值（「—」表示未指定固定屬性）、固定傷害、昏厥值、屬性／異常狀態／部位破壞倍率、固定異常種類及原始值（保留 `0`，「—」表示未指定，與倍率及實際觸發機率與傷害區分）與判定說明。單判定與多判定動作皆使用整寬吸附群組標頭。
- **弩砲彈藥**：依彈種比較重弩槍與輕弩槍預設單次命中的物理動作值與倍率（動作值不等於實際傷害），並將命中攻擊力加算分開單列；原始參數表同時列出固定異常種類及原始值（保留 `0`，「—」表示未指定，與倍率及實際觸發機率與傷害區分）。距離圖可調整「彈道強化」等級與命中距離，區分實際最佳距離與準星提示範圍。
- **自動配裝器**依目標技能與最低等級搜尋配裝，武器與技能長列表支援輸入關鍵字篩選。預設搜尋完整護石池（僅包含合法組合）、假設裝飾品充足並最多回傳 200 套配裝，結果上限與裝飾品庫存皆可調整。你可以往「我的護石」中新增固定護石與自訂隨機護石，新增隨機護石時會自動篩選能同時出現的孔位、技能與等級，勾選「允許非法組合」後也可儲存池外護石。池外護石僅在「僅使用我的護石」且該項目已勾選時參與配裝，個人設定儲存在目前的瀏覽器中。

## 執行

```powershell
python -m pip install -r requirements.txt
python main.py
```

在根目錄的 [config.py](../config.py) 中設定路徑和語言。`GAME_VERSION` 表示技能說明所依據的已核對遊戲版本，`VERSION` 控制發行壓縮檔的命名。程式不接收命令列參數，結果寫入 `output/`。匯出失敗時保留上一次輸出。測試命令為 `python -B -m tests`。

## 程式碼結構

```text
main.py, config.py           # 入口與設定
MHWS-in-json/                # 來源 JSON
src/
  database/                  # 資料庫活頁簿
  processed_data/            # 後處理活頁簿與 JSON；魔物行動模型
  shared/                    # 來源資料、文字、RCOL、Excel 和日誌工具
  pipeline/                  # 匯出、驗證、打包和發布
  site_data/                 # 多語言網站資料，產生的 data/ 隨程式碼提交
sdk/                         # 讀取遊戲檔案的離線 SDK
  enemy_logic_exporter/      # 魔物行動邏輯
    shared/  data/  monster/ #   共用程式碼、規則與證據、每隻魔物一個模組
  skill_effect_exporter/     # 技能效果數值
    shared/  skills/         #   原生程式碼模擬與流程、每個技能一個模組
  action_map_exporter/       # ActionMap v2
web/                         # Vue + TypeScript 網站，使用 Vite 建置
tests/
```

來源資料變更後，執行 `python -m src.site_data` 重新產生靜態 JSON。匯出時會解析各語言的遊戲文字，寫入 `src/site_data/data/<語言前綴>/<模組>/`，網站透過 `/data/<語言前綴>/<模組>/` 讀取。較大的魔物圖資料依魔物放在資料目錄的 `enemy_battle_logic/<enemyId>/`，由各語言版本共用。配裝器的共用規則與分語言名稱分別寫入同一資料目錄下的 `equipment_builder/data.json` 與 `<locale>/equipment_builder/index.json`。測試會逐一比對已提交的 JSON 與重新產生的結果。使用 Node.js 22.12 或更新版本，先執行 `npm --prefix web ci`，再執行 `npm --prefix web run build`，即可獨立建置網站並檢查 TypeScript 型別。

建置會將預先產生的多語言頁面、`sitemap.xml` 和 `robots.txt` 寫入 `web/dist/`。各語言頁面包含標準網址與對應語言版本的連結。變更網域時，在建置前將 `SITE_ORIGIN` 設為新網站的來源位址，例如 `https://example.com`。預覽部署可設定 `MHWS_SITE_PREVIEW=1`，產生限制檢索的規則。研究預覽資料會自動啟用這些規則。

## 發布壓縮檔

資料庫壓縮檔和網站從同一筆提交發布。維護者在 **Actions → Publish database and website → Run workflow** 中選擇 `main`，手動執行一次即可。`stage_only` 預設為 `false`；設為 `true` 時仍會部署網站，資料庫壓縮檔與 `release.json` 僅在 Actions artifact 中保留 3 天。

`DATABASE_<語言>_<版本>.zip` 每種語言一份，包含該語言的資料庫活頁簿：

```text
AmuletCollection.xlsx
EquipCollection.xlsx
EquipRecipeCollection.xlsx
FullText.xlsx
ItemDataCollection.xlsx
MissionData.xlsx
SkillCollection.xlsx
WeaponActionValues.xlsx
```

`PROCESSED_DATA_<版本>.zip` 包含後處理資料，僅提供簡體中文版：

```text
Bowgun_Custom.xlsx
EnemyActionNames.xlsx
HeavyBowgun.xlsx
LightBowgun.xlsx
SkillDetails.xlsx
amulet_pool.json
enemy_battle_logic.json
graphic_preset.xlsx
skill_details.json
skill_pool.json
```

`enemy_battle_logic.json` 和 `skill_details.json` 分別包含魔物行動邏輯和技能效果的完整後處理資料。多語言網站 JSON 由 `python -m src.site_data` 另外產生。

`MHWS-in-json_<版本>.zip` 包含來源 JSON，與活頁簿分開打包。`Enums_Internal.json` 中的 `_Fixed` ID 可能為負，依原值與資源表比對即可。

## 專案工具

`sdk/` 下的離線工具讀取遊戲檔案並輸出靜態 JSON。`python -m sdk` 開啟提取選單，也可以查看單獨產生網站資料和技能活頁簿的命令。它包含以下功能：

- 魔物行動邏輯（`sdk.enemy_logic_exporter`）：從遊戲檔案中提取魔物行動邏輯，產生行動圖網頁使用的 JSON。`src/processed_data/enemy_battle_logic/models` 中的 34 份模型保留未知分支的標記。
- 技能效果（`sdk.skill_effect_exporter`）：找出原生程式碼中使用每個技能的函式並按等級求值，產生 `SkillDetails.xlsx` 使用的技能效果鏈路 JSON。
- 武器動作對映（`sdk.action_map_exporter`）：用匹配的 dump 和轉換後的 JSON 產生 `MHWS-in-json/ActionMap.json`，為 `WeaponActionValues.xlsx` 提供動作名稱。

SDK 需要使用者提供從記憶體 dump 出的遊戲 EXE（如 `MonsterHunterWilds_dump.exe`）和 REFramework `il2cpp_dump.json`，不記錄遊戲版本。環境建立（`sdk/setup_env.ps1`）與用法見 [SDK 使用說明](../sdk/docs/README.zh-Hant.md)。只重新產生網站或表格時不需要 SDK。

## 資料說明

- `SkillDetails.xlsx`：每列是一個技能在某一等級的一個效果，列出數值、作用對象、計算方式、生效條件和單位。數值按「只裝備該技能」求得；隨情形變化的數值按情形分列列出。「技能」總覽工作表保留對映來源 ID，有明確對映目標的項目於「映射技能」欄連結至目標列（標記為「见映射技能」），僅有資源關聯的項目保留「仅资源关联」標記。
- `MissionData.xlsx`：每個任務完成條件佔一列。`SoloHealth` 列出可能的初始單人最大血量，計入任務難度、隨機血量檔位和 Legendary 倍率。
- `WeaponActionValues.xlsx` 需要 `MHWS-in-json/ActionMap.json`。使用同建置輸入執行 `python -m sdk.action_map_exporter extract` 即可重建，也可透過 `MHWS_ACTION_MAP_PATH` 指定其他檔案。對映沿實際播放與觸發階段保留共用判定、條件與證據等級，弱詞法比對不發布為動作。`MappingNameSource` 表示顯示名稱取自何處，`MappingConfidence` 表示對映依據的證據等級。`MappingCondition` 記錄已核實的條件，如斬擊方向、模式與階段、關聯軌道條件（蓄力等級、真・蓄力斬第二段是否強化、蝕攻衣裝是否生效），以及彈體各自的觸發條件。同一條 `shell_path` 中的條件須同時滿足，多條 `shell_path` 表示可選路徑。不要把受條件約束的攻擊當作必定同時命中。未知或未對映項目留空。
- `graphic_preset.xlsx`：`StreamingMeshLimit` 獨立工作表依來源順序保留紀錄，包含相同門檻與 `0`。
