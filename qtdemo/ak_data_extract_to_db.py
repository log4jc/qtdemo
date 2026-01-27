import mysql_config
import akshare as ak
import pymysql
import os
import time

target_industries = [
    "光伏设备", "电池", "生物制品", "钢铁行业",
    "通信服务", "证券", "半导体", "造纸印刷",
    "游戏", "教育", "航天航空", "旅游酒店"
]

os.environ['HTTP_PROXY'] = ''
os.environ['HTTPS_PROXY'] = ''
os.environ['http_proxy'] = ''
os.environ['https_proxy'] = ''
os.environ['NO_PROXY'] = '*'  # Added NO_PROXY to ensure no domain is proxied


class AkshareDataToDB:
    def __init__(self, config, start_date, end_date):
        self.connection = pymysql.connect(**config)
        self.config = config
        self.start_date = start_date
        self.end_date = end_date

    def __enter__(self):
        # with 语句进入时调用，返回 self 以便 as 绑定
        self.connection = pymysql.connect(**self.config)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        # with 语句退出时调用，无论是否发生异常
        if self.connection:
            self.connection.close()
            print("Database connection closed by context manager.")
        # 如果有异常，exc_type, exc_val, exc_tb 会包含异常信息
        # 返回 False 表示不抑制异常（让异常向上冒泡）
        return False

    def extract_in_transaction(self, handler):
        connection = self.connection
        cursor = connection.cursor()
        try:
            handler(cursor)
            connection.commit()
        except Exception as e:
            connection.rollback()
            print(f"rollback error: {e}")
        finally:
            cursor.close()

    def query_in_transaction(self, query):
        connection = self.connection
        cursor = connection.cursor()
        try:
            query(cursor)
            return cursor.fetchall()
        except Exception as e:
            print(f"query error", e)
            raise e
        finally:
            cursor.close()

    # 获取风险警示股票
    def extract_stock_zh_a_st_em_df(self):
        def handler(cursor):
            stock_zh_a_st_em_df = ak.stock_zh_a_st_em()
            if stock_zh_a_st_em_df.empty:
                return
            sql_insert_one = "insert into stock_zh_a_st_em(stock_code, stock_name) values(%s, %s);"
            for index, row in stock_zh_a_st_em_df.iterrows():
                stock_code = row['代码']
                stock_name = row['名称']
                data = (stock_code, stock_name)
                cursor.execute(sql_insert_one, data)

        self.extract_in_transaction(handler)

    # 获取板块成分股
    def stock_board_industry_cons_em(self):
        for industry in target_industries:
            def handler(cursor):
                stock_board_industry_cons_em_df = ak.stock_board_industry_cons_em(symbol=industry)
                sql_insert_one = "insert into stock_board_industry_cons_em(industry, stock_code, stock_name) values(%s, %s, %s);"
                for index, row in stock_board_industry_cons_em_df.iterrows():
                    stock_code = row['代码']
                    stock_name = row['名称']
                    data = (industry, stock_code, stock_name)
                    cursor.execute(sql_insert_one, data)

            self.extract_in_transaction(handler)

    # 板块日频(板块历史涨跌幅)
    def stock_board_industry_hist_em(self, period, adjust):
        exclude = self.query_in_transaction(
            lambda cursor: cursor.execute("select distinct industry from stock_board_industry_hist_em"))
        exclude_str = [item[0] for item in exclude]
        after_filter = [industries for industries in target_industries if industries not in exclude_str]
        for industry in after_filter:
            def handler(cursor):
                stock_board_industry_hist_em_df = ak.stock_board_industry_hist_em(symbol=industry,
                                                                                  start_date=self.start_date,
                                                                                  end_date=self.end_date,
                                                                                  period=period,
                                                                                  adjust=adjust)
                for index, row in stock_board_industry_hist_em_df.iterrows():
                    date = row['日期']
                    open = row['开盘']
                    close = row['收盘']
                    highest = row['最高']
                    lowest = row['最低']
                    price_change_range = row['涨跌幅']
                    price_change_value = row['涨跌额']
                    volume = row['成交量']
                    value = row['成交额']
                    amplitude = row['振幅']
                    turnover_rate = row['换手率']
                    data = (industry, date, open, close, highest, lowest, price_change_range, price_change_value,
                            volume, value, amplitude, turnover_rate)
                    cursor.execute(sql_insert_one, data)

            sql_insert_one = """insert into stock_board_industry_hist_em(industry, `date`, open, close, highest, lowest,
                                                                         price_change_range, price_change_value, volume,
                                                                         value, amplitude, turnover_rate)
                                values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s);"""
            self.extract_in_transaction(handler)
            time.sleep(10)

    def tool_trade_date_hist_sina(self):
        pass


