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
    RTSI_ADJ_COEF = 2.252953
    DIVIDENDS_LINK = '/Users/Mac/moex/Dividends_Wide.csv'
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

        self.start = start
        self.end = end
        self.index = index
        self.result = None
        self.dividends = None
        self.dividend = 0
        self.rate = 21.0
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
            # Fetch data from MOEX ISS API
            response = requests.get(url)
            response.raise_for_status()
            data = response.json()
            for item in data['description']['data']:
                if item[0] == 'LSTTRADE':
                    self.fut_exp_date = pd.to_datetime(item[2])
                    return
        except:
            logging.error(f'Could not source expiration ddate for contract {self.code}')

        
    def _get_composition(self):
        xls = pd.ExcelFile(self.COMPOSITION_LINK)
        imoex_comp_dates = xls.sheet_names[1:]

        df = pd.read_excel(self.COMPOSITION_LINK, sheet_name=imoex_comp_dates[0], skiprows=3).dropna()
        self.composition = df[['Code', 'Number of issued shares', 'Free-float factor', 'Restricting coefficient']]
        logging.debug(f"Composition Uploaded for {imoex_comp_dates[0]}")
        return

    def _get_multipliers_imoex(self):
        eq = Market('EQ')
        names = eq.tickers()
        temp = names[['ticker', 'lotsize']]
        temp = temp.rename(columns={'ticker':'Code', 'lotsize':'Lot'})
        df = pd.merge(self.composition, temp, on='Code')
        print(df)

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
    
    def _get_multipliers_rtsi(self):
        eq = Market('EQ')
        names = eq.tickers()
        temp = names[['ticker', 'lotsize']]
        temp = temp.rename(columns={'ticker':'Code', 'lotsize':'Lot'})
        df = pd.merge(self.composition, temp, on='Code')
        df['Multipliers'] = (
            df['Number of issued shares'] 
            * df['Free-float factor'] 
            * df['Restricting coefficient'] 
            * self.RTSI_ADJ_COEF 
            * self.RTSI_INITIAL_VALUE 
            / self.RTSI_INITIAL_CAP
            / df['Lot']
        )
        self.multipliers = df
        logging.debug("Multipliers Updated")
        return
    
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
        """Returns sum of discounted dividends of the index stocks discounted to the date in RUB"""
        try:
            self.dividends = pd.read_csv(self.DIVIDENDS_LINK)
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
            print(dividends)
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
        print(df)
        return
    
    def create_futures_report(self, output_path="futures_report.pdf"):
        df = self.result
        try:
            logging.info(f"Creating futures report with {len(df)} data points")
            
            # Convert date if not already datetime
            if not pd.api.types.is_datetime64_any_dtype(df['Time']):
                df['Time'] = pd.to_datetime(df['Time'])
            
            # Create PDF
            with PdfPages(output_path) as pdf:
                plt.figure(figsize=(11, 8.5))  # Letter size
                
                # Page 1: Spread vs Time
                plt.subplot(2, 1, 1)
                plt.plot(df['Time'], df['Spread'], 'b-', label='Spread')
                plt.title(f'{self.code} Spread Over Time')
                plt.ylabel('Spread (%)')
                plt.grid(True)
                plt.legend()
                
                # Page 2: Index and Futures vs Time
                plt.subplot(2, 1, 2)
                plt.plot(df['Time'], df[self.index], 'g-', label=f'{self.index} Index')
                plt.plot(df['Time'], df[self.code], 'r-', label=f'{self.code} Future')
                plt.title('Index and Futures Prices Over Range')
                plt.ylabel('Price')
                plt.xlabel('Date')
                plt.grid(True)
                plt.legend()
                
                pdf.savefig()  # Saves the current figure
                plt.close()
                
                # Page 3: Statistics
                fig, ax = plt.subplots(figsize=(11, 8.5))
                ax.axis('off')  # Turn off axis
                
                # Calculate statistics
                stats = {
                    "Date Range": f"{df['Time'].min().strftime('%Y-%m-%d')} to {df['Time'].max().strftime('%Y-%m-%d')}",
                    "Spot Index": {
                        "Mean": f"{df[self.index].mean():.2f}",
                        "Std Dev": f"{df[self.index].std():.2f}",
                        "Min": f"{df[self.index].min():.2f}",
                        "Max": f"{df[self.index].max():.2f}"
                    },
                    "Futures": {
                        "Mean": f"{df[self.code].mean():.2f}",
                        "Std Dev": f"{df[self.code].std():.2f}",
                        "Min": f"{df[self.code].min():.2f}",
                        "Max": f"{df[self.code].max():.2f}", 
                        "Days to Exp": f"{self.left}",
                        "RUSFAR": f"{self.rate}",
                        "Dividend, RUB": f"{self.dividend_tax_adj}",
                        "Dividend, %": f"{round(self.result['Yield'].mean() * 100 /365 * self.left, 2)}",
                        "Dividend Annualised, %": f"{round(self.result['Yield'].mean() * 100, 2)}"
                    },
                    "Spread": {
                        "Mean (%)": f"{df['Spread'].mean():.2f}",
                        "Median (%)": f"{df['Spread'].median():.2f}",
                        "Std Dev (%)": f"{df['Spread'].std():.2f}",
                        "Min (%)": f"{df['Spread'].min():.2f}",
                        "Max (%)": f"{df['Spread'].max():.2f}",
                        "Current (%)": f"{df['Spread'].iloc[-1]:.2f}"
                    },
                    "Correlation": {
                        "Spot-Futures": f"{df[self.index].corr(df[self.code]):.4f}",
                        "Spot-Spread": f"{df[self.index].corr(df['Spread']):.4f}"
                    }
                }
                
                # Format statistics as text
                stats_text = "FUTURES MARKET REPORT\n\n"
                stats_text += f"Generated on: {d.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n"
                
                for category, values in stats.items():
                    stats_text += f"{category}:\n"
                    if isinstance(values, dict):
                        for k, v in values.items():
                            stats_text += f"  {k}: {v}\n"
                    else:
                        stats_text += f"  {values}\n"
                    stats_text += "\n"
                
                # Add statistics text to page
                plt.text(0.05, 0.95, stats_text, fontfamily='monospace', 
                        verticalalignment='top', fontsize=10)
                
                pdf.savefig()
                plt.close()

                # Page 4: Dividends (split left/right)
                if self.dividends is not None and len(self.dividends) > 0:
                    fig = plt.figure(figsize=(11, 8.5))
                    
                    # Left half - Dividend details
                    ax1 = fig.add_axes([0.05, 0.1, 0.45, 0.8])  # [left, bottom, width, height]
                    ax1.axis('off')
                    
                    # Format left side table
                    left_text = "DIVIDEND DETAILS\n\n"
                    left_text += self.dividends.to_string(index=False)
                    ax1.text(0, 1, left_text, fontfamily='monospace', 
                            verticalalignment='top', fontsize=8)
                    
                    pdf.savefig()
                    plt.close()

                # Page 5
                if self.dividends is not None and len(self.dividends) > 0:
                    fig, ax = plt.subplots(figsize=(11, 8.5))
                    ax.axis('off')  # Turn off axis

                    # Calculate dividend stats
                    div_stats = {
                        "Total Dividends": f"{len(self.dividends)}",
                        "Total Amount": f"{self.dividends['Div'].sum():.2f}",
                        "Average Dividend": f"{self.dividends['Div'].mean():.2f}",
                        "Max Dividend": f"{self.dividends['Div'].max():.2f} ({self.dividends.loc[self.dividends['Div'].idxmax(), 'Code']})",
                        "Min Dividend": f"{self.dividends['Div'].min():.2f} ({self.dividends.loc[self.dividends['Div'].idxmin(), 'Code']})",
                        "By Ticker": "\n".join([f"  {k}: {v:.2f}" for k,v in self.dividends.groupby('Code')['Div'].sum().items()])
                    }
                    
                    # Format statistics as text
                    stats_text = "DIVIDEND STATISTICS\n\n"
                    stats_text += f"Generated on: {d.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n"
                    
                    for category, values in div_stats.items():
                        stats_text += f"{category}:\n"
                        if isinstance(values, dict):
                            for k, v in values.items():
                                stats_text += f"  {k}: {v}\n"
                        else:
                            stats_text += f"  {values}\n"
                        stats_text += "\n"
                    
                    # Add statistics text to page
                    plt.text(0.05, 0.95, stats_text, fontfamily='monospace', 
                            verticalalignment='top', fontsize=10)
                    
                    pdf.savefig()
                    plt.close()
                
            logging.info(f"Successfully saved report to {output_path}")
            
        except Exception as e:
            logging.error(f"Failed to create report: {str(e)}", exc_info=True)
            raise

    def main(self):
        self._get_fut_exp()
        self._get_divisor()
        self._get_composition()
        if self.index == 'IMOEX2':
            self._get_multipliers_imoex()
        elif self.index == 'RTSI':
            self._get_multipliers_rtsi()

        if self.start.date() == self.end.date():
            string_date = self.start.strftime('%Y-%m-%d')
            self._get_dividend(date=self.start.date())
            self._get_left_days(date=self.start.date())
            self._get_rate(start=self.start.date(), end=self.start.date())
            self._get_index_data(start=string_date, end=string_date)
            self._get_fut_data(start=string_date, end=string_date)
            self._calculate_spread()
            self.create_futures_report(output_path=f'{self.index}_Spread_as_for_{string_date}.pdf')

        else:
            dates = []
            current_date = self.start
            while current_date <= self.end:
                dates.append(current_date)
                current_date += dt.timedelta(days=1)
            
            dfs = []
            for i in dates:
                string_date = i.strftime('%Y-%m-%d')
                self._get_dividend(date=i.date())
                self._get_left_days(date=i.date())
                self._get_rate(start=i.date(), end=i.date())
                self._get_index_data(start=string_date, end=string_date)
                self._get_fut_data(start=string_date, end=string_date)
                self._calculate_spread()
                self.create_futures_report(output_path=f'{self.index}_Spread_as_for_{string_date}.pdf')







# Example usage
if __name__ == "__main__":

    mspr = MicexSpread(start=d(2025, 6, 3, 7, 0, 0), end=d(2025, 6, 3, 23, 50), index='IMOEX', code='MXU5')
    # Generate report
    mspr.main()
