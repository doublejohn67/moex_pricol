import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '...')))

def print_file_location():
    """Печатает расположение текущего файла"""
    current_file = os.path.abspath(__file__)
    current_dir = os.path.dirname(current_file)
    
    print("=" * 50)
    print(f"📁 Текущий файл: {current_file}")
    print(f"📂 Директория: {current_dir}")
    print("=" * 50)

print_file_location()


import sys
print(sys.modules['moexalgo'].__version__)

import requests
import pandas as pd
import time
import numpy as np
import datetime as dt
from datetime import datetime as d
import re
from moexalgo import session, Market
import keyring
from questdb.ingress import Sender, TimestampNanos, IngressError

class DividendUpdater:
    def __init__(self):
        session.TOKEN = keyring.get_password("MOEX_ALGO", "MOEX_ALGO_API")
        self.db_config = {
            "DB_HOST": os.getenv("DB_HOST", "127.0.0.1"),
            "DB_PORT": int(os.getenv("DB_PORT", "8812")),
            "DB_NAME": os.getenv("DB_NAME", "qdb"),
            "DB_USER": os.getenv("DB_USER", "admin"),
            "DB_PASSWORD": os.getenv("DB_PASSWORD", "quest"),
            "QDB_CLIENT_CONF": os.getenv("QDB_CLIENT_CONF", "http::addr=questdb:9001;username=admin;password=quest;")
        }
        self.div_df = None
    
    def update(self, code):
        try:
            url = f'https://www.dohod.ru/ik/analytics/dividend/{code}'
            html = requests.get(url).content
            df_list = pd.read_html(html)
            df = df_list[-1]
            return df
        except Exception as e:
            print(f'Exception appeared in update() function call on code: {code}')
            return pd.DataFrame()

    def process_date_column(self, df):
        try: 
            df['forecast'] = None
            
            def extract_date_and_text(value):
                if pd.isna(value):
                    return pd.NA, pd.NA
                match = re.match(r'(\d{2}\.\d{2}\.\d{4})(.*)', value)
                if match:
                    date_part = match.group(1).strip()
                    text_part = match.group(2).strip()
                    return date_part, text_part
                return value, None
            
            df['Дата закрытия реестра'], df['forecast'] = zip(*df['Дата закрытия реестра'].apply(extract_date_and_text))
            df['Дата закрытия реестра'] = pd.to_datetime(df['Дата закрытия реестра'], format='%d.%m.%Y', errors='coerce')
            df.drop(df.columns[df.columns.str.contains('unnamed', case=False)], axis=1, inplace=True)
            
            return df
        
        except Exception as e:
            print(f'Exception appeared in process_date_column() function call: {e}')
            return pd.DataFrame()
            
    def wide_upd(self):
        eq = Market('EQ')
        names = eq.tickers()['ticker']

        start = d.now().date()
        end = d.now().date() + dt.timedelta(days=365)
        dividends = pd.DataFrame(columns=['Code', 'Div', 'Date', 'Approved'])

        for name in names:
            df = self.update(name.lower())
            df = self.process_date_column(df)
            if not df.empty:
                slice = df[(df['Дата закрытия реестра'].dt.date > start) & (df['Дата закрытия реестра'].dt.date <= end)]
                grouped_df = slice.groupby('Дата закрытия реестра').agg({
                    'Дата объявления дивиденда': 'first',  
                    'Год для учета дивиденда': 'first', 
                    'Дивиденд': 'sum',  
                    'forecast': lambda x: ', '.join(filter(None, x)) 
                }).reset_index()
                rows = []
                for idx, row in grouped_df.iterrows():
                    rows.append({
                        'Code': name.upper(),
                        'Div': row['Дивиденд'],
                        'Date': row['Дата закрытия реестра'],
                        'Approved': 'forecast' if row['forecast'] else 'approved'
                    })
                if rows:
                    dividends = pd.concat([dividends, pd.DataFrame(rows)], ignore_index=True)
                    dividends = dividends[dividends['Div'] != 0.0]

        dividends['Date'] = pd.to_datetime(dividends['Date'])
        dividends['Date'] = dividends['Date'].fillna('2100-01-01 00:00:00')
        dividends['Div'] = dividends['Div'].fillna(0)
        dividends = dividends[dividends['Date'].dt.date > (d.now().date() - dt.timedelta(days=30))]
        
        self.div_df = dividends

        del dividends
    
    def publish_div(self):
        with Sender.from_conf(self.db_config['QDB_CLIENT_CONF']) as sender:
            for uly in self.underlying:
                for _, row in self.div_df.iterrows():
                    ts = row['Date'].to_pydatetime()
                    columns = {
                        'DIV': float(row['Div']),
                    }  
                    sender.row(
                        'micex_div',
                        symbols={'ticker': row["Code"], 'Status': row['Approved']},
                        columns=columns,
                        at=ts
                    )
                sender.flush()
