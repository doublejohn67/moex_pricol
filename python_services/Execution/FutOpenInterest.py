import pandas as pd
import numpy as np
import datetime as dt
from datetime import datetime as d
from python_services.Execution.DividendParser import single_upd
from moexalgo import session, Ticker, Market, CandlePeriod, futures, ahdata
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
from datetime import datetime
import matplotlib.gridspec as gridspec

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

class SSFUTOI:

    def __init__(self, fut='MXU5', year=2025):
        
        self.fut = fut.upper()
        self.year = year
        self.df = None
    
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

    def _get_data(self):
        fo = Market('FO')
        si = Ticker(self.fut)
        end = d.now().date()
        start = dt.date(self.year, 1, 1)

        large_df = ahdata.download(dataset="futures.futoi.1d", period=str(self.year)).df
        df = large_df[large_df['ticker'] == str(self.fut[:2])].reset_index(drop=True)
        df['tradedate'] = pd.to_datetime(df['tradedate'])
        prices = si.candles(start=start.strftime('%Y-%m-%d'), end=end.strftime('%Y-%m-%d'), period='1d')
        prices['tradedate'] = pd.to_datetime(prices['begin'])
        self.df = pd.merge_asof(df, prices, on='tradedate')
        return

    def plot_open_interest_pdf(self, output_pdf_path: str = "open_interest_report.pdf"):
        # Convert datetime
        self.df['datetime'] = pd.to_datetime(self.df['tradedate'].astype(str) + ' ' + self.df['tradetime'])
        self.df = self.df.sort_values(by='datetime')
        self.df.set_index('datetime', inplace=True)

        creation_date = datetime.now().strftime("%Y-%m-%d %H:%M")

        def plot_page(group_name, group_df, pdf):
            fig = plt.figure(figsize=(11, 8.5))
            gs = gridspec.GridSpec(2, 1, height_ratios=[1, 1])
            fig.subplots_adjust(left=0.08, right=0.92, top=0.93, bottom=0.08, hspace=0.4)

            # Chart 1: OI vs Price
            ax1 = fig.add_subplot(gs[0])
            ax1.set_title(f"{group_name} - Total Open Interest vs Price")
            ax1.plot(group_df.index, group_df['pos'].astype(float), label='Open Interest', color='blue')
            ax1.set_ylabel('Open Interest')
            ax1.legend(loc='upper left')
            ax1.grid(True)

            ax1b = ax1.twinx()
            ax1b.plot(group_df.index, group_df['close'].astype(float), label='Close Price', color='black', alpha=0.8)
            ax1b.set_ylabel('Price')
            ax1b.legend(loc='upper right')

            # Chart 2: Long/Short OI vs Price
            ax2 = fig.add_subplot(gs[1])
            ax2.set_title(f"{group_name} - Long/Short Positions vs Price")
            ax2.plot(group_df.index, group_df['pos_long'].astype(float), label='Long Position', color='green')
            ax2.plot(group_df.index, group_df['pos_short'].astype(float), label='Short Position', color='red')
            ax2.set_ylabel('Positions')
            ax2.legend(loc='upper left')
            ax2.grid(True)

            ax2b = ax2.twinx()
            ax2b.plot(group_df.index, group_df['close'].astype(float), label='Close Price', color='black', alpha=0.8)
            ax2b.set_ylabel('Price')
            ax2b.legend(loc='upper right')

            pdf.savefig(fig)
            plt.close(fig)

        def plot_title_page(pdf):
            fig = plt.figure(figsize=(11, 8.5))
            fig.subplots_adjust(left=0.1, right=0.9, top=0.9, bottom=0.1)
            ax = fig.add_subplot(111)
            ax.axis('off')

            title = f"Open Interest and Price Analysis Report for {self.fut[:2]}"
            description = (
                "This report provides a visual analysis of open interest and position data for retail and institutional investors.\n"
                "Each group is analyzed based on:\n"
                "1. Total open interest vs market price.\n"
                "2. Long and short positions vs market price.\n\n"
                "This helps identify positioning behavior and potential directional bias over time."
            )

            ax.text(0.5, 0.85, title, fontsize=18, weight='bold', ha='center')
            ax.text(0.5, 0.7, f"Generated on: {creation_date}", fontsize=12, ha='center', style='italic')
            ax.text(0.5, 0.4, description, ha='center', va='top', fontsize=12, wrap=True)

            pdf.savefig(fig)
            plt.close(fig)

        # Generate PDF
        with PdfPages(output_pdf_path) as pdf:
            plot_title_page(pdf)

            for cl in ['FIZ', 'YUR']:
                group_df = self.df[self.df['clgroup'] == cl]
                if group_df.empty:
                    continue
                plot_page('Retail (FIZ)' if cl == 'FIZ' else 'Institutional (YUR)', group_df, pdf)

        print(f"PDF saved to {output_pdf_path}")


    def main(self):
        self._get_data()
        self.plot_open_interest_pdf(output_pdf_path=f'{self.fut}_open_inerest_{self.year}_{d.now().date()}.pdf')

if __name__ == "__main__":
    fut = 'MXU5'
    year = 2024
    oi = SSFUTOI(fut=fut, year=year)
    oi.main()

