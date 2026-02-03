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
    contract_size: float
    bankruptcy_threshold: float
    bankruptcy_threshold_daily_rate: float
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

    # NASDAQ (USD) prices
    nasdaq_open_usd = filtered_data['NASDAQ_OPEN'].values
    nasdaq_high_usd = filtered_data['NASDAQ_HIGH'].values
    nasdaq_low_usd = filtered_data['NASDAQ_LOW'].values
    nasdaq_close_usd = filtered_data['NASDAQ_CLOSE'].values
    
    # USDJPY prices (for conversion)
    usdjpy_close = filtered_data['USDJPY_CLOSE'].values
    
    n = len(nasdaq_close_usd)

    # CFD PnL Calculation (USD based, converted to JPY)
    # PnL_jpy = (Price_current_usd - Price_entry_usd) * Lot * ContractSize * USDJPY_current
    entry_price_usd = nasdaq_open_usd[0]
    
    def get_pnl(price_usd_array, usdjpy_array):
        return (price_usd_array - entry_price_usd) * lot_size * params.contract_size * usdjpy_array

    close_pnl = get_pnl(nasdaq_close_usd, usdjpy_close)
    high_pnl = get_pnl(nasdaq_high_usd, usdjpy_close)
    low_pnl = get_pnl(nasdaq_low_usd, usdjpy_close)
    
    close_balance = initial_balance + close_pnl
    high_balance = initial_balance + high_pnl
    low_balance = initial_balance + low_pnl

    # --- Daily Drawdown Check ---
    num_days = n // params.bars_per_day
    day_start_indices = np.arange(num_days) * params.bars_per_day
    day_end_indices = (np.arange(num_days) + 1) * params.bars_per_day - 1
    
    # Each day's start balance (equity at start of day)
    # Day 0 start balance is initial_balance
    daily_start_balances = np.zeros(num_days)
    daily_start_balances[0] = initial_balance
    if num_days > 1:
        daily_start_balances[1:] = close_balance[day_end_indices[:-1]]
    
    # Daily Bankruptcy (Loss of X% from day's start balance)
    daily_bankruptcy_index = None
    for d in range(num_days):
        day_range_start = d * params.bars_per_day
        day_range_end = min((d + 1) * params.bars_per_day, n) # Ensure not to go out of bounds
        
        day_lows = low_balance[day_range_start:day_range_end]
        day_threshold = daily_start_balances[d] * (1 - params.bankruptcy_threshold_daily_rate)
        
        fail_indices = np.where(day_lows <= day_threshold)[0]
        if fail_indices.size > 0:
            daily_bankruptcy_index = day_range_start + fail_indices[0]
            break

    # Total Bankruptcy (Loss of X% from initial balance)
    total_bankruptcy_indices = np.where(low_balance <= params.bankruptcy_threshold)[0]
    total_bankruptcy_index = total_bankruptcy_indices[0] if total_bankruptcy_indices.size > 0 else None
    
    # Final Bankruptcy Index (whichever comes first)
    bankruptcy_index = None
    if daily_bankruptcy_index is not None and total_bankruptcy_index is not None:
        bankruptcy_index = min(daily_bankruptcy_index, total_bankruptcy_index)
    elif daily_bankruptcy_index is not None:
        bankruptcy_index = daily_bankruptcy_index
    elif total_bankruptcy_index is not None:
        bankruptcy_index = total_bankruptcy_index

    # Profit Taking (Gain of X% from initial balance)
    profit_indices = np.where(high_balance >= params.profit_target)[0]
    profit_index = profit_indices[0] if profit_indices.size > 0 else None

    # Increment Condition (Profit of X% on Y days)
    daily_closes = close_balance[day_end_indices]
    daily_increments = np.zeros(num_days)
    if num_days > 0:
        daily_increments[0] = (daily_closes[0] - initial_balance) / initial_balance
    if num_days > 1:
        daily_increments[1:] = (daily_closes[1:] - daily_closes[:-1]) / initial_balance
    
    increment_days = np.where(daily_increments >= params.increment_rate_target)[0]
    if len(increment_days) >= params.days_required_for_increment_goal:
        achieved_day = increment_days[params.days_required_for_increment_goal - 1] + 1
        increment_condition_index = achieved_day * params.bars_per_day - 1
    else:
        increment_condition_index = None

    def days_taken(index: int):
        return (filtered_data['datetime'].iloc[index] - filtered_data['datetime'].iloc[0]).days

    # Correct Logic: Profit-taking OR Increment Condition (whichever first, provided not bankrupt before)
    # Actually, Profit-taking usually takes precedence or they are combined.
    # In Fintokei, reaching the target is the goal.
    
    success_index = None
    status = "Undecided"
    
    # Reaching profit target OR reaching increment goal
    if (profit_index is not None) and (increment_condition_index is not None):
        success_index = min(profit_index, increment_condition_index)
        status = "Profit-Taking" if profit_index <= increment_condition_index else "Increment"
    elif profit_index is not None:
        success_index = profit_index
        status = "Profit-Taking"
    elif increment_condition_index is not None:
        success_index = increment_condition_index
        status = "Increment"
        
    if success_index is not None:
        if (bankruptcy_index is not None) and (bankruptcy_index < success_index):
            return {
                "status": "Bankruptcy",
                "time_taken": days_taken(bankruptcy_index),
                "max_dd": None, # Will calculate for whole period later
                "avg_dd": None,
                "return_rate": None,
                "balances": low_balance[:bankruptcy_index+1],
                "high_balances": high_balance[:bankruptcy_index+1]
            }
        else:
            return {
                "status": status,
                "time_taken": days_taken(success_index),
                "max_dd": None,
                "avg_dd": None,
                "return_rate": None,
                "balances": low_balance[:success_index+1],
                "high_balances": high_balance[:success_index+1]
            }
    else:
        if bankruptcy_index is not None:
            return {
                "status": "Bankruptcy",
                "time_taken": days_taken(bankruptcy_index),
                "max_dd": None,
                "avg_dd": None,
                "return_rate": None,
                "balances": low_balance[:bankruptcy_index+1],
                "high_balances": high_balance[:bankruptcy_index+1]
            }
        else:
            return {
                "status": "Undecided",
                "time_taken": None,
                "max_dd": None,
                "avg_dd": None,
                "return_rate": None,
                "balances": low_balance,
                "high_balances": high_balance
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
    bankruptcy_drawdown_rate_daily = float(config['trading'].get('bankruptcy_drawdown_rate_daily', 0.05))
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
        contract_size=basic_lot_size_fintokei,
        bankruptcy_threshold=initial_balance * (1 - bankruptcy_drawdown_rate),
        bankruptcy_threshold_daily_rate=bankruptcy_drawdown_rate_daily,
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

    # 出力ディレクトリ用にPath生成
    Path(result_dir).mkdir(parents=True, exist_ok=True)

    for amount_size in amount_sizes:
        simulation_results = []

        for year in sorted(data['year'].unique()):
            year_data = data[data['year'] == year]
            year_dates = year_data['DATE'].unique()

            if len(year_dates) < samples_per_year:
                continue

            if year == data['year'].max():
                print(f"Year {year} is the last year. Skipping simulation for this year.")
                continue

            sampled_dates = random.sample(list(year_dates), samples_per_year)

            for date in sampled_dates:
                # 少なくとも1日以上のデータがあるか簡易チェック（詳細は関数内）
                result = optimized_simulate_trading(
                    dataframe=data,
                    start_date=date,
                    initial_balance=params.initial_balance,
                    lot_size=amount_size,
                    params=params,
                )
                
                # シミュレーション全期間のドローダウンを再計算
                max_dd, avg_dd = function.drawdown_ratio(result["balances"], result["high_balances"])
                
                # 最終リターン率
                final_balance = result["balances"][-1]
                return_rate = (final_balance / params.initial_balance) - 1

                simulation_results.append({
                    "year": year,
                    "date": date,
                    "status": result["status"],
                    "time_taken": result["time_taken"],
                    "max_dd": max_dd * 100,
                    "avg_dd": avg_dd * 100,
                    "return_rate": return_rate * 100,
                })

        results_df = pd.DataFrame(simulation_results)
        print(f"\n--- Results for amount_size: {amount_size} ---")
        function.plot_histgram(results_df, amount_size, result_dir=result_dir, show=gui)

        results_df["calmar_ratio_max"] = results_df["return_rate"] / results_df["max_dd"].replace(0, np.nan)
        print(f"Overall Profit Rate: {(results_df['status'].isin(['Profit-Taking', 'Increment'])).mean()*100:.2f}%")
        print(f"Overall Bankruptcy Rate: {(results_df['status'] == 'Bankruptcy').mean()*100:.2f}%")
        print(f"Avg Max Drawdown: {results_df['max_dd'].mean():.2f}%")
        if "time_taken" in results_df:
            avg_days = results_df[results_df["status"].isin(["Profit-Taking", "Increment"])]["time_taken"].mean()
            print(f"Avg Days to Success: {avg_days:.2f} days")


def main():
    parser = argparse.ArgumentParser(description="NASDAQ backtesting runner (Corrected CFD Logic)")
    parser.add_argument("--config", default="config.yaml", help="設定ファイルのパス")
    args = parser.parse_args()
    run(config_path=args.config)


if __name__ == "__main__":
    main()


