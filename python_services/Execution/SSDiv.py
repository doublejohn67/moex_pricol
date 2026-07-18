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

def _get_dividend(name, rate, date=d.now().date()):
    """Returns sum of discounted dividends of the index stocks discounted to the date in RUB"""
    try:
        dividends = single_upd(name=name, link=None)
        
        if dividends.empty:
            logging.warning("No dividend records found after filtering")
            return f"For {name} no dividend records found after filtering on dohod.ru (https://www.dohod.ru/ik/analytics/dividend/{name})"
        
        dividends['Date'] = pd.to_datetime(dividends['Date'])
        dividends = dividends[dividends['Date'].dt.date >= date]
        
        dividends['Days'] = ((dividends['Date'].dt.date + dt.timedelta(days=15)) - date) / dt.timedelta(days=1)
        dividends['DivTaxA'] = (
            dividends['Div'] * 0.87 * 
            np.exp(rate/100 * (dividends['Days']/365))
        )

        dividend_pv = dividends.loc[0, 'DivTaxA']
        dividend = dividends.loc[0, 'Div']
        div_date = dividends.loc[0, 'Date'] - dt.timedelta(days=1)

        string = f'''
        \nUpcoming dividend for {name.upper()}: {dividend:.3f} RUB.\n
        \nClosing dividend date is {div_date.date() + dt.timedelta(days=1)}\n
        \nLast trading date with dividend (T+1 Set) is {div_date.date()}\n
        '''
        
        print(string)
        
        return dividend, dividend_pv

    except Exception as e:
        print(f"Error in get_dividend for {name}: {str(e)}")
        raise

_get_dividend('SBER', 0.2, date=d.now().date())
