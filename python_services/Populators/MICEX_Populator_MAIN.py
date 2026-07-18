import os
dotenv_path = os.getenv("DOTENV_PATH", ".env")
load_dotenv(dotenv_path, override=False)

# Imports
import pandas as pd
import psycopg
from datetime import datetime, UTC, timedelta
from math import exp, sqrt
from typing import Dict, Tuple, List, Any, Union, Iterable
from urllib.parse import urlencode
import os
import hmac
import base64
import requests
import json

# ENV Vars
self.db_config = {
        "DB_HOST": os.getenv("DB_HOST", "127.0.0.1"),
        "DB_PORT": int(os.getenv("DB_PORT", "8812")),
        "DB_NAME": os.getenv("DB_NAME", "qdb"),
        "DB_USER": os.getenv("DB_USER", "admin"),
        "DB_PASSWORD": os.getenv("DB_PASSWORD", "quest"),
        "QDB_CLIENT_CONF": os.getenv("QDB_CLIENT_CONF", "http::addr=questdb:9001;username=admin;password=quest;")
    }

# Logger
def get_strategy_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(f"AR_Populator_.{name}")
    if not logger.handlers:
        os.makedirs("LOGS", exist_ok=True)
        file_handler = logging.FileHandler(
            f"LOGS/RV_Populator_{name}.log", 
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

# DB Publishing
from questdb.ingress import Sender, TimestampNanos, IngressError

def publish_ar(self):
    with Sender.from_conf(self.db_config['QDB_CLIENT_CONF']) as sender:
        for uly in self.underlying:
            for _, row in self.result[uly].iterrows():
                ts = row['ts'].to_pydatetime()  # Make sure COLUMN_NAMES matches col names
                
                columns = {
                    'spread': float(row['spread']),
                    'risk_free': float(row['risk_free']),
                    'div_yield': float(row['div_yield']),
                }
                
                sender.row(
                    'micex_spread',
                    symbols={'future_ticker': self.future_ticker, 'basket_key': self.basket_key},
                    columns=columns,
                    at=ts
                )
            sender.flush()

# DB Loading
class MarketDataLoader:
    def __init__(self, db_config: dict = None):

        self.db_config = db_config or {
            "host": os.getenv("DB_HOST", "127.0.0.1"),
            "port": int(os.getenv("DB_PORT", "8812")),
            "dbname": os.getenv("DB_NAME", "qdb"),
            "user": os.getenv("DB_USER", "admin"),
            "password": os.getenv("DB_PASSWORD", "quest"),
            "autocommit": True
        }
        self.conn = None

    def connect(self):
        self.conn = psycopg.connect(**self.db_config)

    def disconnect(self):
        if self.conn:
            self.conn.close()

    def get_market_quotes(self, table: str, tenor: str, symbol: str):

        query = f"SELECT * FROM {table} WHERE symbol = {symbol} and tenor = {tenor}"

        with self.conn.cursor() as cur:
            cur.execute(query)
            rows = cur.fetchall()
            colnames = [desc.name for desc in cur.description]
            df = pd.DataFrame(rows, columns=colnames)
            return df