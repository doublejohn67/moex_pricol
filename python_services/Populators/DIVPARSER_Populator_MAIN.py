import os
from dotenv import load_dotenv
dotenv_path = os.getenv("DOTENV_PATH", ".env")
load_dotenv(dotenv_path, override=False)

import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
print(sys.path)

def print_file_location():
    """Печатает расположение текущего файла"""
    current_file = os.path.abspath(__file__)
    current_dir = os.path.dirname(current_file)
    
    print("=" * 50)
    print(f"📁 Текущий файл: {current_file}")
    print(f"📂 Директория: {current_dir}")
    print("=" * 50)

print_file_location()


import pandas as pd
import psycopg
from datetime import datetime, UTC, timedelta
from math import exp, sqrt
from typing import Dict, Tuple, List, Any, Union, Iterable
from urllib.parse import urlencode
import datetime as dt
from datetime import datetime as d
from python_services.Execution.DividentParser import DividendUpdater
import time
from questdb.ingress import Sender, TimestampNanos, IngressError




if __name__ == '__main__':
    updater = DividendUpdater()
    
    while True:
        
        try:

            updater.wide_upd()
            print(f"Обновлено {len(result)} записей о дивидендах")
            
        except KeyboardInterrupt:
            print("\nПрограмма остановлена пользователем")
            break  
            
        except Exception as e:
            print(f"Ошибка при обновлении данных: {e}")
            print(f"Тип ошибки: {type(e).__name__}")

        updater.publish_div()
   
        target_time = d.combine(d.now().date() + dt.timedelta(days=1), dt.time(6, 0, 0))
        sleep_time = max(0, (target_time - d.now()).total_seconds())
            
        print(f'Режим сна на {sleep_time:.0f} секунд до завтрашних 6 утра')
        time.sleep(sleep_time)