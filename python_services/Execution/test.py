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


os.environ["REQUESTS_CA_BUNDLE"] = certifi.where()
os.environ["SSL_CERT_FILE"] = certifi.where()

session.TOKEN = keyring.get_password("MOEX_ALGO", "MOEX_ALGO_API")

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('MICEX_SPREAD_BUILDER.log'),
        logging.StreamHandler()
    ]
)

class MicexSpread:
    IMOEX_INITIAL_VALUE = 100
    IMOEX_INITIAL_CAP = 240287712872.71
    IMOEX_ADJ_COEF = 1.356753
    RTSI_INITIAL_VALUE = 100
    RTSI_INITIAL_CAP = 12666080264.00
    RTSI_ADJ_COEF = 2.252953/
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

    def __init__(self, start=d.now().date(), end=d.now().date(), index='IMOEX', code=None):
        if index == 'IMOEX':
            index = 'IMOEX2'
        now = d.now()
        month = now.month
        year = str(now.year)[-1]
        
        if code is None:
            if index not in self.FUT_CODE_MAP:
                raise ValueError(f"Unknown index: {index}")
            if month not in self.FUT_MONTH_MAP:
                raise ValueError(f"Invalid month: {month}")
                
            self.code = self.FUT_CODE_MAP[index] + self.FUT_MONTH_MAP[month] + year
        else:
            self.code = code

        self.div_df = None
        self.multipliers_df = None
        self.divisor_df = None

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
    
    @staticmethod
    def next_business_day(date):
        next_day = date + dt.timedelta(days=1)
        while next_day.weekday() in [5, 6] or next_day in holidays.RU():
            next_day += dt.timedelta(days=1)
        return next_day.date()
    @staticmethod
    def prev_business_day(date):
        prev_day = date - dt.timedelta(days=1)
        while prev_day.weekday() in [5, 6] or prev_day in holidays.RU():
            prev_day -= dt.timedelta(days=1)
        return prev_day.date()

    def _get_db_dataframes(self):
        loader = MarketDataLoader()
        loader.connect()
        self.multipliers_df = loader.getdf('multipliers_data')
        self.div_df = loader.getdf('micex_div')
        self.divisor_df = loader.getdf('divisor_data')
        loader.disconnect()
        return 
    
    def _get_divisor(self):
        try:
            self.divisor = self.divisor_df['divisor'].iloc[-1]
        except:
            logging.error('Divisor Sourcing Error. Pasted Sep 25 Divisor')
            self.divisor = 2225231673,1150
    
    def _get_fut_exp(self):
        try:
            self.fut_exp_date = self.divisor_df['expiration_dt'].iloc[-1]
        except:
            logging.error(f'Could not source expiration ddate for contract {self.code}')

        
    # def _get_composition(self):
    #     xls = pd.ExcelFile(self.COMPOSITION_LINK)
    #     imoex_comp_dates = xls.sheet_names[1:]

    #     df = pd.read_excel(self.COMPOSITION_LINK, sheet_name=imoex_comp_dates[0], skiprows=3).dropna()
    #     self.composition = df[['Code', 'Number of issued shares', 'Free-float factor', 'Restricting coefficient']]
    #     logging.debug(f"Composition Uploaded for {imoex_comp_dates[0]}")
    #     return

    def _get_multipliers_imoex(self):
    #     eq = Market('EQ')
    #     names = eq.tickers()
    #     temp = names[['ticker', 'lotsize']]
    #     temp = temp.rename(columns={'ticker':'Code', 'lotsize':'Lot'})
    #     df = pd.merge(self.composition, temp, on='Code')
    #     print(df)

    #     df['LegVol_k'] = (
    #         df['Number of issued shares'].astype(float) 
    #         * df['Free-float factor'].astype(float) 
    #         * df['Restricting coefficient'].astype(float)
    #         * self.IMOEX_ADJ_COEF 
    #         * self.IMOEX_INITIAL_VALUE 
    #         / self.IMOEX_INITIAL_CAP
    #         / df['Lot']
    #     )
    #     df['Multipliers'] = df['Number of issued shares'].astype(float) * df['Free-float factor'].astype(float) * df['Restricting coefficient'].astype(float) / self.divisor / df['Lot'].astype(float)
    #     df.to_csv('test.csv', index=False)
        self.multipliers = self.multipliers_df
        logging.debug("Multipliers Updated")
        return
    
    # def _get_multipliers_rtsi(self):
    #     eq = Market('EQ')
    #     names = eq.tickers()
    #     temp = names[['ticker', 'lotsize']]
    #     temp = temp.rename(columns={'ticker':'Code', 'lotsize':'Lot'})
    #     df = pd.merge(self.composition, temp, on='Code')
    #     df['Multipliers'] = (
    #         df['Number of issued shares'] 
    #         * df['Free-float factor'] 
    #         * df['Restricting coefficient'] 
    #         * self.RTSI_ADJ_COEF 
    #         * self.RTSI_INITIAL_VALUE 
    #         / self.RTSI_INITIAL_CAP
    #         / df['Lot']
    #     )
    #     self.multipliers = df
    #     logging.debug("Multipliers Updated")
    #     return
    
    def _get_rate(self, start=d.now().date(), end=d.now().date()):

        item = 'RUSFAR'
        url = f'https://iss.moex.com/iss/history/engines/stock/markets/index/securities/{item}.csv?iss.only=history&iss.dp=dote&iss.df=%25Y-%25m-%25d&iss.tf=%25H%3A%25M%3A%25S&iss.dtf=%25Y.%25m.%25d%20%25H%3A%25M%3A%25S&from={start}&till={end}&limit=100&start=0&sort_order=&sort_order_desc='
        response = requests.get(url)
        if response.status_code == 200:
            try:
                csv_data = response.text
                lines = csv_data.split('\n')
            
                if lines[0].startswith('history'):
                    trimmed_csv_data = '\n'.join(lines[1:])
                else:
                    trimmed_csv_data = csv_data
                
                df = pd.read_csv(StringIO(trimmed_csv_data), delimiter=';')
                self.rate = float(df['CLOSE'].iat[-1])
                rusfar_date = df['TRADEDATE'].iat[-1]
                logging.debug(f"RUSFAR updated for {rusfar_date} @ {self.rate}")
                
            except:
                self.rate = 21.0
                logging.warning(f"RUSFAR not updated! Set to {self.rate}")
        else:
            self.rate = 21.0
            logging.warning(f"RUSFAR not updated! Set to {self.rate}")
    
    def _get_dividend(self, date):
        # """Returns sum of discounted dividends of the index stocks discounted to the date in RUB""" 
        try:
        #     query = 'SELECT * FROM micex_div ORDER BY ts DESC'
        #     url_buy = f"http://45.89.189.210:9001/exec?query={urllib.parse.quote(query)}"
        #     data_buy = requests.get(url_buy).json()
        #     columns_buy = [col["name"] for col in data_buy["columns"]]
        #     rows_buy = data_buy["dataset"]
        #     df_buys = pd.DataFrame(rows_buy, columns=columns_buy)
        #     self.dividends = df_buys
            self.dividents = self.div_df
            dividends = self.dividends[self.dividends['Code'].isin(self.multipliers['Code'])].dropna().reset_index(drop=True)
            dividends = dividends.merge(self.multipliers, on='Code')
            
            if dividends.empty:
                logging.warning("No dividend records found after filtering")
                return 0
            
            dividends['Date'] = pd.to_datetime(dividends['Date'])
            dividends = dividends[dividends['Date'].dt.date >= date]
            dividends = dividends[dividends['Date'].dt.date <= self.fut_exp_date]
            
            logging.info(f"Found {len(dividends)} dividends in date range {date} to {self.fut_exp_date}")
            
            dividends['Days'] = ((dividends['Date'].dt.date + dt.timedelta(days=15)) - date) / dt.timedelta(days=1)
            dividends['DivTaxA'] = (
                dividends['Div'] * 0.87 * 
                np.exp(-self.rate/100 * (dividends['Days']/365))
            )
            dividends['DivYield'] = dividends['DivTaxA'] * dividends['Lot'] * dividends['Multipliers']
            
        
            self.dividend = dividends['DivYield'].sum()
            self.dividend_tax_adj = dividends['DivTaxA'].sum()
            self.dividends = dividends.reset_index(drop=True)
            logging.info(f"Total discounted dividends: {self.dividend:.2f} RUB")
            
            return
            
        except Exception as e:
            logging.error(f"Error in get_dividend: {str(e)}", exc_info=True)
            raise

    def _get_index_data(self, start, end):
        index = Ticker(self.index)
        df = index.candles(start=start, end=end, period='1min')
        df = df[['begin', 'close']]
        self.IndexDF = df.rename(columns={'begin':'Time', 'close':self.index})
        return

    def _get_fut_data(self, start, end):
        fut = Ticker(self.code)
        df = fut.candles(start=start, end=end, period='1min')
        df = df[['begin', 'close']]
        self.FutDF = df.rename(columns={'begin':'Time', 'close':self.code})
        return
    
    def _get_left_days(self, date: d.date):
        self.left = int((self.next_business_day(self.fut_exp_date) - date)/dt.timedelta(days=1))
        return

    def _calculate_spread(self):
        df = pd.merge_asof(self.FutDF, self.IndexDF, on='Time')
        df[self.index] = self.FutLot * df[self.index]
        df['Yield'] = self.dividends['DivYield'].apply(lambda x: np.log(float(x) * 100 / ( df[self.index].astype(float)) + 1) / self.left * 365).sum() 
        df['Spread'] = ((df[self.code].astype(float) / df[self.index].astype(float) - 1) + ((-self.rate/100 + df['Yield'])/365*self.left)) * 100
        self.result = df
        return