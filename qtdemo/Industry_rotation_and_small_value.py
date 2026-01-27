import backtrader as bt
import akshare as ak
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import warnings

warnings.filterwarnings('ignore')


class IndustryRotationSmallCapStrategy(bt.Strategy):
    params = (
        ('target_securities_count', 9),  # 目标持有9只股票
        ('printlog', True),
    )

    def log(self, txt, dt=None, doprint=False):
        ''' Logging function for this strategy'''
        if self.params.printlog or doprint:
            dt = dt or self.datas[0].datetime.date(0)
            print(f'{dt.isoformat()}: {txt}')

    def __init__(self):
        # 1. 固定板块列表
        self.target_industries = [
            "光伏设备", "电池", "生物制品", "钢铁行业",
            "通信服务", "证券", "半导体", "造纸印刷",
            "游戏", "教育", "航天航空", "旅游酒店"
        ]

        # 回测时间范围
        self.start_date_str = '20250101'
        self.end_date_str = '20250331'
        self.start_date = datetime.strptime(self.start_date_str, '%Y%m%d').date()
        self.end_date = datetime.strptime(self.end_date_str, '%Y%m%d').date()

        # 用于跟踪是否在月初
        self.order = None
        self.last_rebalance_month = None

        # 投资池将在 start() 函数中加载
        self.investment_universe = set()
        self.st_list = set()

    def notify_order(self, order):
        if order.status in [order.Submitted, order.Accepted]:
            # Buy/Sell order submitted/accepted to/by broker - Nothing to do
            return

        # Check if an order has been completed
        # Attention: broker could reject order if not enough cash
        if order.status in [order.Completed]:
            if order.isbuy():
                self.log(
                    f'BUY EXECUTED: Price: {order.executed.price:.2f}, Size: {order.executed.size}, Cost: {order.executed.value:.2f}')
            elif order.issell():
                self.log(
                    f'SELL EXECUTED: Price: {order.executed.price:.2f}, Size: {order.executed.size}, Cost: {order.executed.value:.2f}')

        elif order.status in [order.Canceled, order.Margin, order.Rejected]:
            self.log('Order Canceled/Margin/Rejected')

        self.order = None

    def notify_trade(self, trade):
        if trade.isclosed:
            self.log(f'OPERATION PROFIT, GROSS {trade.pnl:.2f}, NET {trade.pnlcomm:.2f}')

    def prenext(self):
        """在所有数据准备好之前，调用 next"""
        self.next()

    def next(self):
        current_date = self.datas[0].datetime.date(0)
        current_month = current_date.month

        # 检查是否是新月份的第一个交易日
        if self.last_rebalance_month != current_month and current_date >= self.start_date:
            # 确保是回测区间内的月份
            rebalance_date = self.get_first_trading_day_of_month(current_date.year, current_month)

            # 如果当前日期是该月第一个交易日，则执行再平衡
            if current_date == rebalance_date:
                self.log(f'--- Rebalancing on {current_date} ---')
                self.rebalance()
                self.last_rebalance_month = current_month

    def get_first_trading_day_of_month(self, year, month):
        """获取指定年月的第一个交易日"""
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
            return sorted(trading_dates)[0]
        return first_of_month.date()  # Fallback

    def start(self):
        """在回测开始时执行一次，用于加载投资池数据"""
        self.log("Loading investment universe...")

        # 2.1 获取风险警示股票
        st_df = ak.stock_zh_a_st_em()
        self.st_list = set(st_df['代码'].tolist())

        # 2.3 获取所有目标板块的成分股
        all_stocks_in_target_industries = []
        for industry in self.target_industries:
            try:
                cons_df = ak.stock_board_industry_cons_em(symbol=industry)
                all_stocks_in_target_industries.extend(cons_df['代码'].tolist())
                self.log(f"Loaded {len(cons_df)} stocks from industry: {industry}")
            except Exception as e:
                self.log(f"Error loading industry {industry}: {e}")

        # 合并成分股并去重
        unique_codes = list(set(all_stocks_in_target_industries))

        # 过滤掉ST股票
        non_st_codes = [code for code in unique_codes if code not in self.st_list]
        # 再过滤掉9开头的股票
        filtered_codes = [code for code in non_st_codes if not code.startswith('9')]

        self.investment_universe.update(filtered_codes)
        self.log(
            f"Investment universe loaded. Total unique stocks (excluding ST and 9xxx): {len(self.investment_universe)}")

        # 为投资池中的所有股票加载数据
        datafeeds_to_add = []
        for code in self.investment_universe:
            symbol = self.format_stock_code(code)
            try:
                stock_df = ak.stock_zh_a_daily(symbol=symbol, start_date=self.start_date_str,
                                               end_date=self.end_date_str, adjust="hfq")
                if not stock_df.empty:
                    # backtrader 需要 'openinterest' 列
                    stock_df['openinterest'] = 0
                    # 确保索引是日期时间
                    stock_df.index = pd.to_datetime(stock_df.index)

                    # 创建 Data Feed
                    datafeed = bt.feeds.PandasData(
                        dataname=stock_df,
                        name=code  # 使用股票代码作为名称
                    )
                    datafeeds_to_add.append(datafeed)
                    self.log(f"Added data for {code}", doprint=False)
                else:
                    self.log(f"No data found for {code} ({symbol})")
            except Exception as e:
                self.log(f"Error loading data for {code} ({symbol}): {e}")

        # 将新数据添加到 cerebro 引擎
        # 注意：在实际运行 cerebro.run() 之前，这些数据必须被添加。
        # 我们在这里设置一个回调，在 run 之前执行。
        # 更好的方法是在 cerebro.run 之前直接添加它们。
        # 这里为了逻辑清晰，将添加数据的步骤放在了 strategy 外部。

    def rebalance(self):
        """
        执行再平衡逻辑
        """
        current_date = self.datas[0].datetime.date(0)

        # 3.1. 获取上个月的第一个和最后一个交易日
        if current_date.month == 1:
            prev_month_start = datetime(current_date.year - 1, 12, 1)
            prev_month_end = datetime(current_date.year - 1, 12, 31)
        else:
            prev_month_start = datetime(current_date.year, current_date.month - 1, 1)
            prev_month_end = datetime(current_date.year, current_date.month - 1, 28)  # 先设为28

        # 找到真实的上月首尾交易日
        temp_index_df = ak.stock_zh_index_daily_em(symbol="000001", start_date=prev_month_start.strftime('%Y%m%d'),
                                                   end_date=prev_month_end.strftime('%Y%m%d'))
        if temp_index_df.empty:
            # 如果没有指数数据，尝试扩展日期范围
            temp_index_df = ak.stock_zh_index_daily_em(symbol="000001",
                                                       start_date=(prev_month_start - timedelta(days=10)).strftime(
                                                           '%Y%m%d'),
                                                       end_date=(prev_month_end + timedelta(days=10)).strftime(
                                                           '%Y%m%d'))
        if not temp_index_df.empty:
            trading_days = pd.to_datetime(temp_index_df.index).to_pydatetime()
            # 找到上月的交易日
            relevant_days = [d for d in trading_days if prev_month_start <= d <= prev_month_end.replace(day=28)]
            if relevant_days:
                first_day = min(relevant_days).date()
                last_day = max(relevant_days).date()
            else:
                self.log("Could not determine previous month's trading days.")
                return
        else:
            self.log("Could not fetch index data to determine trading days.")
            return

        self.log(f"Calculating returns for period: {first_day} to {last_day}")

        # 3.2 & 3.3. 循环板块，计算上月收益率，排序取前3
        industry_returns = {}
        for industry in self.target_industries:
            try:
                hist_df = ak.stock_board_industry_hist_em(symbol=industry, start_date=first_day.strftime('%Y%m%d'),
                                                          end_date=last_day.strftime('%Y%m%d'), period='日k', adjust='')
                if not hist_df.empty and len(hist_df) >= 2:
                    start_price = hist_df.iloc[0]['最新价']
                    end_price = hist_df.iloc[-1]['最新价']
                    if start_price != 0:
                        ret = (end_price - start_price) / start_price
                        industry_returns[industry] = ret
                    else:
                        self.log(f"Start price is zero for {industry}, skipping.")
                else:
                    self.log(f"Not enough data for {industry} in the period.")
            except Exception as e:
                self.log(f"Error calculating return for {industry}: {e}")

        # 排序并获取前3个
        top_3_industries = sorted(industry_returns.items(), key=lambda x: x[1], reverse=True)[:3]
        self.log(f" : {[f'{ind[0]} ({ind[1]:.2%})' for ind in top_3_industries]}")

        # 3.4. 获取选中板块的成分股并过滤
        selected_stocks = []
        for industry, _ in top_3_industries:
            try:
                cons_df = ak.stock_board_industry_cons_em(symbol=industry)
                # 过滤掉ST股票
                non_st_filtered_cons_df = cons_df[cons_df['代码'].isin(self.st_list)]

                # 过滤掉9开头的股票
                final_filtered_cons_df = non_st_filtered_cons_df[non_st_filtered_cons_df['代码'].astype(
                    str).str.startswith('9')]

                # 如果过滤后没有股票，则跳过该板块
                if final_filtered_cons_df.empty:
                    self.log(f"No non-ST, non-9xxx stocks found in {industry}. Skipping this industry.")
                    continue

                # 3.5. 计算每个板块内股票的流通市值，取最小的3只
                market_caps = []
                for _, row in final_filtered_cons_df.iterrows():
                    code = row['代码']
                    name = row['名称']
                    # 为了计算市值，我们需要在 last_day 当天或之前的数据
                    symbol = self.format_stock_code(code)
                    try:
                        # 获取包含上月最后一天的近期数据
                        stock_df = ak.stock_zh_a_daily(symbol=symbol, start_date=first_day.strftime('%Y%m%d'),
                                                       end_date=self.end_date_str, adjust="hfq")
                        if not stock_df.empty:
                            # 找到最后一个可用日期的数据
                            relevant_data = stock_df[stock_df.index <= pd.Timestamp(last_day)]
                            if not relevant_data.empty:
                                latest_row = relevant_data.iloc[-1]
                                outstanding_share = latest_row['outstanding_share']
                                close_price = latest_row['close']
                                market_cap = outstanding_share * close_price
                                market_caps.append({'code': code, 'name': name, 'market_cap': market_cap})
                    except Exception as e:
                        self.log(f"Error fetching data for {code} to calculate market cap: {e}")

                # 按市值排序并取最小的3个
                sorted_by_mc = sorted(market_caps, key=lambda x: x['market_cap'])
                top_3_smallest_mc = sorted_by_mc[:3]

                for stock_info in top_3_smallest_mc:
                    selected_stocks.append(stock_info['code'])

                self.log(f"Selected 3 smallest MC stocks from {industry}: {[s['code'] for s in top_3_smallest_mc]}")

            except Exception as e:
                self.log(f"Error processing stocks in {industry}: {e}")

        self.log(f"Final selected 9 (or less) stocks: {selected_stocks}")

        # 3.6. 执行交易
        # 平仓不在列表中的股票
        current_positions = {d._name: self.getposition(d) for d in self.datas if self.getposition(d).size != 0}
        for name, pos in current_positions.items():
            if name not in selected_stocks:
                self.log(f"Selling {name} (not in target list)")
                self.sell(data=self.getdatabyname(name), size=pos.size)

        # 买入/调整仓位到目标股票
        if selected_stocks:
            target_value_per_stock = self.broker.getvalue() / self.params.target_securities_count

            for stock_code in selected_stocks:
                data_obj = self.getdatabyname(stock_code)
                if data_obj is None:
                    self.log(f"Data object for {stock_code} not found in datas. Skipping.", doprint=True)
                    continue

                current_pos_size = self.getposition(data_obj).size
                current_price = data_obj.close[0]

                if current_price == 0:
                    self.log(f"Current price is zero for {stock_code}, cannot trade.")
                    continue

                target_size = int(target_value_per_stock / current_price)

                size_diff = target_size - current_pos_size

                if size_diff > 0:
                    self.buy(data=data_obj, size=size_diff)
                elif size_diff < 0:
                    self.sell(data=data_obj, size=abs(size_diff))

    @staticmethod
    def format_stock_code(code):
        """根据股票代码格式化为akshare所需的带交易所前缀的代码"""
        code_str = str(code)
        if code_str.startswith('6'):
            return f"sh{code_str}"
        elif code_str.startswith('0') or code_str.startswith('3'):
            return f"sz{code_str}"
        else:
            return code_str  # 默认情况，可能需要根据实际情况调整


def run_strategy():
    cerebro = bt.Cerebro(stdstats=False)

    # 添加初始现金
    cerebro.broker.setcash(100000.0)

    # 设置佣金
    cerebro.broker.setcommission(commission=0.002)  # 万1

    # 添加策略
    cerebro.addstrategy(IndustryRotationSmallCapStrategy)

    # 加载基准数据 (例如 上证指数) 用于对比
    benchmark_df = ak.stock_zh_a_daily(symbol="sz000001", start_date='20250101', end_date='20250331')
    benchmark_df['openinterest'] = 0
    benchmark_df.index = pd.to_datetime(benchmark_df.index)
    benchmark_data = bt.feeds.PandasData(
        dataname=benchmark_df,
        name='Benchmark'
    )
    cerebro.adddata(benchmark_data, name='Benchmark')

    print('Starting Portfolio Value: %.2f' % cerebro.broker.getvalue())

    # 运行回测
    strat_run = cerebro.run()
    thestrat = strat_run[0]

    print('Final Portfolio Value: %.2f' % cerebro.broker.getvalue())

    # 添加绘图观察
    cerebro.plot(iplot=False, style='candlestick')


if __name__ == '__main__':
    run_strategy()