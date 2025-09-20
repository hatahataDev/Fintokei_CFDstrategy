//+------------------------------------------------------------------+
//| カスタムエキスパートアドバイザー                                　　　　　　　　|
//| このEAは指定されたパラメータに基づいて取引を行い、                            |
//| ストップロスの調整を管理し、                                                |
//| 一定日数経過後の強制決済を処理します。                                  |
//+------------------------------------------------------------------+

#include <Trade\PositionInfo.mqh>
#include <Trade\Trade.mqh>

//+------------------------------------------------------------------+
//| 定数                                                             |
//+------------------------------------------------------------------+
const int INITIAL_WAIT_SECONDS = 30;       // EA開始後の待機時間（秒）
const int SECONDS_IN_A_DAY     = 86400;    // 1日の秒数
//+------------------------------------------------------------------+
//| 入力パラメータ                                                   |
//+------------------------------------------------------------------+
input double SL_Percent_Start    = 4.5;       // 開始時の残高に基づくストップロスの割合
input double SL_Percent_Initial  = 9.5;       // 初期残高に基づくストップロスの割合
input string Trade_Type          = "BUY";     // "BUY"または"SELL"
input int    Forced_Close_Days   = 29;        // ポジションを強制決済する日数
input double Lot_Size            = 5.8;       // 取引ロットサイズ
input double Initial_Balance     = 20000000;  // 初期口座残高

//+------------------------------------------------------------------+
//| グローバル変数                                                   |
//+------------------------------------------------------------------+
double   start_balance;             // EA開始時の口座残高
datetime start_time;                // EA開始時刻
datetime entry_time;                // ポジションエントリー時刻
bool     position_opened = false;   // ポジションが開かれているかを示すフラグ

CPositionInfo m_position;           // ポジション情報オブジェクト
CTrade        trade;                // 取引操作用オブジェクト

// 通知機能は廃止しました

// 通知送信機能（LINE Notify）は削除しました

//+------------------------------------------------------------------+
//| 調整済みティック値を取得する関数                                 |
//+------------------------------------------------------------------+
double GetAdjustedTickValue()
{
   // 現在のシンボルのティック値（1ティックあたりの利益額）を取得
   double tick_value = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE);

   // ティック値は通常、シンボルの「利益通貨」（SYMBOL_CURRENCY_PROFIT）で表示されます。
   // しかし、口座の基軸通貨（ACCOUNT_CURRENCY）と異なる場合、
   // ティック値を口座通貨に換算する必要があります。
   if (SymbolInfoString(_Symbol, SYMBOL_CURRENCY_PROFIT) != AccountInfoString(ACCOUNT_CURRENCY))
   {
      // 利益通貨と口座通貨の組み合わせで換算用の通貨ペアを作成
      string conversion_symbol = SymbolInfoString(_Symbol, SYMBOL_CURRENCY_PROFIT) + AccountInfoString(ACCOUNT_CURRENCY);

      // 換算用通貨ペアの現在のBID価格を取得（これが換算レートとなります）
      double conversion_rate = SymbolInfoDouble(conversion_symbol, SYMBOL_BID);

      // ティック値を口座通貨に換算
      tick_value *= conversion_rate;
   }

   // 口座通貨に換算された調整済みティック値を返す
   return tick_value;
}

//+------------------------------------------------------------------+
//| 許容損失を計算する関数                                           |
//+------------------------------------------------------------------+
double CalculateAllowableLoss(double balance, double percent)
{
   // 残高に対する許容損失額をパーセンテージで計算
   return balance * percent / 100.0;
}

//+------------------------------------------------------------------+
//| ストップロス距離を計算する関数                                   |
//+------------------------------------------------------------------+
double CalculateStopLossDistance(double allowable_loss, double tick_value, double lot_size)
{
   // 許容損失額をティック値とロットサイズで割って、ストップロスのティック数を計算
   return allowable_loss / (tick_value * lot_size);
}

//+------------------------------------------------------------------+
//| ストップロス価格を計算する関数                                   |
//+------------------------------------------------------------------+
double CalculateStopLossPrice(string trade_type_upper, double price, double stop_loss_distance)
{
   double sl_price;
   double point = SymbolInfoDouble(_Symbol, SYMBOL_POINT); // シンボルの最小価格変動単位

   // 取引タイプに応じてストップロス価格を計算
   if (trade_type_upper == "BUY")
   {
      // BUYの場合、現在価格からストップロス距離を引く
      sl_price = price - (stop_loss_distance * point);
   }
   else
   {
      // SELLの場合、現在価格にストップロス距離を加える
      sl_price = price + (stop_loss_distance * point);
   }
   return sl_price;
}

