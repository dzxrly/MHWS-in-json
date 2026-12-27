# SDK 使用說明

[日本語](README.ja.md) | [English](../README.md) | 繁體中文 | [简体中文](README.zh-Hans.md)

倉庫的 `sdk/` 目錄是讀取遊戲檔案的離線 SDK。`python -m sdk` 開啟它的[選單介面](#選單介面tui)；各項功能也可以在專案根目錄用 `python -m` 單獨執行。安裝腳本 `sdk/setup_env.ps1` 和相依清單 `sdk/requirements.txt` 由所有功能共用：

| 功能 | 用途 | 需要的外部檔案 |
|---|---|---|
| `sdk.enemy_logic_exporter` | 從 dump 出的遊戲 EXE、IL2CPP 中繼資料和資源匯出中提取魔物行動邏輯，產生網頁使用的行動圖 JSON | dump 出的 EXE、IL2CPP 中繼資料、`MHWA_OBT-in-json` 資源；部分命令還需要 Ghidra |
| `sdk.skill_effect_exporter` | 找出原生程式碼中使用每個技能的函式，按技能等級求值，產生技能效果鏈路 JSON（`SkillDetails.xlsx` 的資料來源） | dump 出的 EXE、IL2CPP 中繼資料、`MHWA_OBT-in-json` 資源 |
| `sdk.action_map_exporter` | 產生 `WeaponActionValues.xlsx` 使用的武器動作與精確碰撞 requestSet 對映 | dump 出的 EXE、IL2CPP 中繼資料、轉換後的 MOTBANK/MOTLIST/PFB/RCOL/USER JSON |

三項功能讀取的都是從記憶體 dump 出的遊戲 EXE（例如 `MonsterHunterWilds_dump.exe`），產生 REFramework 的 `il2cpp_dump.json` 之前本來就會得到它；不使用原版 `MonsterHunterWilds.exe`。這兩個檔案都由使用者提供，倉庫和 Release 都不保存副本，SDK 也不猜測路徑：用 `-e/--exe`、`-i/--il2cpp` 指定，或設環境變數 `MHWS_EXE`、`MHWS_IL2CPP`。SDK 依原生規則核對輸入檔案，讀取時無須額外提供版本號或檔案摘要。遊戲更新後，程式碼或資料對不上的地方會直接報錯（符號無法定位、原生位元組不一致等），按「[遊戲更新後](#遊戲更新後)」處理。

只想重新產生網頁或表格、不改動提取結果時，不需要 SDK：建置器只讀取倉庫中已提交的 JSON（見「[只建置網頁](#只建置網頁)」）。

## 通用參數

| 參數 | 說明 |
|---|---|
| `-e`, `--exe` | dump 出的遊戲 EXE；未設環境變數 `MHWS_EXE` 時必須指定 |
| `-i`, `--il2cpp` | REFramework 匯出的 `il2cpp_dump.json`；未設環境變數 `MHWS_IL2CPP` 時必須指定 |
| `-n`, `--natives` | 解包 JSON 的 `natives` 目錄，預設 `MHWA_OBT-in-json/natives` |
| `-o`, `--output` | 輸出位置 |
| `-m`, `--models` | 研究模型目錄（`sdk.enemy_logic_exporter`） |
| `-w`, `--work-dir` | 研究快取目錄，寫在子命令前（`sdk.enemy_logic_exporter`） |

## 建置環境（Windows）

1. 安裝 Python 3.13（勾選 `py` 啟動器）與 Git，複製倉庫。
2. 在專案根目錄執行安裝腳本。它在 `.tmp/sdk-venv` 建立虛擬環境，安裝 `sdk/requirements.txt` 中固定版本的相依套件（Capstone 5.0.9、iced-x86、ijson、mmh3、PyGhidra 3.2.0、questionary、rich），最後執行環境檢查。已有環境重跑此腳本即可升級：

   ```powershell
   powershell -ExecutionPolicy Bypass -File sdk/setup_env.ps1 -Exe <dump 出的 EXE> -Il2cpp <il2cpp_dump.json>
   ```

3. 按檢查結果補齊缺失項，然後再檢查一次：

   ```powershell
   .tmp/sdk-venv/Scripts/python.exe -B -m sdk.enemy_logic_exporter check-env -e <dump 出的 EXE> -i <il2cpp_dump.json>
   ```

| 檢查項 | 怎樣補齊 |
|---|---|
| dump 出的 EXE | 從執行中的遊戲 dump 出的 EXE（如 `MonsterHunterWilds_dump.exe`）；用 `-e` 指定或設環境變數 `MHWS_EXE` |
| IL2CPP dump | REFramework 對同一遊戲匯出的 `il2cpp_dump.json`；用 `-i` 指定或設環境變數 `MHWS_IL2CPP` |
| 資源匯出 | 隨倉庫檢出的 `MHWA_OBT-in-json/natives`，或用 `-n` 指定 |
| 資源換行 | 資源檔案必須保持匯出時的 LF 位元組。檢查失敗時，從同版原始匯出僅還原 `MHWA_OBT-in-json` 中受影響的檔案 |
| 研究快取 `--index`、`--helpers`、`--inventory`、`--requests` | 從已有機器複製整個 `.tmp/enemy-logic-exporter`，或按「[遊戲更新後](#遊戲更新後)」重新產生（需要 Ghidra） |
| 工作目錄 | 預設 `.tmp/enemy-logic-exporter`；可用 `-w` 或環境變數 `MHWS_SDK_WORK_DIR` 修改，但必須位於專案 `.tmp` 內。快取放在其他磁碟時，用目錄連接把 `.tmp` 指過去 |
| `GHIDRA_INSTALL_DIR`、`JAVA_HOME` | 只有 `decompile`、`analyze` 需要：安裝 Ghidra 12.0.4 及其支援的 JDK 後設定這兩個環境變數 |

以下範例中的 `python` 指上面虛擬環境中的直譯器；所有命令都在專案根目錄執行，並已設定 `MHWS_EXE`、`MHWS_IL2CPP`（否則加上 `-e`、`-i`）。查看任一命令的完整參數：`python -m sdk.<工具> <命令> --help`。

## 選單介面（TUI）

`python -m sdk` 開啟 SDK 選單，用方向鍵和 Enter 選擇操作。選單會顯示並執行提取、環境檢查、發布 JSON 模型與武器動作對映所用的 SDK 命令。需要重建 `SkillDetails.xlsx`、產生網站 JSON 或執行倉庫整合測試時，選擇相應選單項目查看命令，再從專案根目錄單獨執行。選單啟動時讀取 `MHWS_EXE`、`MHWS_IL2CPP`；未設定時先詢問 dump 出的 EXE 與 IL2CPP dump 的路徑，「设置 EXE 与 il2cpp 路径」可在本次工作階段中修改。發布前會先確認，避免誤覆蓋已提交的模型。耗時的步驟（技能提取、`extract-all`、`player-view`、`publish`）會顯示進度條，給出已完成數量、用時與預計剩餘時間，選單和命令列中都會顯示（`sdk/progress.py`）。安裝腳本會把專案根目錄登記到虛擬環境中（`mhws_sdk.pth`），因此選單可以在任意目錄啟動；此前建立的環境需要重新執行一次安裝腳本。

```powershell
.tmp/sdk-venv/Scripts/python.exe -m sdk
```

## 武器動作對映 SDK（`sdk.action_map_exporter`）

```powershell
python -B -m sdk.action_map_exporter extract
python -B -m sdk.action_map_exporter extract -e <dump 出的 EXE> -i <il2cpp_dump.json> -n MHWA_OBT-in-json/natives -o .tmp/action-map/ActionMap.json
```

預設且唯一的輸出為 `MHWA_OBT-in-json/ActionMap.json`，無須額外分析檔案。先從原始資源重新匯出轉換後的 JSON，再沿用本入口搭配同版本 dump 執行。用於重建對映的新版 OBT MOTLIST JSON 須從原始動畫重新匯出，一份動畫資源對應一份同名 JSON，包含類別與覆蓋遮罩、空覆蓋片段、軌道過濾位元與投射物觸發鍵；舊資料缺失的條件不能視作零。SDK 直接讀取轉換後的靜態 JSON，不再需要 PAK、Release list、原始 PFB/MOTBANK、REE-Lib 或 .NET。它檢查自身必要的資源及引用閉包，無關 PFB 轉換失敗不會阻斷產生；必要檔案（包括引用的子 PFB）缺失、閉包內身分有歧義或原生規則發生變化時明確失敗，保留原輸出。閉包之外的無關 PFB 存在重複版本時，不阻斷產生。

每次產生只串流讀取一次 IL2CPP JSON，原生規則校驗和動作方法選擇共用這份索引；只保留方法索引和規則所需的型別記錄。

ActionMap 依 scope、RCOL 路徑、requestSet ID、key hash 和來源序號這五個精確欄位比對碰撞 requestSet。活頁簿建置器與網站直接讀取這份靜態對映，依不同判定路徑呈現適用條件與幀區間，區分投射物觸發幀與命中幀，以 `_Attack` 作為來源動作值，並明確標示未知條件。v2 對映保留動作條件、父子彈體路徑、共用判定、證據等級、未解析項及原生證據，弱詞法比對不發布為動作。彈體 PFB 路徑取自 `_ShellPrefab["via.Prefab"]["Path"]`，延遲子彈關聯允許 `_DelayTime = 0`（即使未找到發射動作，仍在同作用域內校驗子引用）。龍杭（`PILE`）僅從直接發射繼續追蹤：父彈命中敵人後附著，再於附著結束時爆炸，附著時限可提前結束。未解析項繼續保留。目標路徑已存在舊輸出時，執行現有命令會自動報告關係差異、有效新增、移除及未解析項變化。寫出前按方法身分、正規化指令、引用表和中繼資料執行原生校驗，校驗失敗時保留舊輸出檔案。資源結構、中繼資料配置或已審核原生規則變化時，維護者須複核並更新對應規則。遊戲更新後，先複製新版 JSON，再用同建置 dump 按上述命令重建 ActionMap，重新提取技能與魔物 JSON，最後建置表格和網站。Schema 位於 `sdk/action_map_exporter/data`，產生端測試位於 `tests/sdk/action_map`，`src` 獨立驗證 JSON。維護規則見 [AGENTS.md](../action_map_exporter/AGENTS.md)。

## 魔物行動邏輯 SDK（`sdk.enemy_logic_exporter`）

SDK 只讀取遊戲檔案，不執行遊戲、不注入。它從 EXE 的 x64 指令中還原每張行為表的控制流程，再結合資源參數和 IL2CPP 中繼資料，把判斷條件、動作和繼續位置寫成 JSON。完整研究模型保存在 `.tmp/enemy-logic-exporter`，用 `publish` 精簡後寫入 `src/processed_data/enemy_battle_logic/models`，網頁由這些模型產生。

函式位址取自 `sdk/enemy_logic_exporter/data/profile.json`，由 `resolve-symbols` 按目前 dump 出的 EXE 與 IL2CPP dump 重新產生。

### 只建置網頁

不需要 SDK 相依套件和遊戲檔案：

```powershell
python -m src.site_data                                         # 正式資料，全部 5 個魔物
python -m src.site_data --enemy-models <目錄> --preview --output .tmp/site-preview   # 部分魔物，如剛提取的模型
python -m src.site_data --enemy-template <模型.json> --output .tmp/site-preview      # 單個魔物
$env:MHWS_SITE_DATA = (Resolve-Path .tmp/site-preview)        # 網站改為顯示預覽資料
npm --prefix web run dev                                       # 在 http://localhost:5173 瀏覽
```

不帶 `--output` 時，網站匯出工具會重寫已提交的 `src/site_data/data/`。各語言的魔物文字寫入 `<語言前綴>/enemy_battle_logic/`，較大的圖資料在 `enemy_battle_logic/<enemyId>/` 中共用。執行 `publish` 並重新產生網站資料後，一併提交正式產物。預覽資料寫入其他目錄。網站命令見[網站](../../docs/README.zh-Hant.md#網站)。

### 修改程式碼後重新提取

`-e`、`-i` 和研究快取參數省略時使用預設位置。全量提取約 15 分鐘。

```powershell
$w = '.tmp/enemy-logic-exporter/fix'
python -B -m sdk.enemy_logic_exporter extract --enemy EM0027_00_0 -o "$w/one"   # 試跑一隻魔物
python -B -m sdk.enemy_logic_exporter extract-all -o "$w/s1"                     # 全部 5 隻
python -B -m sdk.enemy_logic_exporter player-view -m "$w/s1" -o "$w/s1p"         # 產生玩家視圖
python -B -m sdk.enemy_logic_exporter census -m "$w/s1p"                         # 含未知部分的條件，按命令與原因分組
python -B -m sdk.enemy_logic_exporter uncertainty -m "$w/s1p"                    # 玩家戰鬥樹中輸入都已知後仍無法判定的條件
python -B -m sdk.enemy_logic_exporter publish -m "$w/s1p"                        # 寫入網頁模型目錄
python -B -m src.site_data                                                       # 網站 JSON，提交 src/site_data/data
python -B -m unittest discover -s tests/sdk -t .
```

每次改動前後都比較 `census` 的 `unknownConditions` 和 `uncertainty` 的 `total.uncertain`。`player-view` 只接受 `.tmp` 中的完整模型，不接受已發佈的精簡模型。

組合條件依原生順序短路。玩家視圖會套用已核實的變數更新與資源上下限，並重新判斷依賴這些變數的後續條件；動作或未完整核實的副作用之後，一般狀態輸入仍需重新確認。

原生程式依行為表私有參數中保留的前次區間重新導向隨機值時，模型沿選定的路徑更新該區間，並在動作後保留。模型只展開有證據的歷史情況，其他歷史繼續顯示未知；建構初值不代表每次進入表時的值。此類選擇不能按每次獨立抽樣解釋。

只有獨立的原生追蹤證明該恢復位置直接到達真實回傳，且不讀取或洩漏私有參數時，才省去歷史分派。證明保留在完整研究模型的 `historyGateElisions` 中；僅憑已列舉歷史得到相同結果，不能刪除未知兜底。

對於已核實的多組獨立區間，在原生程式實際讀取各組的位置分別展開，不在表入口列舉全部組合。已核實的布林命令若帶有狀態寫入，會在實際發生寫入的回傳分支上先更新狀態，再繼續判斷。

私有參數的型別化查找與隨機區間發現分別核實：前者依據本匯出型別的 setup、配置、建構及字典插入鏈，同時支援經過嚴格核對的明確建構子和建構子內聯形式，只提供物件身分，不設定進表預設值。已審核的全域區間公式保留 Int32 有號歷史、uint32 取餘和嚴格開區間比較。多閾值共用同一次抽樣；獨立區間分別保存歷史，跨動作也不互相覆寫。歷史寫入後的原生檢查仍從真實位置執行。只有全部讀取被涵蓋、Param 指標未逸出、寫入為已證明常數且各重新映射路徑後繼一致時才接入；其餘讀取繼續保留邊界。頁面只執行 JSON 宣告的運算。

`cRequestActionDesireRecover` 記錄原始請求來源與受網路歸屬限制的請求約定，同時保留最終動作 ID、快取和轉換副作用未知的邊界。三項已核實尾部寫入只在該邊界正常回傳後套用。資源中的恢復型別標籤不決定目前原生實作的模式。

空間條件保留具體查詢方式。玩家輸入描述相關射線命中、篩選後的體素結果，或計時器衍生的剩餘百分比；離線頁面不查詢遊戲即時地圖，也不推進遊戲計時器。尚未查明名稱的命中分類保留內部數值。

已核實的側向目標和障礙攀爬目標命令保留原生前提、目標寫入順序與向量公式。引用缺失引發的例外路徑單獨保留邊界，與普通回傳假區分。目標寫入後，目前選招快照失效；頁面記錄公式，不計算遊戲座標或導航結果。各魔物不同的角度換算保留在各自配方中。

共通投擲目標實作也用於已核對的闢獸參數佈局，保留兩次獨立 Nullable 位置查詢、按陣列順序選擇首個合格物件、Character setter 的不寫入前提，以及其後仍未完整恢復的偵測器與持有請求。闢獸牆面目標命令保留 void 回傳、獨占點申請、備用牆面狀態，以及早於最終目標 setter 的方向寫入；未閉合的候選集合、管理器副作用和幾何運算仍明確保留。這些邊界僅在正常回傳後繼續。兩種專用抓取檢查保留不同條件；毒怪鳥在命令主體正常回傳的真假兩側更新捕獲標誌，外層 guard 失敗時不寫。

同版 `cCheckUnfairRoutineActive` 僅在自身回傳真時寫入 `Unfair.IsActiveUnfairRoutine`，不讀取既有狀態，停用旗標優先於資格判斷。正常資格鏈檢查僅指目前基礎動作繩索懸掛或擺盪的 `TARZAN_ATTACH`、兩次導航查詢及特殊區域（`ST103` 17 區與 `ST106` 4 區）。地形分支中，首查失配為真；首查命中時檢查非 `ANIMAL` 類別的首節點 `AI_MAP_ANIMAL_ONLY`（10）、所有類別的首結果 `RW_ATTR.PQS_HILL_AND_EM_NAVI_NG`（7），或二查命中 `AI_MAP_ANIMAL_TRAIL`（27），二查失敗時繼續。條件保留逐項場景輸入，缺少輸入時保留真假兩支，缺失 `Transform` 引用保留明確的例外邊界。

較大的完整研究模型會以緊湊格式寫出以保留全部邏輯；緊湊後仍超過 25 MiB 時會報錯，要求去重或分片。

尚未證實上游排程的局部表入口分開保留，不推斷排程關係。

### 執行診斷日誌

怪物 SDK 的每次命令在參數解析成功後，將本次日誌寫入 `<work-dir>/logs/<命令>-<UTC時間>-<程序編號>-<執行標識>.jsonl`，終端印出絕對路徑。預設工作目錄為 `.tmp/enemy-logic-exporter`；`--work-dir` 放在子命令前，也可用 `MHWS_SDK_WORK_DIR` 設定。提取日誌記錄目前資料表／原生方法、人工策略的宣告與匹配狀態、請求和實際啟用能力及未知摘要；例外保留 traceback 和原有失敗含義。既有未知可繼續存在於成功匯出的模型中。日誌無法建立或寫入時僅印出警告，不改變原命令的執行結果；此時日誌可能缺失或不完整。

各怪物模組保留已審核的 `LOCAL_HISTORY_TABLES` / `FORMULA_HISTORY_TABLES` UUID 策略。更新遇到問題時，按本次日誌定位具體失敗項，並沿資源匯入閉包、中繼資料方法身分與原生指令反查；常規更新在本機完成，LLM 不作為前置。步驟見 [table UUID 與更新反查指南](../enemy_logic_exporter/AGENTS.md#table-uuid-人工策略运行日志与更新反查)（簡體中文）。日誌與研究原型留在 `.tmp`，不進入正式模型資料。

### 遊戲更新後

需要新的 dump 出的 EXE、對應的 IL2CPP dump、重新匯出的資源，以及 Ghidra。常規更新在本機完成，LLM 不作為前置。

日常更新先執行 `check-env`，用 `resolve-symbols` 將新 profile 寫到暫存路徑，再執行不帶 `--apply` 的 `migrate-evidence` 預覽，把僅發生位址移動且完整函式規範化程式碼、長度與被呼叫方身分均未變的標準證據與真正需要複核的項分開。證據遷移器只有在上述條件唯一匹配後，才更新標準方法列及其已有的 `nativeBytes`、`bytes`，並保留原證據列長度。`nativeBytesRefreshed`、`bytesRefreshed` 分別統計兩欄位的擬重新整理數量，報告模式也計數；`applied` 表示是否指定了 `--apply`。輔助指令片段、常數位址、型別槽和 Python 字面方法範圍列在 `unsupportedDependencies` 中，`coverage` 給出涵蓋範圍與數量；這些依賴不會被自動重新定位。`review` 為空只涉及標準方法列，不代表全部配方證明已遷移。請先複核未自動遷移的值與變化——正式提取會核對欄位、列舉、型別與常數，不能盲目使用 `--apply` 或覆蓋本地基線。新增配方後，應趁對應舊 EXE 仍可讀取時重新整理目前 profile 的證據摘要；新版本遷移無法補造缺失的舊摘要。

```powershell
python -B -m sdk.enemy_logic_exporter check-env
python -B -m sdk.enemy_logic_exporter resolve-symbols -o .tmp/enemy-logic-exporter/new-profile.json   # 報告移動、變化的符號（輸出到暫存路徑）
python -B -m sdk.enemy_logic_exporter migrate-evidence --profile .tmp/enemy-logic-exporter/new-profile.json           # 先預覽，區分未變標準證據與待複核項
python -B -m sdk.enemy_logic_exporter migrate-evidence --profile .tmp/enemy-logic-exporter/new-profile.json --apply   # 複核報告後再遷移程式碼未變的證據
Copy-Item .tmp/enemy-logic-exporter/new-profile.json sdk/enemy_logic_exporter/data/profile.json                       # 複核完成後再覆蓋基線
python -B -m sdk.enemy_logic_exporter analyze -o .tmp/enemy-logic-exporter/full-run/result --cache-dir .tmp/enemy-logic-exporter/full-run/native
python -B -m sdk.enemy_logic_exporter requests --index .tmp/enemy-logic-exporter/full-run/native/index.json --inventory .tmp/enemy-logic-exporter/full-run/result/inventory.json -o .tmp/enemy-logic-exporter/full-run/result/action-requests.json
python -B -m sdk.enemy_logic_exporter recover --index .tmp/enemy-logic-exporter/full-run/native/index.json --helpers .tmp/enemy-logic-exporter/per-monster/helpers/index.json --inventory .tmp/enemy-logic-exporter/full-run/result/inventory.json --requests .tmp/enemy-logic-exporter/full-run/result/action-requests.json
python -B -m sdk.enemy_logic_exporter scheduler-slots
python -B -m sdk.enemy_logic_exporter roster --write
python -B -m sdk.enemy_logic_exporter new-monster --enemy <新魔物ID>          # 名單新增的每隻魔物
```

同一方法具有多種證據範圍時，profile 在 `rowVariants` 中分別保存各個舊範圍。遷移按舊位址和列長度選擇；未登記的範圍需要對應舊 EXE 和人工複核，不依據新位元組字串補造舊授權。

PE 檔案的區段名稱可以隨 dump 改變。常量讀取按執行緒區域儲存、載入設定和延遲匯入目錄共同所屬的區段定位，其他可寫執行階段資料仍保持未知。沒有展開資訊的短函式用有界控制流程恢復結束位置；遇到未閉合的間接跳躍或解碼失敗時保留保守範圍。摘要方案 3 始終保留顯式證據範圍；升級方案必須用舊 EXE、舊中繼資料和舊證據原件重新計算舊證明。

之後按「修改程式碼後重新提取」跑一遍。`migrate-evidence` 列出的待複核項、`unsupportedDependencies` 以及 `resolve-symbols` 報告的 `changed`、`review` 項必須逐條核對原生程式碼。重建後、執行 `publish` 前，可執行新增的可選命令對比上一版已發布模型（或上版完整玩家模型目錄），找出具體魔物及未知類別、玩家樹及動作變化（原 `census` 用法保持相容）：

```powershell
python -B -m sdk.enemy_logic_exporter census --models <本次完整 player-view 模型目錄> --baseline src/processed_data/enemy_battle_logic/models
```

同一後台身分下無法逐條比對時僅比較計數，不要只看總數。遊戲語意發生變化時，仍需依據核實後的證據更新相應規則，未知邏輯不會自動破解。詳細的核對順序見 [SDK 維護說明](../enemy_logic_exporter/AGENTS.md)（簡體中文）。

### 命令一覽

| 命令 | 作用 | 需要 |
|---|---|---|
| `check-env` | 檢查相依套件、遊戲檔案、研究快取和 Ghidra 設定 | — |
| `extract` / `extract-all` | 提取一隻或全部魔物的完整研究模型 | EXE、dump、資源、研究快取 |
| `player-view` | 為完整模型產生玩家視圖（網頁使用的條件與輸入） | 完整模型 |
| `census` | 統計含未知部分的條件，按命令和原因分組；可選 `--baseline` 對比上一版已發布或完整 `player-view` 模型 | 完整模型（可選基線模型） |
| `uncertainty` | 統計玩家戰鬥樹中無法判定的條件 | 帶玩家視圖的完整模型 |
| `publish` | 刪除研究欄位、共享重複值，寫入 `src/processed_data/enemy_battle_logic/models` | 帶玩家視圖的完整模型 |
| `resolve-symbols` | 按目前 EXE 重新產生符號位址 profile（預設寫入 `data/profile.json`） | EXE、dump |
| `migrate-evidence` | 預設僅預覽（加 `--apply` 才寫入）：遷移程式碼未變的標準方法證據並重新整理位元組，報告待複核項及未涵蓋依賴 | EXE、dump、新 profile |
| `scheduler-slots` | 恢復 AI 狀態與中斷請求的行為表槽 | EXE、dump |
| `roster` / `new-monster` | 更新大型魔物名單；為新魔物產生入口模組 | 資源 |
| `analyze` | 全量資源與原生證據分析，產生研究快取 | EXE、dump、資源、Ghidra |
| `requests` / `recover` | 發現動作請求；逐魔物恢復參數與命令實作 | 研究快取、EXE |
| `manifest` / `decompile` / `verify` / `index` | 新建置研究：定位方法、反編譯、核對位元組、建立原生索引 | EXE、dump（`decompile` 需要 Ghidra） |

### 常見問題

- **「资源发现后行为表发生变化」**：資源檔案的位元組與研究快取不一致，通常是換行被 Git 改成了 CRLF。按上表「資源換行」一項處理。
- **「原生字节不匹配」/「Native evidence mismatch」或「辅助函数特征不唯一或失效」**：EXE 的程式碼與 profile、研究快取所依據的不同——遊戲已更新，或傳入的是原版 EXE 而不是 dump 出的 EXE。先檢查 `-e`；遊戲已更新時按「遊戲更新後」處理。
- **「the following arguments are required: -e/--exe」或「-i/--il2cpp」**：指定 dump 出的 EXE 和 IL2CPP dump，或設環境變數 `MHWS_EXE`、`MHWS_IL2CPP`。
- **「缺少研究缓存」**：`.tmp/enemy-logic-exporter` 中沒有標準位置的快取。執行 `check-env` 查看路徑，複製或重新產生。
- **只能輸出到 `.tmp`**：研究輸出必須位於專案 `.tmp` 內，這是為了不把大型證據快取提交到 Git。

## 技能效果 SDK（`sdk.skill_effect_exporter`）

本次選定技能函式的入口若跳到 dump 映像外的不可讀程式碼，提取會在寫出前失敗。需要取得完整 dump；不能透過修改映像基址或跳過入口來確定缺失行為。

匯出記憶體 dump 前，停用會註冊 Hook 的 autorun 指令碼和 DLL 外掛，再重新啟動遊戲，確保這些元件未在本次程序中載入。收起 REFramework 介面或停止擷取回呼不會撤銷已有 Hook。三個 SDK 功能統一使用這份純淨 dump，提取時不需要第二份 EXE。

遊戲沒有「技能 → 效果數值」的資料表：SkillData 的四個數值槽沒有名稱，`PlayerSkillParam` 等參數檔案裡的欄位也不帶技能 ID，二者只在原生程式碼中連接。這個工具先掃描 EXE，找出以技能 ID 呼叫技能讀取方法的全部函式；再在「只裝備該技能、取某一等級」的情境下，按真實指令執行這些函式（布林與列舉參數逐一列舉），記錄回傳值、執行期條件以及數值來自哪個 SkillData 槽位、參數檔案欄位或 EXE 常數。結果寫入 `src/processed_data/skill_details/data/skill_links/`（`index.json` 加按技能類別拆分的分片），建置 PROCESSED_DATA 時據此產生 `SkillDetails.xlsx`。

```powershell
python -B -m sdk.skill_effect_exporter extract -e <dump 出的 EXE> -i <il2cpp_dump.json>   # 全部技能，約 30 分鐘，寫入正式位置
python -B -m sdk.skill_effect_exporter extract -s HunterSkill_019 -o .tmp/skill-effects/try.json   # 除錯單個技能
python -B -m sdk.skill_effect_exporter extract --all-links -o .tmp/skill-effects/all   # 也求值技能模組跳過的函式（遊戲更新後核對）
python -B -m sdk.skill_effect_exporter annotate                                    # 只把技能模組的數值含義、說明與 OVER_LIMIT 寫進 index.json，不重新求值
python -B -m sdk.skill_effect_exporter new-skill -s HunterSkill_250                # 為技能表新增的技能產生空模組
python -m src.processed_data.skill_details                                         # 只重建 SkillDetails.xlsx
```

- `SkillDetails.xlsx` 的「技能效果」表每列是一個技能等級（`Lv.X`）的一個效果，列出遊戲內的技能說明與等級說明，以及適用的武器、彈種或動作（「【武器】彈種」）。表中列出遊戲參數值及原生等級分支直接回傳的數值，優先採用技能自身的 `getSkill*` 取值函式，不採用組合多個來源的函式；只在未裝備技能或疊加餐點效果時出現的數值不列出。每個技能在 `sdk/skill_effect_exporter/skills/hunterskill_<編號>.py` 有獨立模組，寫明它每個顯示效果的數值含義（`MEANINGS`：名稱、作用於、計算、條件、單位、依據，以及數值所隨情形的名稱）、已核實的說明（`NOTES`）以及逐技能超限聲明（`OVER_LIMIT`）；`extract` 把它們寫進 `index.json`，修改模組後用 `annotate` 單獨更新。最後一欄保留函式名。數值隨情形（如連擊的命中次數）變化時按情形分列；只有程式碼中找不到區分條件時才保留「a / b」。 「未列出」收錄 OBT 原始技能表缺少的技能編號。有原生程式碼可追溯的技能以測試等級 Lv.1–5 取值，正式等級上限未知。缺少已核實的名稱時，保留技能編號、原生方法名或欄位名。`SkillDetails.xlsx` 與技能頁亦標出依原生程式碼確認的超限等級（僅有閾值時並未確定最高等級），目前 OBT 原表未提供解鎖設定；未取得的超限數值顯示「數值被隱藏」，不適用情形保留原空位，這與原表未收錄技能的測試等級為獨立概念。
- 表格不列出的函式位址、參數、執行期條件、資料來源、EXE 常數和未模擬的呼叫保留在鏈路 JSON 中。

- 相依套件與上面的虛擬環境相同（Capstone）。
- 讀取獵人裝備武器類型（`HunterCharacter._HunterComp.Prepare.<WeaponBuilder>k__BackingField._EquippedWeaponType`）或弩彈種類（`app.WeaponGunDef.SHELL_TYPE`、`SHELL_PARAM_TYPE`，包括由呼叫回傳或寫入 `out` 參數的情況）的函式，按每種取值分別求值，鏈路 JSON 把取值記為參數「武器」「弹种」「弹药参数类型」。清單是 `sdk/skill_effect_exporter/config.py` 中的 `DIMENSIONS`。
- 有些 `cHunterSkill` 取值函式只回傳等級或倍率，實際效果由呼叫它的函式決定，例如 `getSkillDodgeNoHitLv` 的呼叫方 `getDodgeNoHitTime` 給出各迴避動作的無敵時間。讀取的技能不超過 `MAX_ACCESSOR_SKILLS` 個的取值函式，其呼叫方也會求值，鏈路中的用法記為 `accessor`。
- 超過路徑或指令上限的函式，會只保留仍能走到技能讀取點的路徑重新求值，其他呼叫按不透明呼叫處理；這些路徑標記為 `focused`。「只追踪可能经过技能读取点的路径仍超限」表示技能可能在此處（該武器或彈種下）起作用，但數值仍不完整。傳入技能參數（參數塊或從中讀出的值）的呼叫仍按真實程式碼執行。聚焦求值仍超限時改為窄聚焦：到達讀取點之前，兩個分支都能到達讀取點時只走更近的一個，即只沿一種先前執行時條件的組合追蹤（路徑標記 `narrow`，仍超限時詳情為「只沿最近分支追踪到技能读取点仍超限」）。`cHunterSkill.update` 這類逐幀處理的大函式按這種方式求值。
- 結果相同、條件只差一個條件及其否定的路徑會合併，不影響結果的條件不再列出。每個情形最多保留 `MAX_RECORDED_PATHS` 條路徑，條件少的優先，最後一列註明未列出的條數。
- 用途追蹤：除 `getSkill*`/`isSkill*` 取值函式本身外，每條鏈路在最高等級再求值一次，把技能讀取呼叫（`getSkillValue`、`getSkillLevelCore`、`checkSkillActive` 或被呼叫的取值函式）換成有名稱的未知量，例如 `技能等级〈HunterSkill_019〉()`。鏈路的 `usage` 欄位說明技能數值在什麼條件下與什麼比較、相乘、寫入哪裡；數值本身仍在 `results` 中。
- 沒有任何已求值路徑從中取值的參數欄位（靜態掃描經 `PlayerGlobalParam` 單例讀取的指令得到），會在讀取它且使用技能的函式中、以讀取指令為聚焦點再求值一次，鏈路的用法記為 `param`。例如彈道強化 Lv3 在會心距離命中時攻擊力 +5，是在弩砲和弓的命中處理函式裡讀取的。若這類呼叫方讀取了取值函式沒有讀到的資料，技能效果表也會列出它，並按這些資料命名效果。只被本身不使用技能的函式讀取的欄位（如 `cHunterSkillParamInfo.beginKnight`、`cHunterSkill.beginRyunyu`），經兩層以內呼叫它的、使用技能的函式求值，以這些呼叫為聚焦點，數值歸到呼叫方檢查的技能。
- 分叉條件比較了來自遊戲資料的值時（如心眼的肉質閾值 `_Shingan_MeatThreshold`），路徑在 `compared` 中列出它。
- `index.json` 中有 `coverage`：按技能參數檔案（`PlayerSkillParam`、`PlayerMealSkillParam` 等 `PlayerGlobalParam` 中型別名稱以 `SkillParam` 結尾的欄位）列出每個欄位的讀取函式，以及哪些技能的路徑傳回了它（`value`）、把它寫入執行時狀態（`write`）或在條件中比較了它（`compare`）；按技能列出非零的 SkillData 槽位和以這三種方式用到的槽位。三種用法都沒有的，就是表格可能仍然漏掉的效果。
- 技能效果表也會列出處理函式寫入執行時狀態的數值（如技能發動時寫入的持續時間，效果名以「写入」開頭並保留欄位名），以及只在取值函式之外讀到的數值。兩者都只在該資料項還沒有列出、且沒有其他技能的鏈路用到它時才列出，避免彙總多個技能的函式把其他技能的資料算進來。
- 技能說明中的遊戲版本取自[儲存庫根目錄的 config.py](../../config.py) 的 `GAME_VERSION`。遊戲更新後，用新版 dump 核對說明、專用方法和略過項目的依據，再更新此值。遊戲或解包資源變更後重新執行 `extract`。
- 彙總多個技能的函式（如攻擊力合計）依賴其他技能的計時器等執行期狀態，鏈路 JSON 中可能記為 `too_many_paths`；同一技能的精確數值通常由 `getSkill*` 讀取函式給出。
- 與敵人邏輯 SDK 相同，共通程式碼在 `sdk/skill_effect_exporter/shared/`，每個技能在 `skills/` 有獨立模組：它的提取步驟（`extract`，以及所有技能的鏈路求完後執行的 `extract_parameters`；多數只是呼叫共通步驟的薄入口，只屬於這個技能的特殊處理寫在這裡，如掃描無法對應到技能的函式及核對依據 `DECLARED_METHODS`，以及得不到本技能可顯示數值、只記錄鏈路不求值的函式 `SKIPPED_FUNCTIONS`）、顯示效果的數值含義和說明。對所有技能成立的說明寫在 `notes.py`，版本相關的佈局常數集中在 `config.py`，二者都在 `sdk/skill_effect_exporter/` 根部。遊戲更新後的檢查步驟見 [技能效果 SDK 維護說明](../skill_effect_exporter/AGENTS.md)（簡體中文）。
