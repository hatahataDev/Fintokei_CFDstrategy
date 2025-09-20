NASDAQ バックテスト（設定ファイル駆動）

## 概要
このリポジトリは、NASDAQ（円建て換算）でのバックテストを行い、指定レンジの AMOUNT_SIZE ごとの統計とヒストグラムを出力します。基本動作は設定ファイル `config.yaml` により駆動され、コマンドライン引数なしで実行できます。シミュレーション関連のスクリプトは `simulation/` 配下に配置しています。

## セットアップ
1. Python 3.10+ を用意
2. 依存関係をインストール
```bash
pip install -r requirements.txt
```

## データの準備
- `create_data.py` を用いて、`US100Cash_H1_*.csv`（NASDAQ）と `USDJPY_H1_*.csv`（USDJPY）をマージし、`nasdaq100_yen_based_hourly.csv` を生成します。
```bash
python data/create_data.py
```
既に `nasdaq100_yen_based_hourly.csv` がある場合は不要です。

## 実行方法
通常は引数なしで実行します（`config.yaml` を読み込み）。
```bash
python -m simulation.run_analysis
```
設定ファイルを切り替えたい場合：
```bash
python -m simulation.run_analysis --config config.yaml
```

## 設定ファイル（config.yaml）
主要項目のみ抜粋：
```yaml
data:
  csv_path: data/nasdaq100_yen_based_hourly.csv

simulation:
  amount_start: 0.20
  amount_end: 0.50
  amount_step: 0.10
  samples_per_year: 150
  seed: null
  gui: false
  result_dir: ./result

trading:
  initial_balance: 50000000
  basic_lot_size_fintokei: 21
  bankruptcy_drawdown_rate: 0.10
  profit_target_rate: 0.14
  hours_per_bar: 1
  days_required_for_increment_goal: 6
  increment_rate_target: 0.005
```

### AMOUNT_SIZE の扱い
- `amount_start` から `amount_end` までを `amount_step` 刻みで生成（終了値を含む）。
- 小数誤差を排除するため Decimal ベースでレンジ生成しています。
- 各 AMOUNT_SIZE に対して `lot_size = AMOUNT_SIZE * basic_lot_size_fintokei` を用いてシミュレーションします。

## 出力
- 各 AMOUNT_SIZE ごとに、`result/amount_size_{AMOUNT_SIZE}.png` を保存
- 図には利確/破産までの日数ヒストグラムと、統計（率・平均日数）を表示
- コンソールには Calmar 比などの要約統計を表示

## 注意事項
- 最終年のデータは将来を含むためサンプルから除外しています。
- 各年のデータ数が少ない場合はスキップします。
- `simulation.gui: true` の場合のみ図を表示します（通常は保存のみ）。