//+------------------------------------------------------------------+
//| 新規注文を発注する関数                                           |
//+------------------------------------------------------------------+
void PlaceNewOrder()
{
   // 取引タイプを大文字に変換して一貫性を確保
   string trade_type_upper = Trade_Type;
   StringToUpper(trade_type_upper);

   // 現在のシンボル価格を取得
   double entry_price;
   if (trade_type_upper == "BUY")
      entry_price = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   else
      entry_price = SymbolInfoDouble(_Symbol, SYMBOL_ASK);


   // 開始残高および初期残高に基づく許容損失を計算
   double allowable_loss_start   = CalculateAllowableLoss(start_balance, SL_Percent_Start);
   double allowable_loss_initial = CalculateAllowableLoss(Initial_Balance, SL_Percent_Initial);

   // 調整済みティック値を取得
   double tick_value = GetAdjustedTickValue();

   // ストップロス距離を計算
   double sl_distance_start   = CalculateStopLossDistance(allowable_loss_start, tick_value, Lot_Size);
   double sl_distance_initial = CalculateStopLossDistance(allowable_loss_initial, tick_value, Lot_Size);

   // より保守的な（小さい）ストップロス距離を選択
   double stop_loss_distance = MathMin(sl_distance_start, sl_distance_initial);

   // ストップロス価格を計算
   double sl_price = CalculateStopLossPrice(trade_type_upper, entry_price, stop_loss_distance);

   // 注文タイプを決定
   ENUM_ORDER_TYPE order_type = (trade_type_upper == "BUY") ? ORDER_TYPE_BUY : ORDER_TYPE_SELL;

   // 成行注文を発注
   if (trade.PositionOpen(_Symbol, order_type, Lot_Size, entry_price, sl_price, 0))
   {
      // 注文成功
      Print("Trade Success! Trade type: ", Trade_Type);

      // ポジションステータスを更新
      position_opened = true;
      entry_time      = TimeCurrent(); // ポジションオープン時刻を記録
   }
   else
   {
      // 注文失敗、エラーコードを表示
      Print("Order placement failed, error code: ", GetLastError());
   }
}

//+------------------------------------------------------------------+
//| ストップロスを再計算する関数                                     |
//+------------------------------------------------------------------+
void RecalculateStopLoss()
{
   // 現在のシンボル価格を取得（BUYポジションの場合はBID価格）
   double current_price = SymbolInfoDouble(_Symbol, SYMBOL_BID);

   // 取引タイプを大文字に変換して一貫性を確保
   string trade_type_upper = Trade_Type;
   StringToUpper(trade_type_upper);

   // 現在の証拠金と初期残高に基づく許容損失を計算
   double current_equity        = AccountInfoDouble(ACCOUNT_EQUITY); // 残高 + 浮動損益
   double allowable_loss_equity = CalculateAllowableLoss(current_equity, SL_Percent_Start);
   double allowable_loss_initial = CalculateAllowableLoss(Initial_Balance, SL_Percent_Initial);

   // より保守的な許容損失を選択
   double allowable_loss = MathMin(allowable_loss_equity, allowable_loss_initial);

   // 調整済みティック値を取得
   double tick_value = GetAdjustedTickValue();

   // ストップロス距離を計算
   double sl_distance = CalculateStopLossDistance(allowable_loss, tick_value, Lot_Size);

   // 新しいストップロス価格を計算
   double sl_price = CalculateStopLossPrice(trade_type_upper, current_price, sl_distance);

   // ポジションのストップロスを更新
   if (!trade.PositionModify(_Symbol, sl_price, 0))
   {
      Print("Failed to modify stop-loss, error code: ", GetLastError());
   }
   else
   {
      Print("Stop-loss successfully recalculated to: ", sl_price);
   }
}