# 获取所有A股实时行情 (注意：部分实时数据可能有延迟或限制)

# stock_zh_a_spot_em = ak.stock_zh_a_spot_em()
# stock_zh_a_spot_em.to_csv("/Users/Jason/Desktop/stock_zh_a_spot_em.csv", index=False)

# now = datetime.datetime.now()
# print(now)
# stock_bid_ask_em_df = ak.stock_bid_ask_em(symbol="000001")
# print(stock_bid_ask_em_df)

# 东财-获取风险警示
# stock_zh_a_st_em_df = ak.stock_zh_a_st_em()
# stock_zh_a_st_em_df.to_excel("/Users/Jason/Desktop/stock_zh_a_st_em_df.xlsx", index=False)

# 东财-行业板块
# stock_board_industry_name_em_df = ak.stock_board_industry_name_em()
# stock_board_industry_name_em_df.to_excel("/Users/Jason/Desktop/stock_board_industry_name_em_df.xlsx", index=False)

# 东财-板块日频
# stock_board_industry_hist_em_df = ak.stock_board_industry_hist_em(symbol="小金属", start_date="20211201", end_date="20240222", period="日k", adjust="")
# stock_board_industry_hist_em_df.to_excel("/Users/Jason/Desktop/stock_board_industry_hist_em_df.xlsx", index=False)

# 东财-板块成分股
# stock_board_industry_cons_em_df = ak.stock_board_industry_cons_em(symbol="小金属")
# stock_board_industry_cons_em_df.to_excel("/Users/Jason/Desktop/stock_board_industry_cons_em_df.xlsx", index=False)

# 东财-实时市值
# stock_individual_info_em_df = ak.stock_individual_info_em(symbol="000001")
# stock_individual_info_em_df.to_excel("/Users/Jason/Desktop/stock_individual_info_em_df.xlsx", index=False)

# 新浪-历史行情数据
# 取outstanding_share作为流动股本 * 收盘价close 作为流通市值用于代替总市值，取后复权
# stock_zh_a_daily_qfq_df = ak.stock_zh_a_daily(symbol="sz000001", start_date="20260123", end_date="20260126", adjust="qfq")
# stock_zh_a_daily_qfq_df.to_excel("/Users/Jason/Desktop/stock_zh_a_daily_qfq_df.xlsx", index=False)


# 新浪-交易日历
# tool_trade_date_hist_sina_df = ak.tool_trade_date_hist_sina()
# tool_trade_date_hist_sina_df.to_excel("/Users/Jason/Desktop/tool_trade_date_hist_sina_df.xlsx", index=False)

# ['SHSE.000910', 'SHSE.000909', 'SHSE.000911', 'SHSE.000912', 'SHSE.000913', 'SHSE.000914']

if __name__ == '__main__':
    # 配置参数
    start_date = "20250101"
    end_date = "20251231"
    with AkshareDataToDB(mysql_config.local_mysql_config, start_date, end_date) as dataToDB:
        try:
            # dataToDB.extract_stock_zh_a_st_em_df()
            # dataToDB.stock_board_industry_cons_em()
            dataToDB.stock_board_industry_hist_em("日k", "")
        except Exception as e:
            print(f"An error occurred during operations: {e}")
            # 连接仍会在 with 语句结束时关闭
