<div align="center">

# MHWA-in-json

[日本語](README.ja.md) | [English](../README.md) | 繁體中文 | [简体中文](README.zh-Hans.md)

</div>

將儲存庫中《Monster Hunter Wilds: Ascendance》公開測試版的 JSON 資料轉換為 Excel 活頁簿和發布壓縮檔。JSON 目錄結構參考 [eigeen/mhws-data-dump-scripts](https://github.com/eigeen/mhws-data-dump-scripts) 和 [dtlnor/MHWs-in-json](https://github.com/dtlnor/MHWs-in-json)。

<div align="center">

<a href="https://github.com/dzxrly/PyREUser3">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/dzxrly/PyREUser3/branding/powered-by-pyreuser3-dark.svg">
    <img alt="Powered by PyREUser3" src="https://raw.githubusercontent.com/dzxrly/PyREUser3/branding/powered-by-pyreuser3-light.svg">
  </picture>
</a>

</div>

## 網站

[開啟網站](https://mhwa-info.eggtargaryen.com/)

- **任務資訊**：依分類、星級與歷戰狀態篩選或搜尋，列表與各分類皆依星級由高至低排列。每個任務設有獨立頁面，可查看目標體力分布、不同狀態與人數等條件下的戰鬥倍率與報酬。大師等級任務以 M★ 標示星級。可依戰鬥狀態查看任務中大型魔物的部位肉質，含傷口、弱點與隱藏部位。僅在數值有差異時顯示「對比預設肉質」。
- **魔物行動邏輯**提供 5 隻大型魔物的決策樹、原始流程圖與動作名稱對照表，變種各有獨立頁面。決策樹可依距離、角度與狀態篩選，支援搜尋與匯出 SVG。尚未確認接入位置的局部入口會標明待查證。依測試版戰鬥音樂推定的項目保留原始 `DUMMY` 或 `EM` 編號，詳情頁會標示尚無行動邏輯。未命名的項目也會顯示音樂鍵對應的編號，護龍名稱沿用本篇的命名方式。節點「目標獵人是否需要特殊應對」依首目標、繩索懸掛或擺盪動作、導航查詢及特殊區域條件判斷。結果為真時開啟該狀態，缺少場景資訊時保留兩支，具體後續由魔物分支決定。
- **技能效果數值**：查看每個技能在各等級下的效果數值、計算方式與發動條件，支援依類別篩選與關鍵字搜尋。每個技能設有獨立頁面，附帶適用情形與程式碼依據。技能名稱缺漏或已拒用時顯示技能 ID，已拒用的說明不予顯示；`FullText.xlsx` 保留拒用文字。
- **武器動作值**：涵蓋全部 14 種武器與彈藥，可依武器切換並搜尋動作名稱。依靜態對映按不同判定路徑呈現適用條件與幀區間（區分投射物觸發幀與命中幀，並明確標示未知條件），同時列出各命中的來源動作值（`_Attack`）、固定屬性及數值（「—」表示未指定固定屬性）、固定異常類型及原始數值（0 與未設定的「—」不同，並非觸發機率或總傷害）、固定傷害、昏厥值、屬性／異常狀態／部位破壞倍率。每筆判定列出增幅標記與充能，另依武器列出條件修正。只有單筆判定的動作也同樣顯示組標題。
- **弩砲彈藥**：依彈種對照重弩槍與輕弩槍單次命中的物理動作值與倍率（數值不等於實際傷害），將命中追加攻擊力分開單列，並列出固定異常類型及原始數值（0 與未設定的「—」不同，並非觸發機率或總傷害）。一維距離圖可切換「彈道強化」等級並指定命中距離，區分實際判定與準星提示。

## 執行

```powershell
python -m pip install -r requirements.txt
python main.py
```

在根目錄的 [config.py](../config.py) 中設定路徑和語言。`GAME_VERSION` 表示技能說明所依據的已核對遊戲版本，`VERSION` 控制發行壓縮檔的命名。程式不接收命令列參數，結果寫入 `output/`。匯出失敗時保留上一次輸出。測試命令為 `python -B -m tests`。

## 程式碼結構

```text
main.py, config.py           # 入口與設定
MHWA_OBT-in-json/                # 來源 JSON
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

來源資料變更後，執行 `python -m src.site_data` 重新產生靜態 JSON。匯出時會解析各語言的遊戲文字，寫入 `src/site_data/data/<語言前綴>/<模組>/`，網站透過 `/data/<語言前綴>/<模組>/` 讀取。較大的魔物圖資料依魔物放在資料目錄的 `enemy_battle_logic/<enemyId>/`，由各語言版本共用。測試會逐一比對已提交的 JSON 與重新產生的結果。推薦使用與 CI 同版的 Node.js 26，先執行 `npm --prefix web ci`，再執行 `npm --prefix web run build`，即可獨立建置網站並檢查 TypeScript 型別。

建置會將預先產生的多語言頁面、`sitemap.xml` 和 `robots.txt` 寫入 `web/dist/`。各語言頁面包含標準網址與對應語言版本的連結。變更網域時，在建置前將 `SITE_ORIGIN` 設為新網站的來源位址，例如 `https://example.com`。預覽部署可設定 `MHWS_SITE_PREVIEW=1`，產生限制檢索的規則。研究預覽資料會自動啟用這些規則。

## 發布壓縮檔

資料庫壓縮檔和網站從同一筆提交發布。維護者在 **Actions → Publish database and website → Run workflow** 中手動選擇 `MHWAOBT` 執行，發布為獨立的 `mhwa-obt-*` 預發布。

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

`MHWA_OBT-in-json_<版本>.zip` 包含來源 JSON，與活頁簿分開打包。`Enums_Internal.json` 中的 `_Fixed` ID 可能為負，依原值與資源表比對即可。

## 專案工具

`sdk/` 下的離線工具讀取遊戲檔案並輸出靜態 JSON。`python -m sdk` 開啟提取選單，也可以查看單獨產生網站資料和技能活頁簿的命令。它包含以下功能：

- 魔物行動邏輯（`sdk.enemy_logic_exporter`）：從遊戲檔案中提取魔物行動邏輯，產生行動圖網頁使用的 JSON。`src/processed_data/enemy_battle_logic/models` 中的 5 份模型保留未知分支的標記。
- 技能效果（`sdk.skill_effect_exporter`）：找出原生程式碼中使用每個技能的函式並按等級求值，產生 `SkillDetails.xlsx` 使用的技能效果鏈路 JSON。
- 武器動作對映（`sdk.action_map_exporter`）：沿用原入口讀取靜態轉換資源（含重新匯出的 OBT MOTLIST JSON）與同版本 dump，僅輸出 `MHWA_OBT-in-json/ActionMap.json`，供 `WeaponActionValues.xlsx` 與網站使用。

SDK 需要使用者提供從記憶體 dump 出的遊戲 EXE（如 `MonsterHunterWilds_dump.exe`）和 REFramework `il2cpp_dump.json`，不記錄遊戲版本。環境建立（`sdk/setup_env.ps1`）與用法見 [SDK 使用說明](../sdk/docs/README.zh-Hant.md)。只重新產生網站或表格時不需要 SDK。

## 資料說明

- `SkillDetails.xlsx`：每列是一個技能在某一等級的一個效果，列出數值、作用對象、計算方式、生效條件和單位。數值按「只裝備該技能」求得；隨情形變化的數值按情形分列列出。 「未列出」收錄 OBT 原始技能表缺少的技能編號。有原生程式碼可追溯的技能以測試等級 Lv.1–5 取值，正式等級上限未知。缺少已核實的名稱時，保留技能編號、原生方法名或欄位名。`SkillDetails.xlsx` 與網站技能頁亦會標出依原生程式碼確認的超限等級（僅有閾值時並未確定最高等級），目前 OBT 原表未提供解鎖設定。未取得的超限數值顯示「數值被隱藏」，不適用情形保留原空位；這與原表未收錄技能所使用的測試等級為獨立概念。「技能」工作表的「映射技能」欄可點擊直達遊戲程式碼對映的目標技能，與來自資源表的「打開技能」區分。
- `MissionData.xlsx`：每個任務完成條件佔一列。`SoloHealth` 列出可能的初始單人最大血量，計入任務難度、隨機血量檔位和 Legendary 倍率。
- `WeaponActionValues.xlsx` 與網站讀取 `MHWA_OBT-in-json/ActionMap.json`。使用同建置 dump 與重新匯出的 MOTLIST JSON 等靜態資源執行 `python -m sdk.action_map_exporter extract` 即可重建，也可透過 `MHWS_ACTION_MAP_PATH` 指定其他檔案。對映沿實際播放與觸發階段保留共用判定、條件與證據等級，弱詞法比對不發布為動作。`動畫判定路徑` 工作表中每條動畫判定路徑獨立一列，依 `來源列` 連結可回到武器工作表。`requestSetID` 與 `_Attack` 為原判定值，`命中起始影格`、`命中結束影格` 與 `投射物觸發影格` 分欄列出，同一招式不同路徑的數值請勿直接相加。`MappingNameSource` 表示顯示名稱取自何處，`MappingConfidence` 表示對映依據的證據等級。`MappingCondition` 記錄已核實的條件，如方向、模式與階段、動畫判定路徑，以及彈體各自的觸發條件。同一條 `shell_path` 中的條件須同時滿足，多條 `shell_path` 表示可選路徑。不要把受條件約束的攻擊當作必定同時命中。未知或未對映項目留空。
- `graphic_preset.xlsx`：`StreamingMeshLimit` 作為獨立工作表，依來源順序保留網格品質、兩種最低細節層次與顯示記憶體上下閾值，不再僅憑單一 LOD 比對預設。