//+------------------------------------------------------------------+
//| ストップロスが発動したか確認する関数                             |
//+------------------------------------------------------------------+
void CheckStopLoss(double current_balance)
{
   // 静的変数で最後に記録した残高を保持
   static double last_balance = start_balance;
   
   // 現在の残高が最後に記録した残高より減少している場合
   if (current_balance < last_balance)
   {
      // 残高が減少したため、ストップロスが発動した可能性がある
      string message = "Balance has decreased. A stop-loss might have been triggered.\n" +
                       "Previous balance: " + DoubleToString(last_balance, 2) + "\n" +
                       "Current balance: " + DoubleToString(current_balance, 2);
      
      // 通知機能は削除したためログ出力のみ
      Print(message);
      
      // 最後の残高を更新
      last_balance = current_balance;
   }
}

//+------------------------------------------------------------------+
//| 強制決済が必要か確認する関数                                     |
//+------------------------------------------------------------------+
void CheckForcedClose()
{
   // ポジションが開かれていて、保有期間が強制決済日数を超えた場合
   if (entry_time != 0 && (TimeCurrent() - entry_time) >= Forced_Close_Days * SECONDS_IN_A_DAY)
   {
      // すべてのオープンポジションをループ処理
      for (int i = PositionsTotal() - 1; i >= 0; i--)
      {
         if (m_position.SelectByIndex(i))
         {
            string symbol = m_position.Symbol();
            ulong  ticket = m_position.Ticket();
            
            // ポジションを決済しようと試みる
            if (trade.PositionClose(symbol))
            {
               // 強制決済のログ出力
               string message = "The position has been forcibly closed! Ticket: " + IntegerToString(ticket) + "\n" +
                                "It has been " + IntegerToString(Forced_Close_Days) + " days since the position was opened.";
               Print(message);
            }
            else
            {
               // ポジションの決済に失敗、エラーコードを表示
               Print("Failed to close position, error code: ", GetLastError());
            }
         }
      }
      
      // ポジションステータスはリセットしない。手動で行う想定のため。
   }
}

// 通知スケジュール機構は削除しました
//+------------------------------------------------------------------+
//| EA初期化関数                                                     |
//+------------------------------------------------------------------+
int OnInit()
{
   // EA初期化時に口座残高を記録
   start_balance = AccountInfoDouble(ACCOUNT_BALANCE);
   
   // EA開始時刻を記録
   start_time = TimeCurrent();
   
   // エントリー時刻を初期化（ポジションなし）
   entry_time = 0;
   
   // 通知機能は削除しました
   
   
   Print("EA Initialized.");
   
   return(INIT_SUCCEEDED);
}
//+------------------------------------------------------------------+
//| 日付を取得する関数                                               |
//+------------------------------------------------------------------+
int GetDay(datetime current_time)
{
   // datetimeをMqlDateTime構造体に変換
   MqlDateTime time_struct;
   TimeToStruct(current_time, time_struct);

   // 日付を返す
   return time_struct.day;
}

//+------------------------------------------------------------------+
//| 日付変更を検出してストップロスを再計算する関数                     |
//+------------------------------------------------------------------+
void CheckAndRecalculateStopLoss()
{
   static int last_checked_day = GetDay(TimeCurrent()); // 最後に確認した日を保持する変数

   // 現在の日付を取得
   int current_day = GetDay(TimeCurrent());

   // 日付が変更されたかを確認
   if (current_day != last_checked_day)
   {
      // 日付が変更されたため、ストップロスを再計算
      RecalculateStopLoss();
      Print("Stop-loss recalculated for the new day.");

      // 最後に確認した日を更新
      last_checked_day = current_day;
   }
}

//+------------------------------------------------------------------+
//| EAティック処理関数                                               |
//+------------------------------------------------------------------+
void OnTick()
{
   // 初期待機時間が経過していない場合、処理をスキップ
   if (TimeCurrent() - start_time < INITIAL_WAIT_SECONDS)
   {
      Print("Waiting for initial period: ", (int)(TimeCurrent() - start_time), " seconds elapsed");
      return;
   }

   // 日付変更を確認してストップロスを再計算
   CheckAndRecalculateStopLoss();

   // 現在の口座残高を取得
   double current_balance = AccountInfoDouble(ACCOUNT_BALANCE);
   
   // ストップロスが発動したかを確認
   CheckStopLoss(current_balance);
   
   // 強制決済が必要かを確認
   CheckForcedClose();
   
   // 通知機能は削除しました
   
   // ポジションが開かれていない場合、新規注文を発注 
   if (!position_opened)
   {
      PlaceNewOrder();
   }
}
