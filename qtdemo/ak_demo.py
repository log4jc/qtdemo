import datetime
import akshare as ak


# 获取所有A股实时行情 (注意：部分实时数据可能有延迟或限制)

# stock_zh_a_spot_em = ak.stock_zh_a_spot_em()
# stock_zh_a_spot_em.to_csv("/Users/Jason/Desktop/stock_zh_a_spot_em.csv", index=False)

# now = datetime.datetime.now()
# print(now)
# stock_bid_ask_em_df = ak.stock_bid_ask_em(symbol="000001")
# print(stock_bid_ask_em_df)

#东财-获取风险警示
# stock_zh_a_st_em_df = ak.stock_zh_a_st_em()
# stock_zh_a_st_em_df.to_excel("/Users/Jason/Desktop/stock_zh_a_st_em_df.xlsx", index=False)

#东财-行业板块
# stock_board_industry_name_em_df = ak.stock_board_industry_name_em()
# stock_board_industry_name_em_df.to_excel("/Users/Jason/Desktop/stock_board_industry_name_em_df.xlsx", index=False)

#东财-板块日频
# stock_board_industry_hist_em_df = ak.stock_board_industry_hist_em(symbol="小金属", start_date="20211201", end_date="20240222", period="日k", adjust="")
# stock_board_industry_hist_em_df.to_excel("/Users/Jason/Desktop/stock_board_industry_hist_em_df.xlsx", index=False)

#东财-板块成分股
# stock_board_industry_cons_em_df = ak.stock_board_industry_cons_em(symbol="小金属")
# stock_board_industry_cons_em_df.to_excel("/Users/Jason/Desktop/stock_board_industry_cons_em_df.xlsx", index=False)

#东财-实时市值
# stock_individual_info_em_df = ak.stock_individual_info_em(symbol="000001")
# stock_individual_info_em_df.to_excel("/Users/Jason/Desktop/stock_individual_info_em_df.xlsx", index=False)

#新浪-历史行情数据
#取outstanding_share作为流动股本 * 收盘价close 作为流通市值用于代替总市值，取后复权
# stock_zh_a_daily_qfq_df = ak.stock_zh_a_daily(symbol="sz000001", start_date="20250101", end_date="20250330", adjust="hfq")
# stock_zh_a_daily_qfq_df.to_excel("/Users/Jason/Desktop/stock_zh_a_daily_qfq_df.xlsx", index=False)


#新浪-交易日历
# tool_trade_date_hist_sina_df = ak.tool_trade_date_hist_sina()
# tool_trade_date_hist_sina_df.to_excel("/Users/Jason/Desktop/tool_trade_date_hist_sina_df.xlsx", index=False)

# ['SHSE.000910', 'SHSE.000909', 'SHSE.000911', 'SHSE.000912', 'SHSE.000913', 'SHSE.000914']