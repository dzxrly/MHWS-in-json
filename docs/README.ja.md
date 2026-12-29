<div align="center">

# MHWA-in-json

日本語 | [English](../README.md) | [繁體中文](README.zh-Hant.md) | [简体中文](README.zh-Hans.md)

</div>

リポジトリに収録した『モンスターハンターワイルズ：アセンダンス』のオープンベータテスト版の JSON データを、Excel ブックと配布用アーカイブに変換します。JSON のディレクトリ構成は [eigeen/mhws-data-dump-scripts](https://github.com/eigeen/mhws-data-dump-scripts) と [dtlnor/MHWs-in-json](https://github.com/dtlnor/MHWs-in-json) を参考にしています。

<div align="center">

<a href="https://github.com/dzxrly/PyREUser3">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/dzxrly/PyREUser3/branding/powered-by-pyreuser3-dark.svg">
    <img alt="Powered by PyREUser3" src="https://raw.githubusercontent.com/dzxrly/PyREUser3/branding/powered-by-pyreuser3-light.svg">
  </picture>
</a>

</div>

## ウェブサイト

[サイトを開く](https://mhwa-info.eggtargaryen.com/)

- **クエスト情報**。分類・★・歴戦状態での絞り込みや検索に対応し、一覧と各分類ともに星の多い順に並びます。個別ページではターゲットの体力分布、状態や人数などの条件別倍率、クエスト報酬を確認できます。マスターランクの難度は M★ で表示します。クエスト内の大型モンスターの部位肉質（傷口・弱点・隠し部位を含む）を戦闘状態ごとに確認できます。数値に差がある場合のみ「デフォルト肉質と比較」を表示します。
- **モンスターの行動ロジック**。大型モンスター 5 体の決定木、元データのフローチャート、アクション名の対照表を掲載し、変種ごとに個別ページを用意しています。決定木は距離・角度・状態で絞り込め、検索と SVG 書き出しにも対応しています。接続先が未確認の局所入口は、要確認として明記しています。オープンベータ版の戦闘曲から推定した項目には元の `DUMMY` または `EM` 番号を表示し、詳細ページで行動ロジックが未収録であることを示します。名称が不明な場合は楽曲キーに対応する番号も併記します。護竜の名称は本編の命名規則に合わせています。「ターゲットのハンターに特別な対応が必要か」の判定は、最初のターゲット、ロープでのぶら下がりやスイング動作、ナビゲーション照会、特殊エリアの条件を参照します。真になるとこの状態が有効になり、場面情報が欠ける場合は両方の分岐が残り、その後の挙動はモンスター側の分岐で決まります。
- **スキル効果の数値**。各スキルのレベル別効果量、計算方法、発動条件を確認でき、種類での絞り込みやキーワード検索に対応しています。個別ページでは適用状況やコード上の根拠も参照できます。公式テキストでスキル名が欠落または却下されている場合はスキル ID を表示し、却下された説明文は表示しません。却下テキストは `FullText.xlsx` に保持されます。
- **武器モーション値**。全 14 武器種と弾を収録し、武器の切り替えやアクション名検索に対応しています。静的マッピングに基づき、判定経路ごとの適用条件とフレーム区間（投射物の発生トリガーフレームと命中フレームを区別し、未解明の条件を明示）に加え、各ヒットの元のモーション値（`_Attack`）、固定属性とその値（「—」は固定属性なし）、固定状態異常の種類と生値（0 は未設定の「—」と別であり、発動確率や総ダメージではありません）、固定ダメージ、気絶値、属性・状態異常・部位破壊の補正を一覧できます。各判定のブーストフラグとゲージ増加値を表示し、武器別の表に条件付き補正をまとめています。判定が 1 件だけのアクションにもグループ見出しを表示します。
- **ボウガンの弾**。弾種ごとにヘビィボウガンとライトボウガンの単発ヒットにおける物理モーション値と倍率（実際の与ダメージではありません）を対照でき、命中時の追加攻撃力は別枠で表示します。固定状態異常の種類と生値（0 は未設定の「—」と別であり、発動確率や総ダメージではありません）も併記します。1次元の距離グラフではスキル「弾導強化」のレベル切り替えや命中距離の指定に対応し、実際の判定と照準表示を区別して確認できます。

## 実行方法

```powershell
python -m pip install -r requirements.txt
python main.py
```

リポジトリ直下の [config.py](../config.py) でパスと出力言語を設定します。`GAME_VERSION` はスキル効果の説明を確認したゲームのビルドを示し、`VERSION` は配布用アーカイブのファイル名に使います。`main.py` はコマンドライン引数を取らず、結果を `output/` に書き出します。出力に失敗した場合は、前回の出力が残ります。テストは `python -B -m tests` で実行できます。

## ディレクトリ構成

```text
main.py, config.py           # 実行入口と設定
MHWA_OBT-in-json/                # 入力 JSON
src/
  database/                  # データベースの Excel ブック
  processed_data/            # 加工済みブックと JSON、モンスターの行動モデル
  shared/                    # 入力データ、テキスト、RCOL、Excel、ログの共通処理
  pipeline/                  # 出力、検証、アーカイブ作成、公開処理
  site_data/                 # 多言語のサイトデータ。生成した data/ はリポジトリに収録
sdk/                         # ゲームファイルを読み取るオフライン SDK
  enemy_logic_exporter/      # モンスターの行動ロジック
    shared/  data/  monster/ #   共通処理、ルールと根拠、モンスターごとのモジュール
  skill_effect_exporter/     # スキル効果とその数値
    shared/  skills/         #   ネイティブコードのエミュレーションと実行手順、スキルごとのモジュール
  action_map_exporter/       # ActionMap v2
web/                         # Vue と TypeScript で実装し、Vite でビルドするサイト
tests/
```

入力データを更新したら、`python -m src.site_data` で静的 JSON を生成し直します。書き出し時に各言語のゲーム内テキストを解決し、`src/site_data/data/<言語コード>/<モジュール>/` に保存します。サイトからは `/data/<言語コード>/<モジュール>/` で読み込みます。容量の大きいモンスターのグラフデータは、同じデータディレクトリの `enemy_battle_logic/<enemyId>/` にモンスターごとに置き、各言語版で共有します。テストでは、収録済みの JSON と再生成した JSON を照合します。サイトは単独でビルドできます（CI と同じ Node.js 26 を推奨）。`npm --prefix web ci` に続けて `npm --prefix web run build` を実行すると、TypeScript の型チェックとビルドを行います。

ビルドすると、多言語の事前レンダリング済みページ、`sitemap.xml`、`robots.txt` が `web/dist/` に出力されます。各言語のページには正規 URL と、対応する他言語版へのリンクが含まれます。別のドメインで公開する場合は、ビルド前に `SITE_ORIGIN` に `https://example.com` のようなオリジンを設定します。プレビューの公開時は `MHWS_SITE_PREVIEW=1` でクローラーのアクセスを制限できます。調査用のプレビューデータを使う場合は、この制限が自動で有効になります。

## 配布用アーカイブ

データベースのアーカイブとサイトは同じコミットから公開します。公開するには、メンテナーが **Actions → Publish database and website → Run workflow** で `MHWAOBT` を選んでワークフローを実行し、独立したプレリリース `mhwa-obt-*` として公開します。

`DATABASE_<言語>_<バージョン>.zip` は言語ごとに用意し、次のデータベースブックを収録します。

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

`PROCESSED_DATA_<バージョン>.zip` は簡体字中国語の加工済みデータ集です。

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

`enemy_battle_logic.json` と `skill_details.json` には、それぞれモンスターの行動ロジックとスキル効果の加工済みデータ一式を収録しています。多言語サイト用の JSON は `python -m src.site_data` で別途生成します。

`MHWA_OBT-in-json_<バージョン>.zip` には、入力 JSON を Excel ブックとは別に収録しています。`Enums_Internal.json` の `_Fixed` ID は負の値になる場合があるため、元の値のままリソース表と照合してください。

## 抽出ツール

`sdk/` のオフラインツールは、ゲームファイルを読み取り、静的 JSON を出力します。`python -m sdk` で抽出メニューを開けます。サイト用データやスキル効果の Excel ブックを個別に生成するコマンドもメニューで確認できます。

- **モンスターの行動ロジック**（`sdk.enemy_logic_exporter`）。ゲームファイルから行動ロジックを抽出し、行動分岐図の元になる JSON を生成します。`src/processed_data/enemy_battle_logic/models` にある 5 件のモデルでは、未解明の分岐に印を付けています。
- **スキル効果**（`sdk.skill_effect_exporter`）。各スキルを参照するネイティブ関数を特定し、レベルごとの効果を求めます。効果と処理の対応関係は `SkillDetails.xlsx` の元になる JSON に出力します。
- **武器アクションの対応付け**（`sdk.action_map_exporter`）。従来のエントリーポイントから変換済み静的 JSON（再エクスポートした OBT 版 MOTLIST JSON を含む）と同じビルドのダンプを読み取り、`WeaponActionValues.xlsx` とウェブサイト向けの `MHWA_OBT-in-json/ActionMap.json` のみを出力します。

SDK を使うには、ゲームのメモリーダンプから取得した実行ファイル（例 `MonsterHunterWilds_dump.exe`）と、REFramework で取得した `il2cpp_dump.json` を用意してください。SDK はゲームバージョンを記録しません。セットアップ（`sdk/setup_env.ps1`）と使い方は [SDK ガイド](../sdk/docs/README.ja.md) を参照してください。サイトや Excel ブックの再生成は、収録済みデータだけで実行できます。

## データの見方

- `SkillDetails.xlsx` の各行には、あるレベルでの 1 つのスキル効果について、効果量、適用対象、計算方法、発動条件、単位を記載しています。効果量は対象のスキルだけを装備で付与した場合の値です。条件によって変わる値は条件ごとに行を分けています。 「未掲載」にはOBTのスキル表にないスキルIDも含まれます。コード上で参照されるスキルは検証用のLv.1～5で評価しており、正式なレベル上限は不明です。名称が確認できない場合はスキルIDや元のメソッド名、フィールド名を表示します。`SkillDetails.xlsx` とスキルページではネイティブコードから確認された上限突破レベルも示しています（しきい値のみ確認できる場合は上限レベル未確定）が、現在の OBT 元データには解放条件が設定されていません。未取得の上限突破値は「数値は非表示」と表示し、非該当の欄は空欄のまま残します。これは元データ未収録スキルに用いる検証用レベルとは別の概念です。「技能」シートの「映射技能」（マッピング先スキル）列からはゲームコード上で直接マップされた対象スキルへ移動でき、リソース表由来の「打开技能」（開くスキル）とは区別しています。
- `MissionData.xlsx` では、クエストのクリア条件を 1 行ずつ記載しています。`SoloHealth` はクエスト難度、抽選される体力段階、個体の形態補正（`Legendary`）を反映した、ソロ時の開始時最大体力の候補です。
- `WeaponActionValues.xlsx` とウェブサイトは `MHWA_OBT-in-json/ActionMap.json` を読み込みます。同じビルドのダンプと再エクスポートした MOTLIST JSON などの静的リソースから `python -m sdk.action_map_exporter extract` で再生成するか、`MHWS_ACTION_MAP_PATH` で別ファイルを指定してください。対応付けは実際の再生・発生段階に沿って共有判定、条件、根拠の確かさを保持し、語彙の推測による弱い一致はアクションとして公開しません。`アニメーション判定` シートでは判定経路ごとに 1 行を設け、`参照行` のリンクから武器シートへ戻れます。`requestSetID` と `_Attack` には元の判定値をそのまま記載し、`判定開始フレーム`・`判定終了フレーム` と `弾の発生フレーム` を別列に分けています。同じアクションでも異なる経路の数値は直接合算しないでください。`MappingNameSource` は表示名の出典、`MappingConfidence` は対応関係の根拠水準を示します。`MappingCondition` は確認済みの条件（方向、モードや段階、アニメーションの判定経路一覧、弾体ごとの発生条件）を記録します。1 件の `shell_path` 内の条件はすべて同時に満たす必要があり、複数件の `shell_path` は択一の経路を表します。条件付きの攻撃が必ず同時に命中するものとはみなさないでください。未解明または一致しない項目は空欄です。
- `graphic_preset.xlsx` では `StreamingMeshLimit` を独立シートとし、元データの順序のままメッシュ品質、2 種類の最低 LOD、VRAM の上下しきい値を保持します。単一の LOD だけでプリセットと対応付けることはしません。
