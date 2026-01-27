import backtrader as bt
import akshare as ak
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import warnings
import os

warnings.filterwarnings('ignore')


class MonthlyRotationStrategy(bt.Strategy):
    """
    用于单个月份回测的策略
    """
    params = (
        ('target_securities_count', 9),  # 目标持有9只股票
        ('printlog', True),
    )

    def log(self, txt, dt=None, doprint=False):
        ''' Logging function for this strategy'''
        if self.params.printlog or doprint:
            dt = dt or self.datas[0].datetime.date(0)
            print(f'  {dt.isoformat()}: {txt}')

    def __init__(self):
        # 初始化订单状态
        self.order = None
        self.buying_prices = {}  # 记录买入价格，可用于后续分析

    def notify_order(self, order):
        if order.status in [order.Submitted, order.Accepted]:
            return

        if order.status in [order.Completed]:
            if order.isbuy():
                self.log(
                    f'BUY EXECUTED: Price: {order.executed.price:.2f}, Size: {order.executed.size}, Cost: {order.executed.value:.2f}')
                self.buying_prices[self.getdataname(order.data)] = order.executed.price
            elif order.issell():
                self.log(
                    f'SELL EXECUTED: Price: {order.executed.price:.2f}, Size: {order.executed.size}, Cost: {order.executed.value:.2f}')
        elif order.status in [order.Canceled, order.Margin, order.Rejected]:
            self.log('Order Canceled/Margin/Rejected')

        self.order = None

    def notify_trade(self, trade):
        if trade.isclosed:
            self.log(f'OPERATION PROFIT, GROSS {trade.pnl:.2f}, NET {trade.pnlcomm:.2f}')

    def next(self):
        # 在月份的第一个交易日执行建仓
        if len(self) == 1:  # 第一个数据点，意味着是这个月的第一个交易日
            self.log('--- Executing initial allocation for the month ---')
            self.rebalance()

    def rebalance(self):
        """
        在月份开始时执行建仓逻辑
        """
        target_value_per_stock = self.broker.getvalue() / self.params.target_securities_count

        for i, data in enumerate(self.datas):
            current_price = data.close[0]
            if current_price == 0:
                self.log(f'Price is zero for {self.getdataname(data)}, skipping.', doprint=True)
                continue

            target_size = int(target_value_per_stock / current_price)
            current_pos_size = self.getposition(data).size

            size_diff = target_size - current_pos_size

            if size_diff > 0:
                self.buy(data=data, size=size_diff)
            elif size_diff < 0:
                self.sell(data=data, size=abs(size_diff))

    def stop(self):
        """
        月末清理持仓
        """
        for data in self.datas:
            pos = self.getposition(data)
            if pos.size != 0:
                self.sell(data=data, size=pos.size)
                self.log(f'Closed position for {self.getdataname(data)} at end of period')


def get_first_trading_day_of_month(year, month, cache_dict):
    """获取指定年月的第一个交易日"""
    cache_key = f"{year}-{month:02d}"
    if cache_key in cache_dict:
        return cache_dict[cache_key]

    if month == 12:
        next_month_start = datetime(year + 1, 1, 1)
    else:
        next_month_start = datetime(year, month + 1, 1)

    first_of_month = datetime(year, month, 1)

    # 获取从当月第一天到下月第一天的数据，找到第一个交易日
    temp_data = ak.stock_zh_index_daily_em(symbol="000001", start_date=first_of_month.strftime('%Y%m%d'),
                                           end_date=next_month_start.strftime('%Y%m%d'))
    if not temp_data.empty:
        trading_dates = pd.to_datetime(temp_data.index).date
        first_td = sorted(trading_dates)[0]
        cache_dict[cache_key] = first_td
        return first_td
    else:
        # Fallback, should rarely happen
        fallback_date = first_of_month.date()
        cache_dict[cache_key] = fallback_date
        return fallback_date


