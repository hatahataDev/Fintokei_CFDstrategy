### data ディレクトリの目的

NASDAQ（USD建て）とUSDJPYの時系列データ（TSV）を結合し、NASDAQのOHLCを円建てに換算した時間足CSVを生成するためのユーティリティを格納します。

生成物はバックテスト用の入力ファイル `data/nasdaq100_yen_based_hourly.csv` です。

### 前提となる入力ファイル
- `data/US100Cash_H1_*.csv`（タブ区切りTSV）
  - カラム例: `<DATE>`, `<TIME>`, `<OPEN>`, `<HIGH>`, `<LOW>`, `<CLOSE>`
- `data/USDJPY_H1_*.csv`（タブ区切りTSV）
  - カラム例: `<DATE>`, `<TIME>`, `<OPEN>`, `<HIGH>`, `<LOW>`, `<CLOSE>`

同一の `DATE` と `TIME` をキーにマージします。

### 使い方
```bash
python data/create_data.py
```

実行が成功すると、以下が生成されます。
- `data/nasdaq100_yen_based_hourly.csv`

### 生成される主なカラム
- `DATE`, `TIME`
- `USDJPY_OPEN`, `USDJPY_HIGH`, `USDJPY_LOW`, `USDJPY_CLOSE`
- `NASDAQ_OPEN`, `NASDAQ_HIGH`, `NASDAQ_LOW`, `NASDAQ_CLOSE`
- `NASDAQ_JPY_OPEN`, `NASDAQ_JPY_HIGH`, `NASDAQ_JPY_LOW`, `NASDAQ_JPY_CLOSE`

`NASDAQ_JPY_*` は `NASDAQ_* × USDJPY_CLOSE` で換算しています。

### 実装上の注意（create_data.py）
- 欠損値は主要カラムに対して線形補間を実施
- マージ後に不要な列（存在する場合のみ）を安全に削除
- 元データ仕様に合わせ、先頭1行を削除
- 入力ファイルの存在チェック、必須カラムの検証を実施

### よくあるエラー
- FileNotFoundError: 入力TSVが `data/` に存在しない場合に発生
- KeyError: 入力TSVに必要なカラムが欠落している場合に発生

### バックテストとの関係
上位の `config.yaml` における設定例:
```yaml
data:
  csv_path: data/nasdaq100_yen_based_hourly.csv
```
生成後は以下でバックテストを実行できます。
```bash
python -m simulation.run_analysis --config config.yaml
```


