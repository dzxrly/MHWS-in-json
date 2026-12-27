# SDK ガイド

日本語 | [English](../README.md) | [繁體中文](README.zh-Hant.md) | [简体中文](README.zh-Hans.md)

`python -m sdk` で[メニュー](#メニュー)を開けます。各機能は、リポジトリのルートから `python -m` でモジュールとして個別に実行できます。セットアップスクリプト `sdk/setup_env.ps1` と依存関係の一覧 `sdk/requirements.txt` は全機能で共通です。

| 機能 | 用途 | 外部入力 |
|---|---|---|
| `sdk.enemy_logic_exporter` | ダンプ EXE、IL2CPP メタデータ、エクスポート済みリソースからモンスターの行動ロジックを抽出し、ウェブページ用のグラフ JSON を生成 | ダンプ EXE、IL2CPP メタデータ、`MHWA_OBT-in-json` のリソース。一部のコマンドでは Ghidra も必要 |
| `sdk.skill_effect_exporter` | 各スキルを使うネイティブ関数を特定してレベルごとに評価し、`SkillDetails.xlsx` の元になるスキル効果の対応関係を JSON に出力 | ダンプ EXE、IL2CPP メタデータ、`MHWA_OBT-in-json` のリソース |
| `sdk.action_map_exporter` | 武器のアクションを衝突判定の正確な `requestSet` に対応付け、`WeaponActionValues.xlsx` の生成に使うマッピングを作成 | ダンプ EXE、IL2CPP メタデータ、変換済みの MOTBANK、MOTLIST、PFB、RCOL、USER の各 JSON |

3 つの機能はすべて、REFramework が `il2cpp_dump.json` を出力する前に取得するダンプ EXE（例 `MonsterHunterWilds_dump.exe`）を読み取ります。ゲームに同梱されている `MonsterHunterWilds.exe` は対象外です。ダンプ EXE と `il2cpp_dump.json` は利用者が用意します。リポジトリと Release に両ファイルのコピーは含まれません。パスは `-e/--exe` と `-i/--il2cpp` で渡すか、環境変数 `MHWS_EXE` と `MHWS_IL2CPP` に設定してください。SDK は入力をネイティブコードの検証ルールと照合します。保存済みのビルド番号やファイルのダイジェストの指定は不要です。ゲーム更新でコードやデータの対応が変わると、シンボルを特定できない、ネイティブコードのバイト列が一致しないなどの箇所でコマンドが失敗します。その場合は[ゲーム更新後](#ゲーム更新後)の手順に従ってください。

抽出結果を更新せずにウェブページや Excel ブックを再生成する場合は、リポジトリに収録済みの JSON だけでビルドできます。手順は[ページのみをビルドする](#ページのみをビルドする)を参照してください。

## 共通オプション

| オプション | 意味 |
|---|---|
| `-e`, `--exe` | ダンプ EXE。`MHWS_EXE` を設定していない場合は必須 |
| `-i`, `--il2cpp` | REFramework の `il2cpp_dump.json`。`MHWS_IL2CPP` を設定していない場合は必須 |
| `-n`, `--natives` | エクスポート済みリソースの `natives` ディレクトリ。既定値は `MHWA_OBT-in-json/natives` |
| `-o`, `--output` | 出力先 |
| `-m`, `--models` | 調査用モデルのディレクトリ（`sdk.enemy_logic_exporter`） |
| `-w`, `--work-dir` | 調査キャッシュのディレクトリ。サブコマンドの前に指定（`sdk.enemy_logic_exporter`） |

## セットアップ（Windows）

1. `py` ランチャー付きの Python 3.13 と Git をインストールし、リポジトリをクローンします。
2. リポジトリのルートでセットアップスクリプトを実行します。`.tmp/sdk-venv` に仮想環境を作成し、`sdk/requirements.txt` でバージョンを固定した依存パッケージ（Capstone 5.0.9、iced-x86、ijson、mmh3、PyGhidra 3.2.0、questionary、rich）をインストールして、環境チェックを行います。既存の環境をアップグレードする場合は、このスクリプトを再実行してください。

   ```powershell
   powershell -ExecutionPolicy Bypass -File sdk/setup_env.ps1 -Exe <dumped EXE> -Il2cpp <il2cpp_dump.json>
   ```

3. 不足していると報告された項目をそろえ、環境を再確認します。

   ```powershell
   .tmp/sdk-venv/Scripts/python.exe -B -m sdk.enemy_logic_exporter check-env -e <dumped EXE> -i <il2cpp_dump.json>
   ```

| 項目 | 用意するもの・指定方法 |
|---|---|
| ダンプ EXE | 実行中のゲームからダンプした EXE（例 `MonsterHunterWilds_dump.exe`）。`-e` または `MHWS_EXE` で指定 |
| IL2CPP ダンプ | 同じゲームビルドから REFramework で出力した `il2cpp_dump.json`。`-i` または `MHWS_IL2CPP` で指定 |
| エクスポート済みリソース | リポジトリの `MHWA_OBT-in-json/natives` を使うか、`-n` で指定 |
| リソースの改行コード | エクスポート時の LF のバイト列を保つ必要があります。チェックに失敗した場合は、同じビルドの元のエクスポートから `MHWA_OBT-in-json` 内の影響を受けたファイルのみを復元 |
| 調査キャッシュ `--index`、`--helpers`、`--inventory`、`--requests` | 既存環境の `.tmp/enemy-logic-exporter` をディレクトリごとコピーするか、[ゲーム更新後](#ゲーム更新後)の手順で再生成（Ghidra が必要） |
| 作業ディレクトリ | 既定値は `.tmp/enemy-logic-exporter`。`-w` または `MHWS_SDK_WORK_DIR` で変更できますが、プロジェクトの `.tmp` 配下に置いてください。キャッシュを別ドライブに置く場合は `.tmp` をディレクトリジャンクションにします |
| `GHIDRA_INSTALL_DIR`、`JAVA_HOME` | `decompile` と `analyze` でのみ使用。Ghidra 12.0.4 と対応する JDK をインストールし、両方の環境変数を設定 |

以下の例では、仮想環境の `python` を使い、各コマンドをリポジトリのルートから実行します。`MHWS_EXE` と `MHWS_IL2CPP` を設定するか、コマンドに `-e` と `-i` を追加してください。各コマンドのオプション一覧は `python -m sdk.<tool> <command> --help` で確認できます。

## メニュー

`python -m sdk` で SDK メニューを開き、方向キーと Enter キーで項目を選びます。メニューでは、抽出、環境チェック、モデル JSON の公開、武器アクションの対応付けに使う SDK コマンドを表示して実行します。`SkillDetails.xlsx` の再生成、ウェブサイト用 JSON の生成、リポジトリの統合テストでは、メニューで対応するコマンドを選び、リポジトリのルートから別途実行してください。メニューは `MHWS_EXE` と `MHWS_IL2CPP` を読み込み、未設定なら最初に両ファイルのパスを尋ねます。セッション中は「设置 EXE 与 il2cpp 路径」で設定を変更できます。収録済みモデルの上書きは公開前に確認します。スキル抽出、`extract-all`、`player-view`、`publish` では、メニューとコマンドラインの両方で、進捗バーに完了件数、経過時間、残り時間を表示します（`sdk/progress.py`）。セットアップスクリプトがリポジトリのルートを仮想環境の `mhws_sdk.pth` に登録するため、メニューは任意のディレクトリから起動できます。登録機能が加わる前に作成した仮想環境では、セットアップスクリプトを再実行してください。

```powershell
.tmp/sdk-venv/Scripts/python.exe -m sdk
```

## 武器アクションの対応付け SDK（`sdk.action_map_exporter`）

```powershell
python -B -m sdk.action_map_exporter extract
python -B -m sdk.action_map_exporter extract -e <dumped EXE> -i <il2cpp_dump.json> -n MHWA_OBT-in-json/natives -o .tmp/action-map/ActionMap.json
```

既定かつ唯一の出力先は `MHWA_OBT-in-json/ActionMap.json` で、追加の解析ファイルは不要です。まず元のリソースから変換済み JSON をエクスポートし、それと同じビルドのダンプを用いてこの既存のエントリーポイントを実行します。マッピングの再構築に使う新版 OBT MOTLIST JSON は、元のアニメーションから再エクスポートする必要があり、1 アニメーションリソースにつき同名の JSON 1 つとして、カテゴリと上書きマスク、空の上書きクリップ、トラックフィルタービット、投射物トリガーキーを含みます。旧データで欠落している条件を 0 と見なすことはできません。SDK は変換済み JSON を直接読み取り、PAK、リリース一覧、変換前の PFB や MOTBANK、REE-Lib、.NET ランタイムは不要です。検証対象は、必須のリソースと、それらの参照をたどって到達する範囲です。その範囲では、参照先の子 PFB を含む必須ファイルの不足、対応する判定を一意に特定できない場合、ネイティブコードのルール変更をエラーとして報告し、前回の出力を保持します。検証範囲外の PFB は、変換に失敗していても、複数のバージョンがあっても、生成を続行できます。

1 回の生成につき、IL2CPP の JSON をストリーミングで 1 度読み取り、ネイティブコードのルール検証とアクションメソッドの選出に共用します。保持するのはメソッドのインデックスと、ルールに必要な型のレコードです。

ActionMap は対象範囲（scope）、RCOL パス、requestSet ID、キーハッシュ、元データ内の順序番号の 5 項目で衝突判定の requestSet を厳密に照合します。Excel ブックの生成処理とウェブサイトはこの静的マッピングを直接読み込み、判定経路ごとの適用条件とフレーム区間を示し、投射物のトリガーフレームと命中フレームを区別し、`_Attack` を元のモーション値として扱い、未解明の条件を明示します。v2 のマッピングはアクション条件、親子関係にある弾体パス、共有判定、根拠の確かさ、未解明項目、ネイティブコード上の根拠を保持し、語彙の推測による弱い一致はアクションとして公開しません。弾体の PFB パスは `_ShellPrefab["via.Prefab"]["Path"]` から読み取り、遅延子弾の参照は `_DelayTime = 0` を許可します（発射アクションが不明でも同一スコープ内で子参照を検証します）。竜杭（`PILE`）は直接発射からのみ、親弾の敵命中後に付着し、付着終了時に爆発する経路を追跡します（付着の制限時間は途中で終わる場合があります）。未解析の項目はそのまま保持します。同じ出力先に既存ファイルがある場合は、既存のコマンドを実行すると対応関係の差分、追加・削除、未解明項目の変化が自動で報告されます。書き込み前にはメソッドの識別情報、正規化した命令列、参照テーブル、メタデータをネイティブ検証し、失敗した場合は前回の出力ファイルを残します。リソース構造やメタデータ配置、検証済みのネイティブ規則が変わった場合は、メンテナーが該当箇所を確認して更新してください。ゲーム更新後は新しい JSON をコピーし、同じビルドのダンプと上記のコマンドで ActionMap を再構築したあと、スキル効果・モンスター行動の JSON を再抽出し、Excel ブックとウェブサイトをビルドします。スキーマは `sdk/action_map_exporter/data`、生成側のテストは `tests/sdk/action_map` にあり、`src` でも JSON を独立に検証します。[メンテナンスルール（中国語）](../action_map_exporter/AGENTS.md)

## モンスター行動ロジック SDK（`sdk.enemy_logic_exporter`）

SDK はゲームファイルを読み取るだけで、ゲームの起動やプロセスへの注入は行いません。ダンプ EXE の x64 命令から各行動テーブルの制御フローを復元し、リソースの引数と IL2CPP メタデータを組み合わせて、条件、アクション、処理の継続先を JSON に出力します。調査用モデル一式は `.tmp/enemy-logic-exporter` に保存します。`publish` はそれらをウェブページ用に整理し、`src/processed_data/enemy_battle_logic/models` に出力します。

関数アドレスは `sdk/enemy_logic_exporter/data/profile.json` に記録されます。`resolve-symbols` は現在のダンプ EXE と IL2CPP ダンプからこのプロファイルを再生成します。

### ページのみをビルドする

SDK の依存パッケージとゲームファイルは不要です。ページはプロジェクトの[ウェブサイト](../../docs/README.ja.md#ウェブサイト)の一部です。

```powershell
python -m src.site_data                                         # 公開用データ。5 体すべて
python -m src.site_data --enemy-models <folder> --preview --output .tmp/site-preview   # 抽出直後など、一部のモンスター
python -m src.site_data --enemy-template <model.json> --output .tmp/site-preview       # モンスター 1 体
$env:MHWS_SITE_DATA = (Resolve-Path .tmp/site-preview)        # 収録済みデータの代わりにプレビューを表示
npm --prefix web run dev                                       # http://localhost:5173 で確認
```

`--output` を指定しない場合、ウェブサイト用データのエクスポーターは、収録済みの `src/site_data/data/` を作り直します。モンスターのテキストは言語ごとに `<locale>/enemy_battle_logic/` に保存し、容量の大きいグラフファイルは `enemy_battle_logic/<enemyId>/` で全言語が共有します。`publish` の後は再生成したサイトデータもコミットしてください。プレビューは別のディレクトリに出力します。ウェブサイトのコマンドはプロジェクトの[ウェブサイトの説明](../../docs/README.ja.md#ウェブサイト)を参照してください。

### コード変更後の再抽出

`MHWS_EXE` と `MHWS_IL2CPP` を設定していれば、`-e` と `-i` を省略できます。調査キャッシュのオプションを省略した場合は、既定の場所を使います。全体の抽出には約 15 分かかります。

```powershell
$w = '.tmp/enemy-logic-exporter/fix'
python -B -m sdk.enemy_logic_exporter extract --enemy EM0027_00_0 -o "$w/one"   # モンスター 1 体で確認
python -B -m sdk.enemy_logic_exporter extract-all -o "$w/s1"                     # 5 体すべて
python -B -m sdk.enemy_logic_exporter player-view -m "$w/s1" -o "$w/s1p"         # プレイヤー向け表示を生成
python -B -m sdk.enemy_logic_exporter census -m "$w/s1p"                         # 一部が未解明の条件をコマンド別・理由別に集計
python -B -m sdk.enemy_logic_exporter uncertainty -m "$w/s1p"                    # 入力がすべて既知でも確定しない条件を集計
python -B -m sdk.enemy_logic_exporter publish -m "$w/s1p"                        # ウェブ用モデルを書き出す
python -B -m src.site_data                                                       # サイト用 JSON。src/site_data/data をコミット
python -B -m unittest discover -s tests/sdk -t .
```

変更の前後で、`census` の `unknownConditions` と `uncertainty` の `total.uncertain` を比較します。`player-view` が読み込めるのは `.tmp` 配下の調査用モデル一式です。公開用に整理したモデルは入力に使えません。

複合条件は、ネイティブコードと同じ順序で短絡評価します。プレイヤー向け表示では、検証済みの変数更新とリソース上の制限を反映してから、それらを参照する後続条件を評価します。一部しか復元できていないアクションや効果の後に続く通常の状態入力は、引き続き確認が必要です。

ネイティブコードが行動テーブルの専用パラメーターに保存した前回の区間で乱数を振り分け直す場合、モデルは選択した経路に沿ってその区間を更新し、アクションの後も保持します。根拠で裏付けられた履歴だけを展開し、それ以外は未解明として残します。コンストラクターの既定値を各テーブル入口で共通の値として扱うことはできません。この選択は前回の履歴に依存するため、個々の抽選を独立とはみなしません。

履歴に依存する判定を省略するには、別途追跡したネイティブコードが、専用パラメーターの読み取りや外部への受け渡しを行わずに実際のリターンへ到達する必要があります。その根拠は調査用モデル一式の `historyGateElisions` に残ります。列挙した履歴で同じ結果が出るだけの場合は、未解明時の分岐も保持します。

複数の独立した乱数区間を検証済みのテーブルでは、ネイティブコードが各区間を読む時点でそれぞれを展開します。テーブルの入口で区間の全組み合わせを列挙する処理は行いません。状態を書き換える検証済みの真偽値コマンドは、実際の戻り値に対応する分岐で書き込みを反映してから続行します。

型付きの専用パラメーターの取得は、区間の発見とは別に、エクスポートデータのセットアップ、割り当て、コンストラクター、辞書への挿入をたどって検証します。明示的にコンストラクターを呼び出す形式とインライン化されたコンストラクターを厳密に検証する形式の両方で、入口の既定値と切り離してオブジェクトの同一性を確定します。全入力範囲で検証済みの区間計算は、符号付き Int32 の履歴、uint32 の剰余演算、端点を含まない厳密な比較を保持します。複数のしきい値を調べる場合は同じ乱数を使い、独立した組はアクションを挟んでも別々の履歴を保持します。履歴を書き込んだ後のネイティブコードの判定は、実際の継続先で実行します。評価に必要な条件は、すべての読み取りを確認できていること、Param ポインターが対象範囲の外に渡らないこと、書き込みが確定していること、乱数の再割り当てを行う全経路が一致することです。条件を満たさない読み取りは未解明の境界として残します。ビューアーが実行するのは JSON が宣言した演算だけです。

`cRequestActionDesireRecover` は、参照元のリクエストと、どの条件でネットワークリクエストを行うかを記録します。変換後の未解明のアクション ID と、キャッシュや変換の副作用も保持します。末尾にある 3 件の検証済みの書き込みは、その境界から正常に戻った後にのみ反映します。リソースの回復タイプのラベルは、このネイティブ実装でモードの選択には使われません。

空間条件には、ゲーム内の照会がどう行われるかを記録します。プレイヤー側の入力には、対応するレイのヒット、フィルタリング後のボクセル判定結果、またはタイマーから算出した残り割合を指定します。オフラインのビューアーが実行中のゲームのマップを照会したり、タイマーを進めたりすることはありません。照会で使うヒットの分類名が不明な場合は、内部の数値を保持します。

検証済みの横歩きや障害物乗り越えの目標設定コマンドは、ネイティブコードのガード条件、目標を書き込む順序、ベクトル計算式を保持します。例外経路で参照が欠ける場合は、正常に偽を返す分岐と区別し、明示的な境界として残します。目標を書き込むと、選択時の状態のスナップショットは無効になります。ビューアーは計算式を記録しますが、ゲーム内の位置やナビゲーションの結果は計算しません。モンスター固有の角度変換は、対応する個別の解析ルールに保持します。

投げる目標を決める共通実装は、引数レイアウトを検証済みのドシャグマにも使います。Nullable 型の位置照会 2 件を別々に扱い、配列順で最初に一致する候補を採用し、Character のセッターが書き込みを見送るガード条件と、その後に続く未解明の検知・拘束リクエストを保持します。ドシャグマの壁目標コマンドでは、戻り値が `void` であること、排他ポイントへのリクエスト、代替の壁状態、最終的な目標セッターの前に行う方向の書き込みを保持します。コレクションの選択、マネージャーの副作用、ジオメトリのうち未解明の箇所は境界として明示し、いずれも正常に戻った場合にだけ処理を続行します。2 種類のモンスター固有の拘束判定は、それぞれ異なる条件を保持します。ゲリョスは正常に真偽値を返す両方の分岐で捕獲フラグを更新し、外側のガード条件を満たさない場合は書き込みを行いません。

同一ビルドの `cCheckUnfairRoutineActive` は、真を返したときにのみ `Unfair.IsActiveUnfairRoutine` へ書き込み、既存の状態は読み取りません。無効化フラグが対象判定より優先されます。正常経路は、現在の基本アクションでのロープによるぶら下がりやスイングのみを指す `TARZAN_ATTACH`、2 件のナビゲーション照会、特殊エリア（`ST103` のエリア 17 と `ST106` のエリア 4）を確認します。地形分岐では、初回照会がヒットしない場合を真とし、ヒット時は `ANIMAL` 以外で初回ノードの `AI_MAP_ANIMAL_ONLY`（10）、全カテゴリで初回結果の `RW_ATTR.PQS_HILL_AND_EM_NAVI_NG`（7）、または 2 回目の照会ヒット時の `AI_MAP_ANIMAL_TRAIL`（27）を確認し、2 回目の照会失敗時は続行します。条件は項目ごとの場面入力を保持し、入力が欠ける場合は真偽の両分岐、Transform 参照が欠ける経路は明示的な例外境界を残します。

容量の大きい調査用モデル一式は、ロジックをすべて保持したままコンパクトな JSON で保存します。それでも 25 MiB を超える場合は抽出が失敗し、重複の解消またはファイルの分割が必要です。

上流の呼び出し元が未確認の局所テーブル入口は、呼び出し関係を推測せずに分けて保持します。

### 実行ログ

モンスター SDK の各コマンドは、引数を解析した後、`<work-dir>/logs/<command>-<UTC time>-<pid>-<run id>.jsonl` に実行ログを書き、絶対パスを表示します。既定の作業ディレクトリは `.tmp/enemy-logic-exporter` です。変更する場合は、サブコマンドの前に `--work-dir` を指定するか、`MHWS_SDK_WORK_DIR` を設定します。抽出時には、ネイティブコードとテーブルの処理位置、宣言済みの手動ルールと一致したルール、要求した機能と実際に有効な機能、未解明の内容の要約を記録します。エラー時はトレースバックと元の失敗時の挙動を保持します。抽出に成功しても、既知の未解明箇所は残ることがあります。ログを作成または書き込みできない場合は警告を表示し、コマンド本来の結果を返します。その場合、ログがないか、一部だけ記録されることがあります。

検証済みの `LOCAL_HISTORY_TABLES` と `FORMULA_HISTORY_TABLES` の UUID ルールは、各モンスターのモジュールに保持します。更新時に不具合が出た場合は、実行ログから具体的な失敗箇所を特定し、現在のリソースの参照範囲、IL2CPP メソッドの識別情報、ネイティブ命令までさかのぼって調べます。通常の更新作業はローカルで完結し、大規模言語モデル（LLM）は前提ではありません。ログと調査用の試作ファイルは `.tmp` に置き、公開用のモデルデータには含めません。[テーブル UUID とゲーム更新時の調査ガイド（中国語）](../enemy_logic_exporter/AGENTS.md#table-uuid-人工策略运行日志与更新反查)

### ゲーム更新後

新しいダンプ EXE、その IL2CPP ダンプ、再エクスポートしたリソース、Ghidra が必要です。通常の更新作業はローカルで完結し、LLM は前提ではありません。

通常の更新では、まず `check-env` を実行し、`resolve-symbols` で新しいプロファイルを一時パスに出力したうえで、`--apply` を付けずに `migrate-evidence` をプレビュー実行します。アドレスの移動のみで正規化した関数全体、長さ、呼び出し先の識別情報が変わっていない標準メソッドの根拠と、本当に確認が必要な項目を切り分けられます。根拠の移行ツールは、その一意一致が確認できた場合にだけ、標準のメソッド行とそこにある `nativeBytes` または `bytes` を更新し、移行前の行に記録されているバイト範囲の長さを保持します。`nativeBytesRefreshed` と `bytesRefreshed` は、各フィールドの更新候補件数を報告のみのモードでも別々に数えます。`applied` は `--apply` が指定されたかどうかを示します。補助的な命令断片、定数のアドレス、クラスのスロット、Python コードに直接書かれたメソッド範囲は `unsupportedDependencies` に記載されます。`coverage` には対象範囲と件数が記録されます。これらの依存箇所のアドレスは手動で確認します。`review` が空の場合も、確認できたのは標準のメソッド行の範囲です。個別の解析ルールの根拠も確認してください。自動移行されなかった値や変更点を先に確認してください。本抽出ではフィールド、列挙型、型、定数を照合するため、確認せずに `--apply` を実行したり、ローカルのベースラインを上書きしたりしないでください。解析ルールを追加したら、対応する旧 EXE を使えるうちに、現在のプロファイルに記録された根拠のダイジェストを更新してください。旧ダイジェストがなければ、新ビルドへの移行時に再現することはできません。

```powershell
python -B -m sdk.enemy_logic_exporter check-env
python -B -m sdk.enemy_logic_exporter resolve-symbols -o .tmp/enemy-logic-exporter/new-profile.json   # 移動・変更シンボルを報告（一時パスへ出力）
python -B -m sdk.enemy_logic_exporter migrate-evidence --profile .tmp/enemy-logic-exporter/new-profile.json           # 先にプレビューし、未変更の標準根拠と要確認項目を分離
python -B -m sdk.enemy_logic_exporter migrate-evidence --profile .tmp/enemy-logic-exporter/new-profile.json --apply   # 報告を確認したうえで未変更の根拠を移行
Copy-Item .tmp/enemy-logic-exporter/new-profile.json sdk/enemy_logic_exporter/data/profile.json                       # 確認完了後にベースラインへ反映
python -B -m sdk.enemy_logic_exporter analyze -o .tmp/enemy-logic-exporter/full-run/result --cache-dir .tmp/enemy-logic-exporter/full-run/native
python -B -m sdk.enemy_logic_exporter requests --index .tmp/enemy-logic-exporter/full-run/native/index.json --inventory .tmp/enemy-logic-exporter/full-run/result/inventory.json -o .tmp/enemy-logic-exporter/full-run/result/action-requests.json
python -B -m sdk.enemy_logic_exporter recover --index .tmp/enemy-logic-exporter/full-run/native/index.json --helpers .tmp/enemy-logic-exporter/per-monster/helpers/index.json --inventory .tmp/enemy-logic-exporter/full-run/result/inventory.json --requests .tmp/enemy-logic-exporter/full-run/result/action-requests.json
python -B -m sdk.enemy_logic_exporter scheduler-slots
python -B -m sdk.enemy_logic_exporter roster --write
python -B -m sdk.enemy_logic_exporter new-monster --enemy <new monster ID>     # 一覧に追加したモンスターごとに実行
```

複数の根拠範囲が同じメソッドを指す場合、プロファイルは移行前の各範囲を `rowVariants` に保持します。移行時は旧アドレスと行に記録されたバイト範囲の長さで範囲を選びます。未登録の範囲には、対応する旧 EXE と手作業による確認が必要です。旧ビルドで検証済みだった範囲の判断には、旧 EXE 側の記録だけを使います。

PE のセクション名はダンプごとに変わることがあります。定数の読み取りには、スレッドローカルストレージ、ロード構成、遅延インポートの各ディレクトリから特定した共通セクションを使い、書き込み可能な実行時データは除外します。アンワインド情報のないリーフ関数では、ダイジェスト方式 3 が範囲を制限して制御フローをたどります。間接ジャンプの飛び先が未解明か、命令をすべてデコードできない場合は、安全側の範囲を維持します。明示的に指定された根拠範囲は保持します。ダイジェスト方式を更新するには、旧 EXE、旧メタデータ、元の根拠から旧方式で照合に使う値を再計算する必要があります。

続けて[コード変更後の再抽出](#コード変更後の再抽出)を実行します。`migrate-evidence` が要確認と報告したすべての項目、`unsupportedDependencies`、および `resolve-symbols` が `changed`・`review` と報告したすべてのシンボルを、ネイティブコードと照合してください。再構築後、`publish` の前に、追加された任意のオプションで前回公開済みのモデル（または前回の完全な `player-view` モデルディレクトリ）と比較すると、変化したモンスター、未解明のカテゴリ、プレイヤー向け決定木、アクションの変更点を特定できます（`--baseline` なしの従来の `census` も引き続き利用できます）。

```powershell
python -B -m sdk.enemy_logic_exporter census --models <今回の完全な player-view モデルディレクトリ> --baseline src/processed_data/enemy_battle_logic/models
```

同じバックエンド識別子配下で項目ごとに突き合わせできない場合は件数のみを比較し、合計値だけで判断しないでください。ゲーム側の意味仕様が変わった場合は、引き続き検証済みの根拠に基づいて該当ルールを更新する必要があります。未解明のロジックが自動で解明されるわけではありません。詳しい確認順序はメンテナンスガイドに記載しています。[モンスター SDK のメンテナンスガイド（中国語）](../enemy_logic_exporter/AGENTS.md)

### コマンド一覧

| コマンド | 処理 | 必要な入力 |
|---|---|---|
| `check-env` | 依存関係、ゲームファイル、調査キャッシュ、Ghidra の設定を確認 | — |
| `extract` / `extract-all` | モンスター 1 体または全体の調査用モデル一式を抽出 | EXE、IL2CPP ダンプ、リソース、調査キャッシュ |
| `player-view` | プレイヤー向け表示を追加。ページが使う条件と入力を生成 | 調査用モデル一式 |
| `census` | 一部が未解明の条件をコマンド別・理由別に集計。任意の `--baseline` で前回公開済みまたは完全な `player-view` モデルと比較 | 調査用モデル一式（任意のベースラインモデル） |
| `uncertainty` | プレイヤー向け行動決定木に残る未確定の条件を集計 | プレイヤー向け表示を追加した調査用モデル一式 |
| `publish` | 調査用フィールドを除き、重複値を共有して `src/processed_data/enemy_battle_logic/models` に書き出す | プレイヤー向け表示を追加した調査用モデル一式 |
| `resolve-symbols` | 現在の EXE のシンボルアドレスのプロファイルを再生成。既定は `data/profile.json` | EXE、IL2CPP ダンプ |
| `migrate-evidence` | 既定はプレビュー（`--apply` で書き込み）。一致した標準メソッドの根拠を移行してバイト列を更新し、要確認項目と自動移行に未対応の依存箇所を報告 | EXE、IL2CPP ダンプ、新しいプロファイル |
| `scheduler-slots` | モンスターの状態と割り込みが要求する行動テーブルのスロットを復元 | EXE、IL2CPP ダンプ |
| `roster` / `new-monster` | 大型モンスター一覧の更新、新しいモンスターの入力モジュールの作成 | リソース |
| `analyze` | リソースとネイティブコードの根拠を分析し、調査キャッシュを作成 | EXE、IL2CPP ダンプ、リソース、Ghidra |
| `requests` / `recover` | アクション要求を特定し、モンスターごとの引数とコマンド実装を復元 | 調査キャッシュ、EXE |
| `manifest` / `decompile` / `verify` / `index` | 新ビルドの調査。メソッドの特定、逆コンパイル、バイト列の照合、ネイティブコードのインデックスの作成 | EXE、IL2CPP ダンプ。`decompile` には Ghidra も必要 |

### トラブルシューティング

- **「资源发现后行为表发生变化」**（リソースの検出後に行動テーブルが変化）。リソースのバイト列と調査キャッシュが一致していません。よくある原因は Git が改行コードを CRLF に変換することです。上のセットアップ表にある「リソースの改行コード」を確認してください。
- **「原生字节不匹配」／「Native evidence mismatch」**（ネイティブコードのバイト列が変化）、または **「辅助函数特征不唯一或失效」**（補助関数の特定条件で一意に絞れないか、該当がない）。EXE のコードが、プロファイルや調査キャッシュを作った時点のものと異なります。ゲームが更新されたか、ダンプ EXE の代わりにゲーム同梱の実行ファイルを指定した可能性があります。`-e` の指定を確認し、ゲームの更新後は[ゲーム更新後](#ゲーム更新後)の手順に従ってください。
- **「the following arguments are required: -e/--exe」または「-i/--il2cpp」**。ダンプ EXE と IL2CPP ダンプを引数で渡すか、`MHWS_EXE` と `MHWS_IL2CPP` を設定してください。
- **「缺少研究缓存」**（調査キャッシュがない）。既定の `.tmp/enemy-logic-exporter` にキャッシュがありません。`check-env` でパスを確認し、キャッシュをコピーするか再生成してください。
- **「Output must be inside .tmp」**。大容量の調査キャッシュを Git に入れないため、調査結果の出力先はプロジェクトの `.tmp` 配下に限られます。

## スキル効果 SDK（`sdk.skill_effect_exporter`）

対象のスキルメソッドの入口からダンプされたイメージの外にジャンプし、飛び先のコードを読み取れない場合、抽出は書き込み前に失敗します。完全なダンプを取得してください。イメージベースの変更やジャンプのスキップでは、その先の挙動を確認できません。

メモリーダンプを取得する前に、フックを登録する自動実行スクリプトと DLL プラグインを無効にし、それらを読み込んでいない状態でゲームを起動し直してください。REFramework のウィンドウを隠したり、トレースのコールバックを止めたりしても、登録済みのフックは解除されません。SDK の 3 つの機能すべてに同じクリーンなダンプを使います。抽出に必要な EXE はこの 1 本です。

ゲームには、スキルと効果量を直接対応付けるテーブルがありません。`SkillData` の 4 つの値スロットは用途名を持たず、`PlayerSkillParam` などのパラメーターファイルのフィールドにはスキル ID がありません。対応関係はネイティブコードにあります。ツールは EXE を走査し、スキル ID を渡してアクセサーを呼ぶ関数をすべて探します。特定のスキルだけを装備で付与し、レベルを 1 つ選んだ状況を想定し、真偽値や列挙型の引数を列挙しながら関数を命令単位で実行します。各結果について、戻り値、実行時条件、数値の出典が `SkillData` のスロット、パラメーターファイルのフィールド、EXE の定数のどれかを記録します。結果は `src/processed_data/skill_details/data/skill_links/` に書き出し、`index.json` とスキルカテゴリごとに 1 つの分割ファイルを作成します。`PROCESSED_DATA` の生成処理はこの JSON から `SkillDetails.xlsx` を作ります。

```powershell
python -B -m sdk.skill_effect_exporter extract -e <dumped EXE> -i <il2cpp_dump.json>   # 全スキル。約 30 分で、リポジトリに収録する出力先に保存
python -B -m sdk.skill_effect_exporter extract -s HunterSkill_019 -o .tmp/skill-effects/try.json   # 1 つのスキルを調査
python -B -m sdk.skill_effect_exporter extract --all-links -o .tmp/skill-effects/all   # ゲーム更新後などに、スキルモジュールが除外する関数も評価
python -B -m sdk.skill_effect_exporter annotate                                    # 評価せず、モジュールの効果の意味・注記・OVER_LIMIT を index.json に転記
python -B -m sdk.skill_effect_exporter new-skill -s HunterSkill_250                # スキルテーブルに追加されたスキルの空モジュールを作成
python -m src.processed_data.skill_details                                         # SkillDetails.xlsx のみを再生成
```

- `SkillDetails.xlsx` の「技能效果」シートは、スキルレベル（`Lv.X`）と効果の組み合わせごとに 1 行を設けます。ゲーム内のスキル説明、レベルごとの説明、適用対象の武器、弾種、アクション（「【武器】弾種」の形式）を載せます。ゲームのパラメーター値と検証用のレベルに応じてコードが直接返す値を掲載し、複数の出典を合算する関数よりも、そのスキル自身の `getSkill*` アクセサーを優先します。スキルがない場合にだけ現れる値や、食事効果を重ねた場合にだけ現れる値は除外します。スキルごとのモジュール `sdk/skill_effect_exporter/skills/hunterskill_<n>.py` には、表示対象の効果ごとに確認済みの意味（`MEANINGS`。名前、適用対象、計算方法、発動条件、単位、値を読み取ったコード、効果量を左右する状況の名前）、検証済みの注記（`NOTES`）、スキルごとの上限突破宣言（`OVER_LIMIT`）を保持します。それらは `extract` が `index.json` に転記し、モジュールの編集後に転記だけを行う場合は `annotate` を使います。アクセサー名そのものは最終列に載せます。連撃のヒット数のように状況によって変わる値は、状況ごとに行を分けます。コード上で値の違いを区別する根拠がない場合に限り、「a / b」形式が残ります。 「未掲載」にはOBTのスキル表にないスキルIDも含まれます。コード上で参照されるスキルは検証用のLv.1～5で評価しており、正式なレベル上限は不明です。名称が確認できない場合はスキルIDや元のメソッド名、フィールド名を表示します。`SkillDetails.xlsx` とスキルページではネイティブコードから確認された上限突破レベルも示しています（しきい値のみ確認できる場合は上限レベル未確定）が、現在の OBT 元データには解放条件が設定されていません。未取得の上限突破値は「数値は非表示」と表示し、非該当の欄は空欄のまま残します。これは元データ未収録スキルに用いる検証用レベルとは別の概念です。
- 対応関係の JSON には、Excel ブックで省略する関数アドレス、引数、実行時条件、データの出典、EXE の定数、エミュレーション対象外の関数も保持します。
- セットアップで作った共通の仮想環境で、Capstone を使います。
- 装備中の武器種（`HunterCharacter._HunterComp.Prepare.<WeaponBuilder>k__BackingField._EquippedWeaponType`）やボウガンの弾種（`app.WeaponGunDef.SHELL_TYPE` または `SHELL_PARAM_TYPE`）を読む関数は、取りうる値ごとに評価します。呼び出し先が戻り値や `out` 引数で値を返す場合も対象です。対応関係の JSON には引数名「武器」「弹种」「弹药参数类型」として記録します。対象の一覧は `sdk/skill_effect_exporter/config.py` の `DIMENSIONS` にあります。
- `cHunterSkill` のアクセサーには、レベルや倍率を返し、その効果が呼び出し元で決まるものがあります。例えば `getSkillDodgeNoHitLv` を呼ぶ `getDodgeNoHitTime` が、回避アクションごとの無敵時間を計算します。最大 `MAX_ACCESSOR_SKILLS` 個のスキルを読むアクセサーについては、その呼び出し元も評価し、対応関係に `accessor` と記録します。
- 経路数や命令数の上限を超えた関数は、スキルの読み取り箇所に到達できる経路だけを残し、それ以外の呼び出しの内部には立ち入らずに再評価します。この経路は `focused` で識別できます。「只追踪可能经过技能读取点的路径仍超限」は、その箇所でスキルが使われる可能性はあるものの、該当する武器種や弾種の数値をまだ最後まで求められていないことを示します。スキルのパラメーターブロックやそこから取得した値を引数として受け取る呼び出しは、引き続き内部まで評価します。絞り込み後も上限を超える場合は、読み取り箇所より手前で、そこへ到達する 2 つの分岐のうち近い方だけを進み、それ以前の実行時条件の組み合わせを 1 通りに絞ります。この経路の印は `narrow` です。この絞り込みでも上限を超えた場合は、詳細に「只沿最近分支追踪到技能读取点仍超限」と記録します。毎フレーム動作する大きな関数（例 `cHunterSkill.update`）は、この方法で評価します。
- 同じ結果が出る 2 つの経路で、条件の違いがある条件とその否定だけの場合は、それらを統合します。これにより結果に影響しない条件を除きます。各ケースでは条件が少ない経路から最大 `MAX_RECORDED_PATHS` 件を保持し、保持しなかった件数を末尾の行に記録します。
- 値の用途を追跡するため、`getSkill*` と `isSkill*` のアクセサー自体を除く各対応関係について、最大レベルでもう一度評価します。このとき、`getSkillValue`、`getSkillLevelCore`、`checkSkillActive` または呼び出したアクセサーによるスキルの読み取りを、`技能等级〈HunterSkill_019〉()` のような名前付きの未知値に置き換えます。`usage` は、どの条件でスキルの値を何と比較し、何に掛け、どこに書き込むかを示します。数値は `results` に保持します。
- 評価したどの経路でも値を読まなかったパラメーターフィールドについては、`PlayerGlobalParam` シングルトンを経由する読み取りを静的に調べ、そのフィールドを読み取ってスキルを使用する関数を読み取り命令に絞って再評価します。対応関係には `param` と記録します。例えば、適正距離で弾導強化レベル 3 が攻撃力に加える 5 は、ボウガンと弓のヒット処理で読み取られます。アクセサーが読まないデータをこのような関数が読み取る場合、効果シートにもそのデータの名前で呼び出し元の効果を載せます。フィールドを読む関数自体がスキルを参照しない場合（`cHunterSkillParamInfo.beginKnight`、`cHunterSkill.beginRyunyu` など）は、2 回以内の呼び出しでそこに到達するスキル使用関数から、その呼び出しに絞って評価します。値は呼び出し元が判定するスキルに帰属させます。
- 分岐でゲームデータの値と比較する場合（例として心眼が使う肉質のしきい値 `_Shingan_MeatThreshold`）、その経路に `compared` として記録します。
- `index.json` の `coverage` では、`PlayerSkillParam`、`PlayerMealSkillParam` など、`PlayerGlobalParam` 内で型名が `SkillParam` で終わる各パラメーターファイルについて、全フィールドと、それを読む関数を記録します。また、その値を経路で返した（`value`）、実行時の状態に書いた（`write`）、比較に使った（`compare`）スキルを記録します。スキルごとに、非ゼロの `SkillData` スロットと、値を同じ 3 通りの方法で使ったスロットも示します。いずれの使い方も記録されていない項目には、Excel ブックでまだ確認できていない効果が含まれる可能性があります。
- 効果シートには、処理関数が実行時の状態に書く数値（スキル発動時に保存する持続時間など）と、スキルのアクセサー以外でだけ読み取る値も載せます。「写入」で始まる効果名にはフィールド名を残します。いずれも、そのデータ項目が表示済みの場合や、別のスキルの対応関係で使われている場合は追加しません。これにより、複数のスキルを合算する関数から別スキルのデータを混入させずに済みます。
- スキルの注記に載るゲームビルドは、リポジトリ直下の設定ファイルにある `GAME_VERSION` から取得します。ゲーム更新後は、注記、宣言したメソッド、除外した関数を新しいダンプと照合してから値を更新してください。ゲームやエクスポート済みリソースが変わったら `extract` を再実行します。[config.py](../../config.py)
- 攻撃力合計など複数のスキルを合算する関数は、他のスキルのタイマーや実行時の状態に依存するため、対応関係の JSON では `too_many_paths` と記録されることがあります。個々のスキルの正確な値は、通常、そのスキルの `getSkill*` アクセサーから取得します。
- モンスター行動 SDK と同様に、共通コードは `sdk/skill_effect_exporter/shared/` にあり、各スキルは `skills/` に専用モジュールを持ちます。モジュールでは、抽出の手順（`extract` の後、すべてのスキルの対応関係がそろってから `extract_parameters` を実行）、表示する効果の意味、注記を管理します。抽出手順は主に共通処理を呼び出し、スキル固有の処理を個別に記述します。走査でスキルと関連付けられない関数は、確認済みの根拠とともに `DECLARED_METHODS` で指定します。表示する効果量に関与しない関数は `SKIPPED_FUNCTIONS` に登録し、評価せずに対応関係だけを保持します。全スキルに共通する注記は `notes.py`、バージョン依存のレイアウト定数は `config.py` にあり、どちらも `sdk/skill_effect_exporter/` の直下です。[ゲーム更新後の確認項目（中国語）](../skill_effect_exporter/AGENTS.md)
