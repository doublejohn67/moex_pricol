import pandas as pd
import numpy as np
import datetime as dt
from datetime import datetime as d
from moexalgo import session, Ticker, Market, CandlePeriod, futures
import os
import certifi
import holidays
import keyring
import logging
import requests
from io import StringIO
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
import json


def round_month_to_quarter(month_num):
    quarter_months = [3, 6, 9, 12] 
    
    for quarter_month in quarter_months:
        if month_num <= quarter_month:
            return quarter_month

class divisorupdater:
    IMOEX_INITIAL_VALUE = 100
    IMOEX_INITIAL_CAP = 240287712872.71
    IMOEX_ADJ_COEF = 1.356753
    RTSI_INITIAL_VALUE = 100
    RTSI_INITIAL_CAP = 12666080264.00
    RTSI_ADJ_COEF = 2.252953
    COMPOSITION_LINK = 'https://fs.moex.com/files/15237'

    FUT_MONTH_MAP = {
        3: 'H', 6: 'M', 9: 'U', 12: 'Z'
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
    def __init__(self, start=d.now().date(), end=d.now().date(), index='IMOEX', code=None):
        if index == 'IMOEX':
            index = 'IMOEX2'
        now = d.now()
        month = now.month
        year = str(now.year)[-1]
        
        if code is None:
            if index not in self.FUT_CODE_MAP:
                raise ValueError(f"Unknown index: {index}")
                
            self.code = self.FUT_CODE_MAP[index] + self.FUT_MONTH_MAP[round_month_to_quarter(month)] + year
        else:
            self.code = code

        self.start = start
        self.end = end
        self.index = index
        self.result = None
        self.dividends = None
        self.dividend = 0
        self.rate = 17.5
        self.rates = None
        self.multipliers = None
        self.composition = None
        self.fut_exp_date = None
        self.IndexDF = None
        self.FutDF = None
        self.FutLot = float(self.FUT_LOT_MAP[index])
        self.divisor = 0


    def _get_divisor(self):
        try:
            df = pd.read_csv('https://iss.moex.com/iss/history/engines/stock/markets/index/securities/IMOEX.csv?iss.only=history&iss.dp=comma&iss.df=%25Y-%25m-%25d&iss.tf=%25H%3A%25M%3A%25S&iss.dtf=%25Y.%25m.%25d%20%25H%3A%25M%3A%25S&from=2025-05-02&till=2025-06-02&limit=100&start=0&sort_order=&sort_order_desc=', encoding='ISO-8859-1', skiprows=2, sep=';')
            self.divisor = float(str(df['DIVISOR'].iloc[-1]).replace(",", "."))
        except:
            logging.error('Divisor Sourcing Error. Pasted Sep 25 Divisor')
            self.divisor = 2225231673,1150

    def _get_fut_exp(self):
        try:
            url = f"https://iss.moex.com/iss/securities/{self.code}.json"
            response = requests.get(url)
            response.raise_for_status()
            data = response.json()
            for item in data['description']['data']:
                if item[0] == 'LSTTRADE':
                    self.fut_exp_date = pd.to_datetime(item[2])
                    return
        except:
            logging.error(f'Could not source expiration date for contract {self.code}')    

    def get_expiration_divisor_dataframe(self):
        try:
            current_date = d.now().date()
            
            self._get_divisor()
            
            self._get_fut_exp()
            
            data = {
                'ts': [current_date],
                'expiration_dt': [self.fut_exp_date.date() if self.fut_exp_date else None],
                'basket_key': [self.index],
                'divisor': [self.divisor]
            }
            
            result_df = pd.DataFrame(data)
            return result_df
            
        except Exception as e:
            logging.error(f"Ошибка при создании DataFrame: {str(e)}")

            return pd.DataFrame(columns=['ts', 'expiration_dt', 'basket_key', 'divisor'])
    def getcode(self):
        return self.code

updater = divisorupdater()
print(updater.get_expiration_divisor_dataframe())
    