import backtrader as bt
import ak_data_dao as akd
import mysql_config
from datetime import datetime, timedelta
import warnings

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

    def notify_order(self, order):
        pass

    def notify_trade(self, trade):
        pass

    def next(self):
        date = self.datetime.date()
        print(date)
        pass

    def start(self):
        pass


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
    with akd.AkshareDataDAO(mysql_config.local_mysql_config, start_date.strftime('%Y%m%d'), end_date.strftime('%Y%m%d')) as dataToDB:
        try:
            stock_history_map = dataToDB.get_stock_history(start_date.strftime('%Y-%m-%d'), end_date.strftime('%Y-%m-%d'))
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
    # cerebro.plot(iplot=False, style='candlestick')


if __name__ == '__main__':
    run_strategy()