import argparse
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import List, Optional
import random
from datetime import datetime

import numpy as np
import pandas as pd
import matplotlib
import yaml


HOURS_PER_DAY = 24


@dataclass
class SimulationParams:
    initial_balance: float
    basic_lot_size_fintokei: float
    bankruptcy_threshold: float
    profit_target: float
    bars_per_day: int
    days_required_for_increment_goal: int
    increment_rate_target: float


def load_config(config_path: str) -> dict:
    with open(config_path, 'r') as f:
        return yaml.safe_load(f)


def to_decimal(value: float) -> Decimal:
    return Decimal(str(value))


def generate_amount_sizes(start: float, end: float, step: float) -> List[float]:
    start_d = to_decimal(start)
    end_d = to_decimal(end)
    step_d = to_decimal(step)
    values: List[float] = []
    current = start_d
    # 終了値を含む（小数誤差排除）
    while current <= end_d + Decimal('1e-12'):
        # 表示/計算の安定のため小数第2位まで丸め（必要に応じて調整）
        rounded = current.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
        values.append(float(rounded))
        current += step_d
    return values


def optimized_simulate_trading(dataframe: pd.DataFrame, start_date: str, initial_balance: float, lot_size: float, params: SimulationParams):
    start_datetime = pd.to_datetime(start_date)

    filtered_data = dataframe[dataframe['datetime'] >= start_datetime].reset_index(drop=True)
    if len(filtered_data) < 2:
        return {"status": "Undecided", "time_taken": None}

    open_prices = filtered_data['NASDAQ_JPY_OPEN'].values
    high_prices = filtered_data['NASDAQ_JPY_HIGH'].values
    low_prices = filtered_data['NASDAQ_JPY_LOW'].values
    close_prices = filtered_data['NASDAQ_JPY_CLOSE'].values
    n = len(close_prices)

    # 正規化は行わず、一定ロットで損益を計算
    delta_from_initial = (close_prices - open_prices[0]) * lot_size
    close_balance = initial_balance + delta_from_initial

    delta_low = (low_prices - open_prices[0]) * lot_size
    delta_high = (high_prices - open_prices[0]) * lot_size
    low_balance = initial_balance + delta_low
    high_balance = initial_balance + delta_high

    # ドローダウンと1年後リターン
    # 遅延インポートで循環依存とバックエンド設定の影響を回避
    from . import function as _function
    max_dd, avg_dd = _function.drawdown_ratio(
        low_balance[:365 * params.bars_per_day], high_balance[:365 * params.bars_per_day]
    )
    return_rate = high_balance[365 * params.bars_per_day] / params.initial_balance - 1

    bankruptcy_indices = np.where(low_balance <= params.bankruptcy_threshold)[0]
    bankruptcy_index = bankruptcy_indices[0] if bankruptcy_indices.size > 0 else None

    profit_indices = np.where(high_balance >= params.profit_target)[0]
    profit_index = profit_indices[0] if profit_indices.size > 0 else None

    num_days = n // params.bars_per_day
    day_end_indices = (np.arange(num_days) + 1) * params.bars_per_day - 1
    daily_closes = close_balance[day_end_indices]

    daily_increments = np.empty(num_days)
    if num_days > 0:
        daily_increments[0] = (daily_closes[0] - params.initial_balance) / params.initial_balance
    if num_days > 1:
        daily_increments[1:] = (daily_closes[1:] - daily_closes[:-1]) / params.initial_balance

    increment_days = np.where(daily_increments >= params.increment_rate_target)[0]
    if len(increment_days) >= params.days_required_for_increment_goal:
        achieved_day = increment_days[params.days_required_for_increment_goal - 1] + 1
        increment_condition_index = achieved_day * params.bars_per_day - 1
    else:
        increment_condition_index = None

    def days_taken(index: int):
        return (filtered_data['datetime'].iloc[index] - filtered_data['datetime'].iloc[0]).days

    if (profit_index is not None) and (increment_condition_index is not None):
        final_clear_index = max(profit_index, increment_condition_index)
        if (bankruptcy_index is not None) and (bankruptcy_index < final_clear_index):
            return {
                "status": "Bankruptcy",
                "time_taken": days_taken(bankruptcy_index),
                "max_dd": max_dd,
                "avg_dd": avg_dd,
                "return_rate": return_rate,
            }
        if profit_index > increment_condition_index:
            return {
                "status": "Profit-Taking",
                "time_taken": days_taken(final_clear_index),
                "max_dd": max_dd,
                "avg_dd": avg_dd,
                "return_rate": return_rate,
            }
        else:
            return {
                "status": "Increment",
                "time_taken": days_taken(final_clear_index),
                "max_dd": max_dd,
                "avg_dd": avg_dd,
                "return_rate": return_rate,
            }
    else:
        if bankruptcy_index is not None:
            return {
                "status": "Bankruptcy",
                "time_taken": days_taken(bankruptcy_index),
                "max_dd": max_dd,
                "avg_dd": avg_dd,
                "return_rate": return_rate,
            }
        return {
            "status": "Undecided",
            "time_taken": None,
            "max_dd": max_dd,
            "avg_dd": avg_dd,
            "return_rate": return_rate,
        }


