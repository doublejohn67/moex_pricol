import pandas as pd
import numpy as np
import datetime as dt
from datetime import datetime as d
from moexalgo import session, Ticker, Market, CandlePeriod, futures
import os
import certifi
import keyring
import logging
import requests
from questdb.ingress import Sender, TimestampNanos, IngressError


def round_month_to_quarter(month_num):
    quarter_months = [3, 6, 9, 12] 
    
    for quarter_month in quarter_months:
        if month_num <= quarter_month:
            return quarter_month


def get_strategy_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(f"{name}")
    if not logger.handlers:
        os.makedirs("LOGS", exist_ok=True)
        file_handler = logging.FileHandler(
            f"LOGS/{name}.log", 
            mode="w"
        )
        file_handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
        logger.setLevel(logging.DEBUG)
        logger.addHandler(file_handler)
        logger.addHandler(stream_handler)
        logger.propagate = False
    return logger


class MicexUpdater:
    IMOEX_INITIAL_VALUE = 100
    IMOEX_INITIAL_CAP = 240287712872.71
    IMOEX_ADJ_COEF = 1.356753
    RTSI_INITIAL_VALUE = 100
    RTSI_INITIAL_CAP = 12666080264.00
    RTSI_ADJ_COEF = 2.252953
    COMPOSITION_LINK = 'https://fs.moex.com/files/15237'

    FUT_MONTH_MAP = {
        1: 'F', 2: 'G', 3: 'H', 4: 'J', 
        5: 'K', 6: 'M', 7: 'N', 8: 'Q', 
        9: 'U', 10: 'V', 11: 'X', 12: 'Z'
    }
    FUT_CODE_MAP = {
        'IMOEX2': 'MX',
        'RTSI': 'RI'
    }
    FUT_LOT_MAP = {
        'IMOEX2' : 100,
        'RTSI' : 100
    }
    8
    def __init__(self, index='IMOEX', code=None, verbose = True):
        if index == 'IMOEX':
            index = 'IMOEX2'
        now = d.now()
        month = now.month
        year = str(now.year)[-1]
        self.verbose = verbose
        session.TOKEN = os.getenv('token', None)
        self.db_config = {
            "DB_HOST": os.getenv("DB_HOST", "127.0.0.1"),
            "DB_PORT": int(os.getenv("DB_PORT", "8812")),
            "DB_NAME": os.getenv("DB_NAME", "qdb"),
            "DB_USER": os.getenv("DB_USER", "admin"),
            "DB_PASSWORD": os.getenv("DB_PASSWORD", "quest"),
            "QDB_CLIENT_CONF": os.getenv("QDB_CLIENT_CONF", "http::addr=questdb:9001;username=admin;password=quest;")
        }
        self.dataframe = None
        self.logger = get_strategy_logger('DivisorParser')
        
        if code is None:
            if index not in self.FUT_CODE_MAP:
                raise ValueError(f"Unknown index: {index}")
              
            self.code = self.FUT_CODE_MAP[index] + self.FUT_MONTH_MAP[round_month_to_quarter(month)] + year
        else:
            self.code = code

        self.index = index
        self.result = None
        self.dataframe = None
        self.rate = 17.5
        self.rates = None
        self.multipliers = None
        self.composition = None
        self.fut_exp_date = None
        self.IndexDF = None
        self.FutDF = None
        self.FutLot = float(self.FUT_LOT_MAP[index])
        self.divisor = 0

    def _get_composition(self):
        xls = pd.ExcelFile(self.COMPOSITION_LINK)
        imoex_comp_dates = xls.sheet_names[1:]

        df = pd.read_excel(self.COMPOSITION_LINK, sheet_name=imoex_comp_dates[0], skiprows=3).dropna()
        self.composition = df[['Code', 'Number of issued shares', 'Free-float factor', 'Restricting coefficient']]
        logging.debug(f"Composition Uploaded for {imoex_comp_dates[0]}")
        return
    
    def _get_divisor(self):
        try:
            df = pd.read_csv('https://iss.moex.com/iss/history/engines/stock/markets/index/securities/IMOEX.csv?iss.only=history&iss.dp=comma&iss.df=%25Y-%25m-%25d&iss.tf=%25H%3A%25M%3A%25S&iss.dtf=%25Y.%25m.%25d%20%25H%3A%25M%3A%25S&from=2025-05-02&till=2025-06-02&limit=100&start=0&sort_order=&sort_order_desc=', encoding='ISO-8859-1', skiprows=2, sep=';')
            self.divisor = float(str(df['DIVISOR'].iloc[-1]).replace(",", "."))
        except:
            logging.error('Divisor Sourcing Error. Pasted Sep 25 Divisor')
            self.divisor = 2225231673,1150

    def _get_multipliers_imoex(self):
        eq = Market('EQ')
        names = eq.tickers()
        temp = names[['ticker', 'lotsize']]
        temp = temp.rename(columns={'ticker':'Code', 'lotsize':'Lot'})
        df = pd.merge(self.composition, temp, on='Code')

        df['LegVol_k'] = (
            df['Number of issued shares'].astype(float) 
            * df['Free-float factor'].astype(float) 
            * df['Restricting coefficient'].astype(float)
            * self.IMOEX_ADJ_COEF 
            * self.IMOEX_INITIAL_VALUE 
            / self.IMOEX_INITIAL_CAP
            / df['Lot']
        )
        df['Multipliers'] = df['Number of issued shares'].astype(float) * df['Free-float factor'].astype(float) * df['Restricting coefficient'].astype(float) / self.divisor / df['Lot'].astype(float)
        df.to_csv('test.csv', index=False)
        self.multipliers = df
        logging.debug("Multipliers Updated")
        return

    def getdf(self):
        try:
            self._get_divisor()            
            self._get_composition()
            self._get_multipliers_imoex()
            result_df = self.multipliers.copy()
            
            result_df['Calculation_Date'] = d.now().date()
            result_df['Basket key'] = self.index

            display_columns = [
                'Code', 'Lot', 'Number of issued shares', 
                'Free-float factor', 'Restricting coefficient',
                'Multipliers', 'LegVol_k'
            ]
            
            self.dataframe = result_df

            return 
            
        except Exception as e:
            logging.error(f"Ошибка при создании DataFrame: {str(e)}")
            
            return 

a = MicexUpdater(verbose= True)
a.getdf()
print(a.dataframe)