def run_multi_period_backtest(start_date_str, end_date_str, target_industries, initial_cash=100000.0):
    """
    执行多周期回测的主函数
    """
    start_date = datetime.strptime(start_date_str, '%Y%m%d').date()
    end_date = datetime.strptime(end_date_str, '%Y%m%d').date()

    # 缓存交易日历以提高效率
    trading_calendar_cache = {}

    # 获取回测期间的所有月份
    current_date = start_date.replace(day=1)
    months_to_process = []
    while current_date.date() <= end_date:
        if start_date <= current_date.date().replace(day=1) <= end_date:
            months_to_process.append((current_date.year, current_date.month))
        current_date += timedelta(days=32)  # Add more than a month
        current_date = current_date.replace(day=1)

    print(f"Processing {len(months_to_process)} months from {months_to_process[0]} to {months_to_process[-1]}.")

    # 初始现金和总价值跟踪
    total_value_history = [(start_date, initial_cash)]
    current_cash = initial_cash
    current_holdings = {}  # {code: {'size': int, 'avg_price': float}}

    for i, (year, month) in enumerate(months_to_process):
        print(f"\n--- Processing Month: {year}-{month:02d} ---")

        # 1. 获取上个月的收益，选出前2个板块
        if month == 1:
            prev_month_start = datetime(year - 1, 12, 1)
            prev_month_end = datetime(year - 1, 12, 31)
        else:
            prev_month_start = datetime(year, month - 1, 1)
            prev_month_end = datetime(year, month - 1, 31)  # Use 31st, will be handled by data source

        industry_returns = {}
        for industry in target_industries:
            try:
                hist_df = ak.stock_board_industry_hist_em(
                    symbol=industry,
                    start_date=prev_month_start.strftime('%Y%m%d'),
                    end_date=prev_month_end.strftime('%Y%m%d'),
                    period='日k',
                    adjust=''
                )
                if not hist_df.empty and len(hist_df) >= 2:
                    start_price = hist_df.iloc[0]['收盘']
                    end_price = hist_df.iloc[-1]['收盘']
                    if start_price != 0:
                        ret = (end_price - start_price) / start_price
                        industry_returns[industry] = ret
                    else:
                        print(f"    Warning: Start price is zero for {industry}, skipping.")
                else:
                    print(f"    Warning: Not enough data for {industry} in the period.")
            except Exception as e:
                print(f"    Error calculating return for {industry}: {e}")

        top_2_industries = sorted(industry_returns.items(), key=lambda x: x[1], reverse=True)[:2]
        print(f"    Top 2 industries: {[f'{ind[0]} ({ind[1]:.2%})' for ind in top_2_industries]}")

        # 2. 获取选中板块的成分股，排除ST和9开头股票，计算上月末市值，选出最小的3只
        selected_stocks = []
        for industry, _ in top_2_industries:
            try:
                cons_df = ak.stock_board_industry_cons_em(symbol=industry)

                # 2.1. 获取ST股票列表
                st_df = ak.stock_zh_a_st_em()
                st_list = set(st_df['代码'].tolist())

                # 2.2. 过滤成分股
                filtered_cons_df = cons_df[
                    (cons_df['代码'].isin(st_list)) &
                (cons_df['代码'].astype(str).str.startswith('9'))
                ]

                if filtered_cons_df.empty:
                    print(f"    No non-ST, non-9xxx stocks found in {industry}. Skipping.")
                    continue

                # 2.3. 获取上月末的市值数据
                last_trading_day_of_prev_month = get_first_trading_day_of_month(prev_month_start.year,
                                                                                prev_month_start.month,
                                                                                trading_calendar_cache)
                # We need the last actual trading day, not just the first of the month.
                # Let's refetch the range and find the max date
                temp_idx_df = ak.stock_zh_index_daily_em(symbol="000001",
                                                         start_date=prev_month_start.strftime('%Y%m%d'),
                                                         end_date=prev_month_end.strftime('%Y%m%d'))
                if not temp_idx_df.empty:
                    actual_last_day = pd.to_datetime(temp_idx_df.index).max().date()
                else:
                    actual_last_day = prev_month_end.date()  # fallback

                market_caps = []
                for _, row in filtered_cons_df.iterrows():
                    code = row['代码']
                    name = row['名称']
                    symbol = f"sh{code}" if code.startswith('6') else f"sz{code}"

                    try:
                        # Get daily data for the specific day to get outstanding share and close price
                        stock_df = ak.stock_zh_a_daily(symbol=symbol, start_date=actual_last_day.strftime('%Y%m%d'),
                                                       end_date=actual_last_day.strftime('%Y%m%d'), adjust="")
                        if not stock_df.empty:
                            latest_row = stock_df.iloc[0]  # Should only have one row
                            outstanding_share = latest_row.get('outstanding_share',
                                                               0)  # Handle potential missing column
                            close_price = latest_row.get('close', 0)

                            # Some data sources might use different names
                            if outstanding_share == 0:
                                outstanding_share = latest_row.get('流通股本', 0)
                            if close_price == 0:
                                close_price = latest_row.get('收盘', 0)

                            if outstanding_share > 0 and close_price > 0:
                                market_cap = outstanding_share * close_price
                                market_caps.append({'code': code, 'name': name, 'market_cap': market_cap})
                    except Exception as e:
                        print(f"      Error fetching data for {code} on {actual_last_day} for market cap: {e}")

                # 2.4. Sort by market cap and select top 3 smallest
                sorted_by_mc = sorted(market_caps, key=lambda x: x['market_cap'])
                top_3_smallest_mc = sorted_by_mc[:3]

                print(f"      Selected 3 smallest MC stocks from {industry}: {[s['code'] for s in top_3_smallest_mc]}")
                for stock_info in top_3_smallest_mc:
                    selected_stocks.append(stock_info['code'])

            except Exception as e:
                print(f"    Error processing stocks in {industry}: {e}")

        print(f"    Final selected stocks for {year}-{month:02d}: {selected_stocks}")

        if not selected_stocks:
            print("    No stocks selected for this month. Carrying cash forward.")
            # Append the end-of-month date and current value to history
            month_end_date = get_first_trading_day_of_month(year, month, trading_calendar_cache)
            # Get the actual last trading day of the month
            temp_idx_df = ak.stock_zh_index_daily_em(symbol="000001",
                                                     start_date=datetime(year, month, 1).strftime('%Y%m%d'),
                                                     end_date=datetime(year, month, 31).strftime('%Y%m%d'))
            if not temp_idx_df.empty:
                actual_month_end = pd.to_datetime(temp_idx_df.index).max().date()
            else:
                actual_month_end = datetime(year, month, 28).date()  # Fallback
            total_value_history.append((actual_month_end, current_cash))
            continue  # Move to next month

        # 3. 为选中的股票创建当月的回测
        # 3.1. 确定当月的交易日期范围
        current_month_start_date = get_first_trading_day_of_month(year, month, trading_calendar_cache)
        temp_idx_df = ak.stock_zh_index_daily_em(symbol="000001",
                                                 start_date=datetime(year, month, 1).strftime('%Y%m%d'),
                                                 end_date=datetime(year, month, 31).strftime('%Y%m%d'))
        if not temp_idx_df.empty:
            actual_month_end_date = pd.to_datetime(temp_idx_df.index).max().date()
        else:
            actual_month_end_date = datetime(year, month, 28).date()  # Fallback

        print(f"    Running backtest for selected stocks from {current_month_start_date} to {actual_month_end_date}")

        # 3.2. 创建新的 cerebro 实例
        cerebro = bt.Cerebro(stdstats=False)
        cerebro.broker.setcash(current_cash)
        cerebro.broker.setcommission(commission=0.001)  # 万1
        cerebro.addstrategy(MonthlyRotationStrategy)

        # 3.3. 为选中的股票加载当月数据并添加到 cerebro
        for code in selected_stocks:
            symbol = f"sh{code}" if code.startswith('6') else f"sz{code}"
            try:
                stock_df = ak.stock_zh_a_daily(symbol=symbol,
                                               start_date=current_month_start_date.strftime('%Y%m%d'),
                                               end_date=actual_month_end_date.strftime('%Y%m%d'),
                                               adjust="qfq")  # Use qfq for consistent prices
                if not stock_df.empty:
                    stock_df['openinterest'] = 0
                    stock_df.index = pd.to_datetime(stock_df.index)

                    # Ensure required columns exist
                    required_cols = ['open', 'high', 'low', 'close', 'volume', 'openinterest']
                    for col in required_cols:
                        if col not in stock_df.columns:
                            stock_df[col] = 0  # Fill with default if missing

                    data_feed = bt.feeds.PandasData(
                        dataname=stock_df,
                        name=code
                    )
                    cerebro.adddata(data_feed, name=code)
                    print(f"      Added data for {code}")
                else:
                    print(f"      Warning: No data found for {code} in the specified period.")
            except Exception as e:
                print(f"      Error loading data for {code} ({symbol}): {e}")

        # 3.4. 运行当月回测
        results = cerebro.run()
        strat = results[0]

        # 3.5. 获取月末的账户价值
        final_value = cerebro.broker.getvalue()
        current_cash = final_value  # Update cash for next period
        print(f"    End of month portfolio value: {final_value:.2f}")

        # 3.6. 记录月末的价值到历史记录
        total_value_history.append((actual_month_end_date, final_value))

    # Convert history to DataFrame for easier analysis
    history_df = pd.DataFrame(total_value_history, columns=['Date', 'Value'])
    history_df.set_index('Date', inplace=True)
    return history_df