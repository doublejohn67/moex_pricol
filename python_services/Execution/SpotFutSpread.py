import pandas as pd
import numpy as np
import datetime as dt
from datetime import datetime as d
from python_services.Execution.DividendParser import single_upd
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
import time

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

class SSFUT:

    def __init__(self, start=d.now().date(), end=d.now().date(), spot='SBER', fut=None):
        now = d.now()
        month = now.month
        year = str(now.year)[-1]
        
        if spot is None or fut is None:
            raise ValueError(f"Unknown spot or fut: {spot} | {fut}")

        self.start = start
        self.end = end
        self.spot = spot.upper()
        self.fut = fut.upper()
        self.result = None
        self.dividends = None
        self.dividend = 0
        self.rate = 21.0
        self.rates = None
        self.fut_exp_date = None
        self.SpotDF = None
        self.FutDF = None
        self.FutLot = 1
    
    @staticmethod
    def next_business_day(date, time=False):
        next_day = date + dt.timedelta(days=1)
        while next_day.weekday() in [5, 6] or next_day in holidays.RU():
            next_day += dt.timedelta(days=1)
        return next_day.date() if not time else next_day
    @staticmethod
    def prev_business_day(date):
        prev_day = date - dt.timedelta(days=1)
        while prev_day.weekday() in [5, 6] or prev_day in holidays.RU():
            prev_day -= dt.timedelta(days=1)
        return prev_day.date()
    
    def _get_fut_static(self):
        try:
            url = f"https://iss.moex.com/iss/securities/{self.fut}.json"
            # Fetch data from MOEX ISS API
            response = requests.get(url)
            response.raise_for_status()
            data = response.json()
            for item in data['description']['data']:
                if item[0] == 'LSTTRADE':
                    self.fut_exp_date = pd.to_datetime(item[2])
                if item[0] == 'LOTSIZE':
                    self.FutLot = float(item[2])
            return

        except:
            logging.error(f'Could not source expiration ddate for contract {self.code}')
    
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
                self.rate = 20.0
                logging.warning(f"RUSFAR not updated! Set to {self.rate}")
        else:
            self.rate = 20.0
            logging.warning(f"RUSFAR not updated! Set to {self.rate}")
    
    def _get_dividend(self, date):
        """Returns sum of discounted dividends of the index stocks discounted to the date in RUB"""
        try:
            self.dividends = single_upd(name=self.spot, link=None)
            dividends = self.dividends[self.dividends['Code'] == self.spot.upper()].dropna().reset_index(drop=True)
            
            if dividends.empty:
                logging.warning("No dividend records found after filtering")
                return 0
            
            dividends['Date'] = pd.to_datetime(dividends['Date'])
            dividends = dividends[dividends['Date'].dt.date >= date]
            dividends = dividends[dividends['Date'].dt.date <= self.fut_exp_date.date()]
            
            logging.info(f"Found {len(dividends)} dividends in date range {date} to {self.fut_exp_date}")
            
            dividends['Days'] = ((dividends['Date'].dt.date + dt.timedelta(days=15)) - date) / dt.timedelta(days=1)
            dividends['DivTaxA'] = (
                dividends['Div'] * 0.87 * 
                np.exp(-self.rate/100 * (dividends['Days']/365))
            )

            self.dividend = dividends['DivTaxA'].sum()
            self.dividends = dividends.reset_index(drop=True)
            print(dividends)
            logging.info(f"Total discounted dividends: {self.dividend:.2f} RUB")
            
            return
            
        except Exception as e:
            logging.error(f"Error in get_dividend: {str(e)}", exc_info=True)
            raise

    def _get_spot_data(self, start, end):
        index = Ticker(self.spot)
        df = index.candles(start=start, end=end, period='1min')
        df = df[['begin', 'close']]
        self.SpotDF = df.rename(columns={'begin':'Time', 'close':self.spot})
        return

    def _get_fut_data(self, start, end):
        fut = Ticker(self.fut)
        df = fut.candles(start=start, end=end, period='1min')
        df = df[['begin', 'close']]
        self.FutDF = df.rename(columns={'begin':'Time', 'close':self.fut})
        return
    
    def _get_left_days(self, date: d.date):
        self.left = int((self.next_business_day(self.fut_exp_date) - date)/dt.timedelta(days=1))
        return

    def _calculate_spread(self):
        df = pd.merge_asof(self.FutDF, self.SpotDF, on='Time')
        df[f'{self.spot}_div_adj'] = (df[self.spot] - self.dividend)
        df[self.fut] /= self.FutLot
        df['Spread'] = (np.log(df[self.fut] / df[f'{self.spot}_div_adj']) / self.left * 365 * 100).round(2)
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
                plt.title(f'{self.spot} Spread Over Time')
                plt.ylabel('Spread (%)')
                plt.grid(True)
                plt.legend()
                
                # Page 2: Index and Futures vs Time
                plt.subplot(2, 1, 2)
                plt.plot(df['Time'], df[self.spot], 'g-', label=f'{self.spot} Spot')
                plt.plot(df['Time'], df[self.fut], 'r-', label=f'{self.fut} Future')
                plt.title('Spot and Futures Prices Over Range')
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
                    f"Spot {self.spot}": {
                        "Mean": f"{df[self.spot].mean():.2f}",
                        "Std Dev": f"{df[self.spot].std():.2f}",
                        "Min": f"{df[self.spot].min():.2f}",
                        "Max": f"{df[self.spot].max():.2f}"
                    },
                    "Futures": {
                        "Mean": f"{df[self.fut].mean():.2f}",
                        "Std Dev": f"{df[self.fut].std():.2f}",
                        "Min": f"{df[self.fut].min():.2f}",
                        "Max": f"{df[self.fut].max():.2f}", 
                        "Days to Exp": f"{self.left}",
                        "RUSFAR": f"{self.rate}",
                        "Dividend, RUB": f"{self.dividend}",
                        "Dividend, %": f"{round(self.dividend / self.result[self.spot].iloc[-1] * 100 /365 * self.left, 2)}",
                        "Dividend Annualised, %": f"{round(self.dividend / self.result[self.spot].iloc[-1] * 100, 2)}"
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
                        "Spot-Futures": f"{df[self.spot].corr(df[self.fut]):.4f}",
                        "Spot-Spread": f"{df[self.spot].corr(df['Spread']):.4f}"
                    }
                }
                
                # Format statistics as text
                stats_text = "SPOT-FUTURE MARKET REPORT\n\n"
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
                if self.dividends is not None and len(self.dividends) > 1:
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
        self._get_fut_static()

        if self.start.date() == self.end.date():
            string_date = self.start.strftime('%Y-%m-%d')
            self._get_dividend(date=self.start.date())
            self._get_left_days(date=self.start.date())
            self._get_rate(start=self.start.date(), end=self.start.date())
            self._get_spot_data(start=string_date, end=string_date)
            self._get_fut_data(start=string_date, end=string_date)
            self._calculate_spread()
            self.create_futures_report(output_path=f'{self.fut}_Spread_as_for_{string_date}.pdf')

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

def is_working_day(date):
    # Create a Russian holidays object
    ru_holidays = holidays.Russia()
    
    # Check if the date is a weekday and not a holiday
    return date.weekday() < 5 and date not in ru_holidays

if __name__ == "__main__":
    while True:
        date = d.today()
        if is_working_day(date):
            mspr = SSFUT(start=d.combine(date, dt.time(7, 0, 0)), end=d.combine(date, dt.time(23, 50, 0)), spot='SBER', fut='SRU5')
            # Generate report
            mspr.main()
            target = SSFUT.next_business_day(date, time=True)
            wait = (target - date).days * 24 * 60 * 60 + (target - date).seconds
            if wait > 0:
                time.sleep(wait)
            else:
                print("Target date is in the past.")
        else:
            print(f"Today ({date}) is not a working day.")
        
        target = SSFUT.next_business_day(date, time=True)
        wait = (target - date).days * 24 * 60 * 60 + (target - date).seconds
        if wait > 0:
            time.sleep(wait)
        else:
            print("Target date is in the past.")

