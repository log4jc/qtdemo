import backtrader as bt

import ak_data_dao as akd
import mysql_config
from datetime import datetime, timedelta
import warnings
import operator

warnings.filterwarnings('ignore')


class IndustryRotationSmallCapStrategy(bt.Strategy):

    def __init__(self, start_date, end_date):
        # 1. 固定板块列表
        self.target_industries = [
            "光伏设备", "电池", "生物制品", "钢铁行业",
            "通信服务", "证券", "半导体", "造纸印刷",
            "游戏", "教育", "航天航空", "旅游酒店"
        ]

        # 回测时间范围
        self.start_date = start_date
        self.end_date = end_date

        # 指定价格序列
        self.data_close = self.datas[0].close
        # 初始化交易指令、买卖价格和手续费
        self.order = None
        self.buy_price = None
        self.buy_comm = None

        # 持股数映射
        self.holding_stocks = {}
        # 股票和行情映射
        self.stocks = {}
        for data in self.datas:
            self.stocks[data._name] = data

    def notify_order(self, order):
        pass

    def notify_trade(self, trade):
        pass

    def next(self):
        date = self.datetime.date()
        # todo是否是新月份的第一个交易日
        is_first_trade_day_of_month = self.is_first_trade_day_of_the_month(date)
        if is_first_trade_day_of_month:
            start_date, end_date = self.get_pre_month_first_date_and_last_date(date)
            top_3_industries = self.get_top3_industries(start_date, end_date)
            full_stocks = self.get_top_3_smallest_market_cap_stocks_per_industry(top_3_industries, start_date, end_date)
            self.rebalance(full_stocks)
        else:
            print(f"{date} is not the first trade day of the month. skip!!!")

    def start(self):
        pass

    def getQouteHis(self, stock_code, trade_date):
        return self.backTestQuote(stock_code)
        pass

    def getQoute(self, stock_code):
        return self.backTestQuote(stock_code)

    def backTestQuote(self, stock_code):
        return self.stocks.get(stock_code)

    def realtimeQuote(self, stock_code):
        # 实时行情需要转成pandas
        pass

    # 实际购买持仓
    def rebalance(self, full_stocks):
        current_date = self.datetime.date()
        last_trade_date = self.get_last_trade_date(current_date)
        holding = self.holding_stocks
        # 1. 获取当前持仓里面不在本次要买的股票列表中的股票，将其清仓
        need_sell_stocks = [stock_code for stock_code, value in holding.items() if stock_code not in full_stocks]
        for sell_stock in need_sell_stocks:
            stock_date = self.getQoute(sell_stock)
            self.sell(data=stock_date, size=holding[sell_stock])
            del holding[sell_stock]

        # 2. 将在的股票调仓到需要的金额
        # 计算分用于买每只股票的资金
        target_value_per_stock = self.broker.getvalue() / self.params.target_securities_count
        need_holding_stocks = [stock_code for stock_code, value in holding.items() if stock_code in full_stocks]
        # 计算持仓股票的市值，用于判断是需要减持，还是增持
        holding_stocks_market_value = {}
        for holding_stock in need_holding_stocks:
            stock_data = self.getQoute(holding[holding])
            stock_history = self.get_stock_history_by_stock_trade_date(holding_stock, last_trade_date)
            holding_stocks_market_value[holding_stock] = holding[holding_stock] * stock_history['close']
        # 开始进行调仓
        for stock, market_value in holding_stocks_market_value.items():
            stock_history = self.get_stock_history_by_stock_trade_date(stock, last_trade_date)
            if market_value < target_value_per_stock:
                # 如果市值小于目标市值，则买入
                stock_data = self.getQoute(stock)
                diff = ((target_value_per_stock - market_value)  / stock_history['close']) // 100 * 100 # //符号是地板除法（Floor Division），即结果总是向下取整到最接近的整数
                self.buy(data=stock_data, size=diff)
                holding[stock] += diff # 更新持仓数量
            elif market_value > target_value_per_stock:
                # 如果市值大于目标市值，则卖出
                stock_data = self.getQoute(stock)
                diff = ((market_value - target_value_per_stock) / stock_history['close']) // 100 * 100 # //符号是地板除法（Floor Division），即结果总是向下取整到最接近的整数
                self.sell(data=stock_data, size=diff)
                holding[stock] -= diff # 更新持仓数量
            elif market_value == target_value_per_stock:
                # 如果市值等于目标市值，则不处理
                pass

        # 3. 买入不在的股票
        need_increase_position = [stock for stock in full_stocks if stock not in holding]
        for stock in need_increase_position:
            stock_history = self.get_stock_history_by_stock_trade_date(stock, last_trade_date)
            stock_data = self.getQoute(stock)
            diff = int(target_value_per_stock / stock_history['close'])
            self.buy(data=stock_data, size=diff)
            holding[stock] = diff

    # 获取收益率排名前三的板块
    def get_top3_industries(self, start_date, end_date):
        industry_yield_rate_map = {}
        for industry in self.target_industries:
            pass
            # 获取上一月的第一天行情，和最后一天的行情
            with akd.AkshareDataDAO(mysql_config.local_mysql_config, self.start_date.strftime('%Y%m%d'),
                                    self.end_date.strftime('%Y%m%d')) as dataToDB:
                try:
                    industries = dataToDB.get_industry_hist(industry, start_date, end_date)
                    # 总收益率 = (期末收盘价 / 期初收盘价) - 1
                    industry_yield_rate_map[industry] = (industries[-1].close / industries[0].close) - 1
                except Exception as e:
                    print(f"An error occurred during operations: {e}")

        sorted_items = sorted(industry_yield_rate_map.items(), key=operator.itemgetter(1), reverse=True)
        # 2. 取出排序后的前三个
        top_3_items = sorted_items[:3]
        return [item[0] for item in top_3_items]  # 只提取板块名称

    # 获取前一个月的开始和结束日期
    def get_pre_month_first_date_and_last_date(self, date):
        if isinstance(date, datetime):
            date = date.date()

        # Get the first day of the current month
        first_day_of_current_month = date.replace(day=1)

        # Subtract one day to get the last day of the previous month
        last_day_of_previous_month = first_day_of_current_month - timedelta(days=1)

        # Get the first day of the previous month
        first_day_of_previous_month = last_day_of_previous_month.replace(day=1)

        # Convert back to datetime at 00:00:00 if needed
        start_date = datetime.combine(first_day_of_previous_month, datetime.min.time())
        end_date = datetime.combine(last_day_of_previous_month, datetime.min.time())

        return start_date, end_date

    # 判断是否是当月的第一个交易日
    def is_first_trade_day_of_the_month(self, date):
        if isinstance(date, datetime):
            date = date.date()
        first_day_of_current_month = date.replace(day=1)
        with akd.AkshareDataDAO(mysql_config.local_mysql_config, self.start_date.strftime('%Y%m%d'),
                                self.end_date.strftime('%Y%m%d')) as dataToDB:
            try:
                # 获取当月第一天到当前交易的数据
                trade_date_list = dataToDB.get_trade_list_hist(first_day_of_current_month, date)
                # 取第一个交易日，就是当月的第一个交易日
                first_trade_day = trade_date_list[0]
                return datetime.strptime(first_trade_day, '%Y-%m-%d') == date
            except Exception as e:
                print(f"An error occurred during operations: {e}")

        return False

    # 根据板块名称获取板块内的 最小流通市值的3只股票
    def get_top_3_smallest_market_cap_stocks_per_industry(self, industries, start_date, end_date):
        top_3_smallest_market_cap_stocks_per_industry = []
        for index, industry in enumerate(industries):
            with akd.AkshareDataDAO(mysql_config.local_mysql_config, self.start_date.strftime('%Y%m%d'),
                                    self.end_date.strftime('%Y%m%d')) as dataToDB:
                try:
                    # 去交易表中取小于等于end_date最大的交易日期，即为上个交易月的最后一个交易日
                    trade_date_list = dataToDB.get_trade_list_hist(end_date)
                    # 取板块对应的成分股并且交易日期上个交易月的最后一个交易日的行情数据，取流通市值最小的3只股票, 第一个板块代表涨幅最高的，则多取一只股票
                    last_trading_day = trade_date_list[-1]
                    stocks = dataToDB.get_stock_history_per_industry(industry, last_trading_day, start_date, end_date)
                    if index == 0:
                        top_3_smallest_market_cap_stocks_per_industry.append(stocks[:4])
                    else:
                        top_3_smallest_market_cap_stocks_per_industry.append(stocks[:3])

                except Exception as e:
                    print(f"An error occurred during operations: {e}")

        return top_3_smallest_market_cap_stocks_per_industry

    # 获取在date之前的最后一个交易日
    def get_last_trade_date(self, date):
        with akd.AkshareDataDAO(mysql_config.local_mysql_config, self.start_date.strftime('%Y%m%d'),
                                self.end_date.strftime('%Y%m%d')) as dataToDB:
            try:
                # 去交易表中取小于等于end_date最大的交易日期，即为上个交易月的最后一个交易日
                trade_date_list = dataToDB.get_trade_list_hist(date)
                # 取板块对应的成分股并且交易日期上个交易月的最后一个交易日的行情数据，取流通市值最小的3只股票, 第一个板块代表涨幅最高的，则多取一只股票
                return trade_date_list[-1]
            except Exception as e:
                print(f"An error occurred during operations: {e}")
            return None

    def get_stock_history_by_stock_trade_date(self, stock_code, trade_date):
        with akd.AkshareDataDAO(mysql_config.local_mysql_config, self.start_date.strftime('%Y%m%d'),
                                self.end_date.strftime('%Y%m%d')) as dataToDB:
            try:
                stock_history_list = dataToDB.get_stock_history(stock_code, trade_date)
                if stock_history_list:
                    return stock_history_list[0]
            except Exception as e:
                print(f"An error occurred during operations: {e}")
            return None


