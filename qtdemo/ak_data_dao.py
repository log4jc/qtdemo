import mysql_config
import pandas as pd
import akshare as ak
import pymysql
import os
import time
from datetime import datetime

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


class AkshareDataDAO:
    def __init__(self, config, start_date, end_date):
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

    @staticmethod
    def is_exclude(stock_code):
        if stock_code.startswith('9'):
            return True
        else:
            return False

    @staticmethod
    def prefix(stock_code):
        """根据股票代码格式化为akshare所需的带交易所前缀的代码"""
        code_str = str(stock_code)
        if code_str.startswith('6'):
            return f"sh{code_str}"
        elif code_str.startswith('0') or code_str.startswith('3'):
            return f"sz{code_str}"
        else:
            return code_str  # 默认情况，可能需要根据实际情况调整

    # 获取风险警示股票
    def stock_zh_a_st_em(self):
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
            lambda cursor: cursor.execute("select distinct industry from stock_board_industry_hist_em where date >= %s and date <= %s", (self.transforDate(self.start_date,'%Y%m%d','%Y-%m-%d'), self.transforDate(self.end_date, '%Y%m%d','%Y-%m-%d')))
        )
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

    def get_industry_hist(self, industry, start_date, end_date):
        industries = []
        industry_hist_sources = self.query_in_transaction(
            lambda cursor: cursor.execute(
                "select industry,date,open,close,highest,lowest,volume,price_change_range,price_change_value,value,amplitude,turnover_rate from stock_board_industry_hist_em where industry = %s and date >= %s and date <= %s order by date asc",(industry, self.transforDate(start_date, '%Y%m%d', '%Y-%m-%d'), self.transforDate(end_date, '%Y%m%d', '%Y-%m-%d')))
        )
        for industry_hist_source in industry_hist_sources:
            industry_data = {}
            industry_data['industry'] = industry_hist_source[0]
            industry_data['date'] = industry_hist_source[1]
            industry_data['open'] = industry_hist_source[2]
            industry_data['close'] = industry_hist_source[3]
            industry_data['highest'] = industry_hist_source[4]
            industry_data['lowest'] = industry_hist_source[5]
            industry_data['volume'] = industry_hist_source[6]
            industry_data['price_change_range'] = industry_hist_source[7]
            industry_data['price_change_value'] = industry_hist_source[8]
            industry_data['value'] = industry_hist_source[9]
            industry_data['amplitude'] = industry_hist_source[10]
            industry_data['turnover_rate'] = industry_hist_source[11]
            industries.append(industry_data)
        return industries

    # 新浪-交易日历
    def tool_trade_date_hist_sina(self):
        def handler(cursor):
            tool_trade_date_hist_sina_df = ak.tool_trade_date_hist_sina()
            if tool_trade_date_hist_sina_df.empty:
                return
            sql_insert_one = "insert into tool_trade_date_hist_sina(trade_date) values(%s);"
            for index, row in tool_trade_date_hist_sina_df.iterrows():
                trade_date = row['trade_date']
                data = (trade_date)
                cursor.execute(sql_insert_one, data)

        self.extract_in_transaction(handler)

    def get_trade_list_hist(self, date):
        trade_date_source = self.query_in_transaction(
            lambda cursor: cursor.execute(
                "select trade_date from tool_trade_date_hist_sina where trade_date <= %s order by trade_date asc ",(self.transforDate(date, '%Y%m%d', '%Y-%m-%d')))
        )
        return [trade_date[0] for trade_date in trade_date_source]

    # 新浪-历史行情数据
    def stock_zh_a_daily(self, adjust):
        stock_list = self.query_in_transaction(
            lambda cursor: cursor.execute(
                "select distinct a.stock_code from stock_board_industry_cons_em a where a.stock_code not in (select distinct stock from stock_zh_a_daily where date >= %s and date <= %s)", (self.transforDate(self.start_date,'%Y%m%d','%Y-%m-%d'), self.transforDate(self.end_date, '%Y%m%d','%Y-%m-%d')))
        )
        stock_list_str = [item[0] for item in stock_list]
        for stock_code in stock_list_str:
            if self.is_exclude(stock_code):
                continue
            else:
                def handler(cursor):
                    stock_zh_a_daily_qfq_df = ak.stock_zh_a_daily(symbol=self.prefix(stock_code),
                                                                  start_date=self.start_date, end_date=self.end_date,
                                                                  adjust=adjust)
                    sql_insert_one = """insert into stock_zh_a_daily(stock, adjust, date, open, close, high, low,
                                                                     volume, amount, outstanding_share, turnover)
                                        values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s);"""
                    for index, row in stock_zh_a_daily_qfq_df.iterrows():
                        date = row['date']
                        open = row['open']
                        close = row['close']
                        high = row['high']
                        low = row['low']
                        volume = row['volume']
                        amount = row['amount']
                        outstanding_share = row['outstanding_share']
                        turnover = row['turnover']
                        data = (stock_code, adjust, date, open, close, high, low, volume, amount, outstanding_share,
                                turnover)
                        cursor.execute(sql_insert_one, data)

                self.extract_in_transaction(handler)
                time.sleep(5)

    def get_stock_history_per_industry(self, industry, trading_day, start_date, end_date):
        stock_history_sources = self.query_in_transaction(
            lambda cursor: cursor.execute("select date,open,close,high,low,volume, close * outstanding_share from stock_zh_a_daily where date >= %s and date <= %s and stock in (select stock_code from stock_board_industry_cons_em where industry = %s) and stock not in (select stock_code from stock_zh_a_st_em) and date = %s order by date asc",(self.transforDate(start_date,'%Y%m%d','%Y-%m-%d'), self.transforDate(end_date, '%Y%m%d','%Y-%m-%d'), industry, trading_day))
        )
        return self.parseStockHistory(stock_history_sources)

    def get_stock_history(self, stock, trade_date):
        stock_history_sources = self.query_in_transaction(
            lambda cursor: cursor.execute(
                "select date,open,close,high,low,volume, close * outstanding_share from stock_zh_a_daily where stock = %s and stock in (select stock_code from stock_board_industry_cons_em where industry = %s) and stock not in (select stock_code from stock_zh_a_st_em) and date = %s order by date asc",
                (stock, trade_date))
        )
        return self.parseStockHistory(stock_history_sources)

    def parseStockHistory(self, stock_history_sources):
        stock_his_data = []
        for stock_history_source in stock_history_sources:
            stock_data = {}
            stock_data['date'] = stock_history_source[0]
            stock_data['open'] = stock_history_source[1]
            stock_data['close'] = stock_history_source[2]
            stock_data['high'] = stock_history_source[3]
            stock_data['low'] = stock_history_source[4]
            stock_data['volume'] = stock_history_source[5]
            stock_data['mcc'] = stock_history_source[6]
            stock_his_data.append(stock_data)
        return stock_his_data

    def get_stock_history_df(self, start_date, end_date):
        stock_list = self.query_in_transaction(
            lambda cursor: cursor.execute("select distinct stock from stock_zh_a_daily"))
        stock_list_str = [item[0] for item in stock_list]
        stock_history_map = {}
        for stock_code in stock_list_str:
            param = (start_date, end_date, stock_code)
            stock_history_list = self.query_in_transaction(
                lambda cursor: cursor.execute("select date,open,close,high,low,volume from stock_zh_a_daily where date >= %s and date <= %s and stock = %s order by date asc ", param)
            )
            stock_history_lists = []
            for row in stock_history_list:
                date = row[0]
                open = row[1]
                close = row[2]
                high = row[3]
                low = row[4]
                volume = row[5]
                stock_history_lists.append((date, open, close, high, low, volume))
            if len(stock_history_lists) > 0:
                stock_history_map[stock_code] = self.toDataFrame(stock_history_lists,
                                                                 ['date', 'open', 'close', 'high', 'low', 'volume'])

        return self.full_date(self.get_trade_date(start_date, end_date), stock_history_map)

    def get_trade_date(self, start_date, end_date):
        trade_date = self.query_in_transaction(
            lambda cursor: cursor.execute(
                "select trade_date from tool_trade_date_hist_sina where trade_date >= %s and trade_date <= %s order by trade_date asc ",
                (start_date, end_date))
        )
        return [item[0] for item in trade_date]

    def full_date(self, trade_dates, stock_history_map):
        aligned_dataframes = {}
        for symbol, df in stock_history_map.items():
            # 2. 重新索引，确保日期范围完整
            df_aligned = df.reindex(trade_dates)

            # 3. 填充缺失值 (例如，用前一天的收盘价填充，或者用特定值表示停牌)
            #    - 'close' 通常用 ffill，但 'volume' 应该填 0 或 NaN
            #    - 'open', 'high', 'low' 在停牌日的处理需要谨慎，有时也用 ffill 或特殊逻辑
            df_aligned['close'] = df_aligned['close'].fillna(method='ffill')
            df_aligned['open'] = df_aligned['open'].fillna(df_aligned['close'])  # 或其他逻辑
            df_aligned['high'] = df_aligned['high'].fillna(df_aligned['close'])
            df_aligned['low'] = df_aligned['low'].fillna(df_aligned['close'])
            df_aligned['volume'] = df_aligned['volume'].fillna(0)  # 成交量通常填 0
            # 删除开始和结束时可能存在的、仍为 NaN 的行（如果数据真的不存在）
            # df_aligned.dropna(how='all', subset=['close'], inplace=True)

            # --- 关键修复：确保索引是 DatetimeIndex ---
            # 有时 reindex 可能保留原索引类型，显式转换确保是 DatetimeIndex
            if not isinstance(df_aligned.index, pd.DatetimeIndex):
                df_aligned.index = pd.to_datetime(df_aligned.index)

            aligned_dataframes[symbol] = df_aligned
        return aligned_dataframes

    def toDataFrame(self, datas, header):
        df = pd.DataFrame(datas, columns=header)
        # 确保日期列为 datetime 类型，并设置为索引
        df['date'] = pd.to_datetime(df['date'])
        df.set_index('date', inplace=True)
        # 确保数值列为 float 类型
        df[['open', 'high', 'low', 'close', 'volume']] = df[['open', 'high', 'low', 'close', 'volume']].astype(float)
        return df

    def transforDate(self, dateStr, fromFormat, toFormat):
        return datetime.strptime(dateStr, fromFormat).strftime(toFormat)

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

if __name__ == '__main__':
    # 配置参数
    start_date = "20241230"
    end_date = "20241231"
    with AkshareDataDAO(mysql_config.local_mysql_config, start_date, end_date) as dataToDB:
        try:
            # pass
            # 获取风险警示股票
            # dataToDB.stock_zh_a_st_em()
            # 获取板块成分股
            # dataToDB.stock_board_industry_cons_em()
            # 板块日频(板块历史涨跌幅)
            dataToDB.stock_board_industry_hist_em("日k", "")
            # 新浪-交易日历
            # dataToDB.tool_trade_date_hist_sina()
            # 新浪-历史行情数据
            # dataToDB.stock_zh_a_daily("qfq")
        except Exception as e:
            print(f"An error occurred during operations: {e}")
            # 连接仍会在 with 语句结束时关闭
