# 必要なライブラリをインポート
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from datetime import datetime
from pathlib import Path

#残高グラフの表示
def _plot_balance_graph(balances, bankruptcy_threshold=None, profit_target=None):
  plt.figure(figsize=(10, 6))
  plt.plot(balances[:10000], label='Balance Over Time', marker='o', markersize=1, linestyle='-')
  if bankruptcy_threshold is not None:
    plt.axhline(bankruptcy_threshold, color='red', linestyle='--', label='Bankruptcy Threshold')
  if profit_target is not None:
    plt.axhline(profit_target, color='green', linestyle='--', label='Profit Target')
  plt.title('Balance Over Time')
  plt.xlabel('Time (Arbitrary Units)')
  plt.ylabel('Balance')
  plt.legend()
  plt.grid(True)
  plt.show()

#残高グラフの表示
def plot_histgram(results_df, AMOUNT_SIZE, result_dir: str = "./result", show: bool = False):
  # 年ごとの統計量を計算
  yearly_stats = results_df.groupby('year').agg(
      bankruptcy_rate=('status', lambda x: (x == "Bankruptcy").mean()),
      profit_taking_rate=('status', lambda x: (x == "Profit-Taking").mean()),
      avg_profit_days=('time_taken', 'mean')
  ).reset_index()

  # 表の整形
  yearly_stats.rename(columns={
      'year': 'Year',
      'bankruptcy_rate': 'Bankruptcy Rate (%)',
      'profit_taking_rate': 'Profit-Taking Rate (%)',
      'avg_profit_days': 'Avg Profit Days'
  }, inplace=True)
  yearly_stats['Bankruptcy Rate (%)'] *= 100
  yearly_stats['Profit-Taking Rate (%)'] *= 100

  # 全体の統計量を計算
  overall_stats = {
      "Overall Bankruptcy Rate (%)": (results_df['status'] == "Bankruptcy").mean() * 100,
      "Overall Increment Rate (%)": (results_df['status'] == "Increment").mean() * 100,
      "Overall Profit-Taking Rate (%)": (results_df['status'] == "Profit-Taking").mean() * 100,
      "Overall Avg Profit Days": results_df[(results_df['status'] == "Profit-Taking") | (results_df['status'] == "Increment")]['time_taken'].mean(),
  }

  # 全体統計を表示
  print("amount_size:", AMOUNT_SIZE)
  print("Overall Statistics:")
  for key, value in overall_stats.items():
      print(f"{key}: {value:.2f}")
	  
  # データの準備
  profit_days = results_df[(results_df['status'] == "Profit-Taking") | (results_df['status'] == "Increment")]['time_taken'].dropna()
  Increment_days = results_df[results_df['status'] == "Increment"]['time_taken'].dropna()
  bankruptcy_days = results_df[results_df['status'] == "Bankruptcy"]['time_taken'].dropna()

  # ビンの境界を共通化するため、両データの最小値と最大値を取得
  min_day = min(profit_days.min(), bankruptcy_days.min())
  max_day = max(profit_days.max(), bankruptcy_days.max())
  bins = np.linspace(min_day, max_day, 21)  # 20ビン

  # 確率質量に正規化するための重みを計算
  weights_profit = np.ones_like(profit_days) / (len(profit_days) + len(bankruptcy_days))
  weights_bankruptcy = np.ones_like(bankruptcy_days) /  (len(profit_days) + len(bankruptcy_days))

  # サブプロットを2行1列で作成し、共有するx軸とy軸を設定
  fig, axes = plt.subplots(nrows=2, ncols=1, figsize=(10, 12), sharex=True, sharey=True)

  # --- 利確日数のヒストグラムを1つ目のサブプロットにプロット ---
  axes[0].hist(profit_days, bins=bins, edgecolor='black', alpha=0.7, color='green', weights=weights_profit)
  axes[0].set_title('Days to Profit-Taking')
  axes[0].set_ylabel('Probability')

  # 中央値と平均値の計算
  median_profit = profit_days.median()
  mean_profit = profit_days.mean()

  # 中央値と平均値の線を描画
  axes[0].axvline(median_profit, color='blue', linestyle='--', linewidth=1.5, label=f'Median: {median_profit:.2f} days')
  axes[0].axvline(mean_profit, color='red', linestyle='-', linewidth=1.5, label=f'Mean: {mean_profit:.2f} days')
  axes[0].legend()

  # --- 破産日数のヒストグラムを2つ目のサブプロットにプロット ---
  axes[1].hist(bankruptcy_days, bins=bins, edgecolor='black', alpha=0.7, color='orange', weights=weights_bankruptcy)
  axes[1].set_title('Days to Bankruptcy')
  axes[1].set_xlabel('Days to Profit-Taking / Bankruptcy')
  axes[1].set_ylabel('Probability')

  # 中央値と平均値の計算
  median_bankruptcy = bankruptcy_days.median()
  mean_bankruptcy = bankruptcy_days.mean()

  # 中央値と平均値の線を描画
  axes[1].axvline(median_bankruptcy, color='blue', linestyle='--', linewidth=1.5, label=f'Median: {median_bankruptcy:.2f} days')
  axes[1].axvline(mean_bankruptcy, color='red', linestyle='-', linewidth=1.5, label=f'Mean: {mean_bankruptcy:.2f} days')
  axes[1].legend()

  # グラフ全体のタイトルを設定
  fig.suptitle(f'NASDAQ Histogram of Days to Profit-Taking and Bankruptcy with Statistics, AMOUNT_SIZE = {AMOUNT_SIZE:.2f}', fontsize=13)

  # 統計データのテキストを図の右側に配置
  stats_text = (
      f"Overall Bankruptcy Rate: {overall_stats['Overall Bankruptcy Rate (%)']:.2f}%\n"
      f"Overall Profit-Taking Rate: {overall_stats['Overall Profit-Taking Rate (%)']:.2f}%\n"
      f"Overall Increment Rate: {overall_stats['Overall Increment Rate (%)']:.2f}%\n"
      f"Overall Avg Profit Days: {overall_stats['Overall Avg Profit Days']:.2f} days"
  )
  fig.text(0.95, 0.5, stats_text, transform=fig.transFigure,
          fontsize=10, verticalalignment='center', horizontalalignment='right',
          bbox=dict(facecolor='white', alpha=0.7, edgecolor='black'))

  # レイアウトを調整して重なりを防ぐ
  plt.tight_layout(rect=[0, 0, 0.9, 1])

  # 各サブプロットにグリッドを追加
  for ax in axes:
      ax.grid(True)

  # 出力先ディレクトリの作成と保存
  output_dir = Path(result_dir)
  output_dir.mkdir(parents=True, exist_ok=True)
  plt.savefig(output_dir / f"amount_size_{AMOUNT_SIZE:.2f}.png")
  # プロット表示（GUI有効時のみ）
  if show:
      plt.show()
  else:
      plt.close(fig)

  # --- 年ごとの統計量の表示（オプション） ---
  print("\nYearly Statistics:")
  print(yearly_stats.to_string(index=False))