def run(config_path: str):
    config = load_config(config_path)

    data_path = config['data']['csv_path']
    amount_start = float(config['simulation']['amount_start'])
    amount_end = float(config['simulation']['amount_end'])
    amount_step = float(config['simulation']['amount_step'])
    samples_per_year = int(config['simulation']['samples_per_year'])
    seed = config['simulation']['seed']
    gui = bool(config['simulation']['gui'])
    result_dir = str(config['simulation']['result_dir'])

    initial_balance = float(config['trading']['initial_balance'])
    basic_lot_size_fintokei = float(config['trading']['basic_lot_size_fintokei'])
    bankruptcy_drawdown_rate = float(config['trading']['bankruptcy_drawdown_rate'])
    profit_target_rate = float(config['trading']['profit_target_rate'])
    hours_per_bar = int(config['trading']['hours_per_bar'])
    days_required = int(config['trading']['days_required_for_increment_goal'])
    increment_rate_target = float(config['trading']['increment_rate_target'])

    # GUI制御（ヘッドレスが基本動作）
    if not gui:
        matplotlib.use('Agg')

    if seed is not None:
        random.seed(seed)
        np.random.seed(seed)

    bars_per_day = HOURS_PER_DAY // hours_per_bar

    params = SimulationParams(
        initial_balance=initial_balance,
        basic_lot_size_fintokei=basic_lot_size_fintokei,
        bankruptcy_threshold=initial_balance * (1 - bankruptcy_drawdown_rate),
        profit_target=initial_balance * (1 + profit_target_rate),
        bars_per_day=bars_per_day,
        days_required_for_increment_goal=days_required,
        increment_rate_target=increment_rate_target,
    )

    # 入力データ読み込み
    data = pd.read_csv(data_path, delimiter=',')
    data['datetime'] = pd.to_datetime(data['DATE'] + ' ' + data['TIME'], format='%Y.%m.%d %H:%M:%S')
    data['year'] = data['datetime'].dt.year

    # 遅延インポート（バックエンド設定後に行う）
    from . import function

    # AMOUNT_SIZE のレンジ生成（終了値を含む）
    amount_sizes = generate_amount_sizes(amount_start, amount_end, amount_step)

    # 出力ディレクトリ用にPath生成（関数側でも安全化するが念のため）
    Path(result_dir).mkdir(parents=True, exist_ok=True)

    for amount_size in amount_sizes:
        simulation_results = []

        for year in data['year'].unique():
            year_data = data[data['year'] == year]
            year_dates = year_data['DATE'].unique()

            if len(year_dates) < samples_per_year:
                print(f"Year {year} does not have enough data. Skipping. len = {len(year_dates)}")
                continue

            if year == data['year'].max():
                print(f"Year {year} is the last year. Skipping simulation for this year.")
                continue

            sampled_dates = random.sample(list(year_dates), samples_per_year)

            for date in sampled_dates:
                if len(data[pd.to_datetime(data["DATE"]) > datetime.strptime(date, "%Y.%m.%d")]) <= (365 * params.bars_per_day):
                    continue
                result = optimized_simulate_trading(
                    dataframe=data,
                    start_date=date,
                    initial_balance=params.initial_balance,
                    lot_size=amount_size * params.basic_lot_size_fintokei,
                    params=params,
                )
                simulation_results.append({
                    "year": year,
                    "date": date,
                    "status": result["status"],
                    "time_taken": result["time_taken"],
                    "max_dd": result["max_dd"] * 100,
                    "avg_dd": result["avg_dd"] * 100,
                    "return_rate": result["return_rate"] * 100,
                })

        results_df = pd.DataFrame(simulation_results)
        print(results_df)
        function.plot_histgram(results_df, amount_size, result_dir=result_dir, show=gui)

        # 要約統計（Calmar等）
        results_df["calmar_ratio_max"] = results_df["return_rate"] / results_df["max_dd"]
        results_df["calmar_ratio_avg"] = results_df["return_rate"] / results_df["avg_dd"]

        mean_return_rate = results_df["return_rate"].mean()
        std_return_rate = results_df["return_rate"].std()

        mean_max_dd = results_df["max_dd"].mean()
        std_max_dd = results_df["max_dd"].std()

        mean_avg_dd = results_df["avg_dd"].mean()
        std_avg_dd = results_df["avg_dd"].std()

        mean_calmar_ratio_max = results_df["calmar_ratio_max"].mean()
        std_calmar_ratio_max = results_df["calmar_ratio_max"].std()

        mean_calmar_ratio_avg = results_df["calmar_ratio_avg"].mean()
        std_calmar_ratio_avg = results_df["calmar_ratio_avg"].std()

        print("return_rate [%]")
        print(f"  Mean ± Std = {mean_return_rate:.2f} ± {std_return_rate:.2f}")
        print("Max_drawdown [%]")
        print(f"  Mean ± Std = {mean_max_dd:.2f} ± {std_max_dd:.2f}")
        print("Avg_drawdown [%]")
        print(f"  Mean ± Std = {mean_avg_dd:.2f} ± {std_avg_dd:.2f}")
        print("calmar_ratio(max)")
        print(f"  Mean ± Std = {mean_calmar_ratio_max:.2f} ± {std_calmar_ratio_max:.2f}")
        print("calmar_ratio(avg)")
        print(f"  Mean ± Std = {mean_calmar_ratio_avg:.2f} ± {std_calmar_ratio_avg:.2f}")


def main():
    # 基本はコマンドライン引数を使わない。必要な場合のみ設定ファイルパスを指定可能。
    parser = argparse.ArgumentParser(description="NASDAQ backtesting runner (config-driven)")
    parser.add_argument("--config", default="config.yaml", help="設定ファイルのパス（省略時は config.yaml）")
    args = parser.parse_args()

    run(config_path=args.config)


if __name__ == "__main__":
    main()


