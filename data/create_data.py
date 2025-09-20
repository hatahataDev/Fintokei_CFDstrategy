from pathlib import Path
from typing import List

import pandas as pd


# このスクリプトは data/ ディレクトリ配下の生データ（USDJPY と NASDAQ）を結合し、
# 円建て換算済みの時系列 `nasdaq100_yen_based_hourly.csv` を data/ に生成します。


DATA_DIR: Path = Path(__file__).resolve().parent
NASDAQ_FILE: Path = DATA_DIR / 'US100Cash_H1_201301020000_202412132300.csv'
USDJPY_FILE: Path = DATA_DIR / 'USDJPY_H1_201301012300_202412132300.csv'
OUTPUT_FILE: Path = DATA_DIR / 'nasdaq100_yen_based_hourly.csv'


def ensure_exists(path: Path) -> None:
    """指定パスの存在を検証し、存在しなければ分かりやすい例外を送出する。"""
    if not path.exists():
        raise FileNotFoundError(f"入力ファイルが見つかりません: {path}")


def load_source_csv(path: Path, sep: str = '\t') -> pd.DataFrame:
    """角括弧付きカラムを持つソースCSVを読み込む。デフォルトはTSV。"""
    ensure_exists(path)
    return pd.read_csv(path, sep=sep)


def rename_ohlc_columns(df: pd.DataFrame, prefix: str) -> pd.DataFrame:
    """<OPEN>/<HIGH>/<LOW>/<CLOSE> を 接頭辞付き OHLC 名に正規化する。"""
    renamed = df.rename(
        columns={
            "<DATE>": "DATE",
            "<TIME>": "TIME",
            "<OPEN>": f"{prefix}_OPEN",
            "<HIGH>": f"{prefix}_HIGH",
            "<LOW>": f"{prefix}_LOW",
            "<CLOSE>": f"{prefix}_CLOSE",
        }
    )
    return renamed


def merge_on_datetime(usdjpy_df: pd.DataFrame, nasdaq_df: pd.DataFrame) -> pd.DataFrame:
    """DATE/TIME キーでUSDJPYとNASDAQを左外部結合する。"""
    required_cols: List[str] = ["DATE", "TIME"]
    for c in required_cols:
        if c not in usdjpy_df.columns or c not in nasdaq_df.columns:
            raise KeyError(f"マージキー '{c}' が不足しています")
    return pd.merge(usdjpy_df, nasdaq_df, on=["DATE", "TIME"], how="left")


def compute_nasdaq_jpy_columns(df: pd.DataFrame) -> pd.DataFrame:
    """
    USDJPY の終値をレートとして、NASDAQ の各OHLCを円建て換算する。
    換算列: NASDAQ_JPY_OPEN/HIGH/LOW/CLOSE
    """
    needed = ["NASDAQ_OPEN", "NASDAQ_HIGH", "NASDAQ_LOW", "NASDAQ_CLOSE", "USDJPY_CLOSE"]
    for c in needed:
        if c not in df.columns:
            raise KeyError(f"必要なカラム '{c}' が見つかりません")

    df["NASDAQ_JPY_OPEN"] = df["NASDAQ_OPEN"] * df["USDJPY_CLOSE"]
    df["NASDAQ_JPY_HIGH"] = df["NASDAQ_HIGH"] * df["USDJPY_CLOSE"]
    df["NASDAQ_JPY_LOW"] = df["NASDAQ_LOW"] * df["USDJPY_CLOSE"]
    df["NASDAQ_JPY_CLOSE"] = df["NASDAQ_CLOSE"] * df["USDJPY_CLOSE"]
    return df


def interpolate_columns(df: pd.DataFrame, columns: List[str]) -> pd.DataFrame:
    """指定カラムを線形補間し、欠損を滑らかに補完する。"""
    existing = [c for c in columns if c in df.columns]
    if existing:
        df[existing] = df[existing].interpolate(method="linear")
    return df


def safe_drop(df: pd.DataFrame, columns: List[str]) -> pd.DataFrame:
    """存在する列のみ安全に削除する。"""
    existing = [c for c in columns if c in df.columns]
    if existing:
        df = df.drop(columns=existing)
    return df


def main() -> None:
    """データ作成のエントリポイント。data/から読み、data/へ出力する。"""
    nasdaq_raw = load_source_csv(NASDAQ_FILE)
    usdjpy_raw = load_source_csv(USDJPY_FILE)

    nasdaq = rename_ohlc_columns(nasdaq_raw, prefix="NASDAQ")
    usdjpy = rename_ohlc_columns(usdjpy_raw, prefix="USDJPY")

    merged = merge_on_datetime(usdjpy, nasdaq)
    merged = compute_nasdaq_jpy_columns(merged)

    columns_to_interpolate = [
        "NASDAQ_OPEN",
        "NASDAQ_HIGH",
        "NASDAQ_LOW",
        "NASDAQ_CLOSE",
        "NASDAQ_JPY_OPEN",
        "NASDAQ_JPY_HIGH",
        "NASDAQ_JPY_LOW",
        "NASDAQ_JPY_CLOSE",
    ]
    merged = interpolate_columns(merged, columns_to_interpolate)

    # マージ由来の不要列を（存在すれば）削除
    merged = safe_drop(merged, ["<TICKVOL>_y", "<VOL>_y", "<SPREAD>_y"])

    # 最初の1行を削除（元データ仕様に合わせる）
    cleaned = merged.iloc[1:].reset_index(drop=True)

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    cleaned.to_csv(OUTPUT_FILE, index=False)
    print(f"Saved: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()