def drawdown_ratio(low_balance, high_balance):
    """
    最大ドローダウン率 (peak からの最大下落率) 及び平均ドローダウンを返す。
    
    引数:
        low_balance : np.ndarray or list
            資産額が時系列順に格納された配列(またはリスト)。
            例: [100000, 105000, 102000, 98000, 120000, ...]
    戻り値:
        float
            最大ドローダウン率 (0.0 ~ 1.0 の範囲)
    """
    # low_balance が配列なら要素数が 0 かどうかを確認
    if isinstance(low_balance, np.ndarray):
        if low_balance.size == 0:
            return 0.0
    else:
        # Pythonのリストとして受け取った場合は len() で確認
        if len(low_balance) == 0:
            return 0.0

    # NumPy配列に統一 (list も array に変換) して処理
    low_balance = np.asarray(low_balance, dtype=float)

    #backtesting と計算式を統一。（https://github.com/kernc/backtesting.py/blob/master/backtesting/_stats.py#L45）
    dd = 1 - low_balance / np.maximum.accumulate(high_balance)
    #元の配列         : [2 3 1 5 4]
    #np.maximum.accumulateの結果: [2 3 3 5 5]
    max_dd = dd.max()
    avg_dd = dd.mean()
 
    return max_dd ,avg_dd
	