def run_strategy():
    start_date = datetime(2025, 1, 1)
    end_date = datetime(2025, 3, 31)
    cerebro = bt.Cerebro()

    # 添加初始现金
    cerebro.broker.setcash(100000.0)

    # 设置佣金
    cerebro.broker.setcommission(commission=0.002)  # 万2

    # 添加策略
    cerebro.addstrategy(IndustryRotationSmallCapStrategy, start_date, end_date)

    # 加载基准数据 (例如 上证指数) 用于对比
    # benchmark_df = ak.stock_zh_a_daily(symbol="sz000001", start_date=start_date, end_date=end_date)
    # benchmark_df['openinterest'] = 0
    # benchmark_df.index = pd.to_datetime(benchmark_df.index)
    # benchmark_data = bt.feeds.PandasData(
    #     dataname=benchmark_df,
    #     name='Benchmark'
    # )
    # cerebro.adddata(benchmark_data, name='Benchmark')
    stock_history_map = {}
    with akd.AkshareDataDAO(mysql_config.local_mysql_config, start_date.strftime('%Y%m%d'),
                            end_date.strftime('%Y%m%d')) as dataToDB:
        try:
            stock_history_map = dataToDB.get_stock_history_df(start_date.strftime('%Y-%m-%d'),
                                                           end_date.strftime('%Y-%m-%d'))
        except Exception as e:
            print(f"An error occurred during operations: {e}")

    for symbol, df in stock_history_map.items():
        if not df.empty:  # 确保 DataFrame 不为空
            data_feed = bt.feeds.PandasData(
                dataname=df,
                name=symbol,
                fromdate=start_date,
                todate=end_date,
                # 根据需要添加其他参数，如 column_mapping
            )
            cerebro.adddata(data_feed)

    print('Starting Portfolio Value: %.2f' % cerebro.broker.getvalue())

    # 运行回测
    strat_run = cerebro.run()

    print('Final Portfolio Value: %.2f' % cerebro.broker.getvalue())

    # 添加绘图观察
    cerebro.plot(iplot=False, style='candlestick')


if __name__ == '__main__':
    run_strategy()