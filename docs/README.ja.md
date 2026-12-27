<div align="center">

# MHWS-in-json

日本語 | [English](../README.md) | [繁體中文](README.zh-Hant.md) | [简体中文](README.zh-Hans.md)

</div>

> [!IMPORTANT]
> 『モンスターハンターワイルズ：アセンダンス』のデータベースをお探しですか？ https://github.com/dzxrly/MHWS-in-json/blob/MHWAOBT/docs/README.ja.md をご覧ください。

リポジトリに収録した『モンスターハンターワイルズ』の JSON データを、Excel ブックと配布用アーカイブに変換します。JSON のディレクトリ構成は [eigeen/mhws-data-dump-scripts](https://github.com/eigeen/mhws-data-dump-scripts) と [dtlnor/MHWs-in-json](https://github.com/dtlnor/MHWs-in-json) を参考にしています。

<div align="center">

<a href="https://github.com/dzxrly/PyREUser3">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/dzxrly/PyREUser3/branding/powered-by-pyreuser3-dark.svg">
    <img alt="Powered by PyREUser3" src="https://raw.githubusercontent.com/dzxrly/PyREUser3/branding/powered-by-pyreuser3-light.svg">
  </picture>
</a>

</div>

## ウェブサイト

[サイトを開く](https://mhws-info.eggtargaryen.com/)

- **クエスト情報**。分類・★・歴戦状態での絞り込みや検索に対応し、一覧と各分類ともに星の多い順に並びます。個別ページではターゲットの体力分布、状態や人数などの条件別倍率、クエスト報酬を確認できます。
- **モンスターの行動ロジック**。大型モンスター 34 体を収録し、変種ごとに個別ページを用意しています。距離・角度・状態で絞り込める決定木（検索・SVG 書き出し対応）に加え、元データのフローチャートとアクション名の対照表も確認できます。通常の戦闘時の行動選択と、上流の呼び出し関係が未確認の局所入口は分けて表示します。特殊対応の判定は、特定のロープ懸垂／スイング動作、ターゲット付近のナビゲーション状況、指定戦闘エリア境界の隔たりなどを対象とし、後続の行動は各モンスターの元のテーブルに従います。位置参照の異常や状況情報の不足時は未確定として両方の分岐を表示します。
- **スキル効果の数値**。各スキルのレベル別効果量、計算方法、発動条件を確認でき、種類での絞り込みやキーワード検索に対応しています。個別ページでは適用状況やコード上の根拠も参照できます。
- **武器モーション値**。全 14 武器種と弾を収録し、武器の切り替えやアクション名検索に対応しています。各ヒット判定のモーション値、固定属性とその値（「—」は固定属性なし）、固定ダメージ、気絶値、属性・状態異常・部位破壊の補正、固定状態異常の種類と元の値（`0` はそのまま保持し、未指定は「—」。状態異常補正や実際の発生確率・ダメージとは別）、判定条件を一覧できます。単一判定・複数判定のアクションとも、全幅で追従するグループ見出しを使用します。
- **ボウガンの弾**。弾種ごとにヘビィボウガンとライトボウガンの既定の単発ヒットにおける物理モーション値と倍率（モーション値は実際の与ダメージではありません）を比較でき、命中時の攻撃力加算は別枠で表示します。元データの表では固定状態異常の種類と元の値も表示します（`0` はそのまま保持し、未指定は「—」。倍率や実際の発生確率・ダメージとは別）。距離グラフではスキル「弾導強化」のレベルや命中距離を調整でき、実際の適正距離と照準の表示を区別して確認できます。
- **自動装備シミュレーター**では、目標スキルの最低レベルを満たす装備の組み合わせを検索でき、武器やスキルの長い一覧はキーワードで絞り込めます。初期設定では全護石プール（正規の組み合わせのみ）を対象とし、装飾品は十分にある前提で最大 200 セットまで検索でき、結果の上限や所持数の変更にも対応しています。所持護石リストには生産護石やカスタム鑑定護石を追加でき、鑑定護石の追加時には同時に出現可能なスロット、スキル、レベルが自動で絞り込まれます。「抽選外の組み合わせを許可」にチェックを入れると抽選外の護石も保存でき、抽選外の護石は「所持護石のみ」モードでチェックを入れた場合のみ検索に使われます。設定はお使いのブラウザにローカル保存されます。

## 実行方法

```powershell
python -m pip install -r requirements.txt
python main.py
```

リポジトリ直下の [config.py](../config.py) でパスと出力言語を設定します。`GAME_VERSION` はスキル効果の説明を確認したゲームのビルドを示し、`VERSION` は配布用アーカイブのファイル名に使います。`main.py` はコマンドライン引数を取らず、結果を `output/` に書き出します。出力に失敗した場合は、前回の出力が残ります。テストは `python -B -m tests` で実行できます。

## ディレクトリ構成

```text
main.py, config.py           # 実行入口と設定
MHWS-in-json/                # 入力 JSON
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

入力データを更新したら、`python -m src.site_data` で静的 JSON を生成し直します。書き出し時に各言語のゲーム内テキストを解決し、`src/site_data/data/<言語コード>/<モジュール>/` に保存します。サイトからは `/data/<言語コード>/<モジュール>/` で読み込みます。容量の大きいモンスターのグラフデータは、同じデータディレクトリの `enemy_battle_logic/<enemyId>/` にモンスターごとに置き、各言語版で共有します。自動装備シミュレーターの共有ルールと言語別の名称は、同じデータディレクトリ内の `equipment_builder/data.json` と `<locale>/equipment_builder/index.json` に書き出します。テストでは、収録済みの JSON と再生成した JSON を照合します。サイトは Node.js 22.12 以降で単独ビルドできます。`npm --prefix web ci` に続けて `npm --prefix web run build` を実行すると、TypeScript の型チェックとビルドを行います。

ビルドすると、多言語の事前レンダリング済みページ、`sitemap.xml`、`robots.txt` が `web/dist/` に出力されます。各言語のページには正規 URL と、対応する他言語版へのリンクが含まれます。別のドメインで公開する場合は、ビルド前に `SITE_ORIGIN` に `https://example.com` のようなオリジンを設定します。プレビューの公開時は `MHWS_SITE_PREVIEW=1` でクローラーのアクセスを制限できます。調査用のプレビューデータを使う場合は、この制限が自動で有効になります。

## 配布用アーカイブ

データベースのアーカイブとサイトは同じコミットから公開します。公開するには、メンテナーが **Actions → Publish database and website → Run workflow** で `main` を選んでワークフローを実行します。`stage_only` の既定値は `false` です。`true` にした場合もサイトはデプロイされますが、データベースのアーカイブと `release.json` は Actions のアーティファクトとして 3 日間のみ保持されます。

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

`MHWS-in-json_<バージョン>.zip` には、入力 JSON を Excel ブックとは別に収録しています。`Enums_Internal.json` の `_Fixed` ID は負の値になる場合があるため、元の値のままリソース表と照合してください。

## 抽出ツール

`sdk/` のオフラインツールは、ゲームファイルを読み取り、静的 JSON を出力します。`python -m sdk` で抽出メニューを開けます。サイト用データやスキル効果の Excel ブックを個別に生成するコマンドもメニューで確認できます。

- **モンスターの行動ロジック**（`sdk.enemy_logic_exporter`）。ゲームファイルから行動ロジックを抽出し、行動分岐図の元になる JSON を生成します。`src/processed_data/enemy_battle_logic/models` にある 34 件のモデルでは、未解明の分岐に印を付けています。
- **スキル効果**（`sdk.skill_effect_exporter`）。各スキルを参照するネイティブ関数を特定し、レベルごとの効果を求めます。効果と処理の対応関係は `SkillDetails.xlsx` の元になる JSON に出力します。
- **武器アクションの対応付け**（`sdk.action_map_exporter`）。同じゲームビルドのダンプと変換済み JSON から、`WeaponActionValues.xlsx` の動作名に使う `MHWS-in-json/ActionMap.json` を生成します。

SDK を使うには、ゲームのメモリーダンプから取得した実行ファイル（例 `MonsterHunterWilds_dump.exe`）と、REFramework で取得した `il2cpp_dump.json` を用意してください。SDK はゲームバージョンを記録しません。セットアップ（`sdk/setup_env.ps1`）と使い方は [SDK ガイド](../sdk/docs/README.ja.md) を参照してください。サイトや Excel ブックの再生成は、収録済みデータだけで実行できます。

## データの見方

- `SkillDetails.xlsx` の各行には、あるレベルでの 1 つのスキル効果について、効果量、適用対象、計算方法、発動条件、単位を記載しています。効果量は対象のスキルだけを装備で付与した場合の値です。条件によって変わる値は条件ごとに行を分けています。一覧シート「技能」はマッピング元の ID を保持し、対応先が明確な項目は「映射技能」列から対象行へリンクします（「见映射技能」）。リソース参照のみがある項目は「仅资源关联」のまま残します。
- `MissionData.xlsx` では、クエストのクリア条件を 1 行ずつ記載しています。`SoloHealth` はクエスト難度、抽選される体力段階、個体の形態補正（`Legendary`）を反映した、ソロ時の開始時最大体力の候補です。
- `WeaponActionValues.xlsx` の生成には `MHWS-in-json/ActionMap.json` が必要です。同じビルドの入力で `python -m sdk.action_map_exporter extract` を実行して再生成するか、`MHWS_ACTION_MAP_PATH` で別のファイルを指定してください。対応付けは実際の再生・発生段階に沿って共有判定、条件、根拠の確かさを保持し、語彙の推測による弱い一致はアクションとして公開しません。`MappingNameSource` は表示名の出典、`MappingConfidence` は対応関係の根拠水準を示します。`MappingCondition` は確認済みの条件（斬撃の方向、モードや段階、関連トラックの条件である溜め段階・真・溜め斬りの 2 段目の強化の有無・蝕攻の装衣の発動状態、および弾体ごとの発生条件）を記録します。1 件の `shell_path` 内の条件はすべて同時に満たす必要があり、複数件の `shell_path` は択一の経路を表します。条件付きの攻撃が必ず同時に命中するものとはみなさないでください。未解明または一致しない項目は空欄です。
- `graphic_preset.xlsx` では、`StreamingMeshLimit` を独立シートとして元の順序のまま収録し、同じしきい値や `0` も保持します。
