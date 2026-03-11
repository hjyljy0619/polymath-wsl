import os
import time
import json
import requests
import pandas as pd
import yfinance as yf
from datetime import datetime, timedelta
from v34_logger import get_logger

logger = get_logger()

class KisApi:
    def __init__(self, base_dir: str):
        self.app_key = ""
        self.app_secret = ""
        self.acc_no = ""
        self.token = None
        self.base_url = "https://openapi.koreainvestment.com:9443"
        self.base_dir = base_dir
        self.load_keys()
        
    def load_keys(self):
        path = os.path.join(self.base_dir, "kis_api.txt")
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                lines = [l.strip() for l in f.readlines()]
                if len(lines) >= 3:
                    self.app_key, self.app_secret, self.acc_no = lines[:3]

    def get_token(self):
        if not self.app_key: return False
        headers = {"content-type": "application/json"}
        body = {"grant_type": "client_credentials", "appkey": self.app_key, "appsecret": self.app_secret}
        try:
            res = requests.post(f"{self.base_url}/oauth2/tokenP", headers=headers, data=json.dumps(body))
            if res.status_code == 200:
                self.token = res.json()["access_token"]
                return True
            return False
        except Exception as e:
            if hasattr(logger, 'log_error'):
                logger.log_error("Unknown", "KIS_Auth", str(e))
            else:
                logger.error(f"KIS_Auth error: {e}")
            return False

    def get_net_buying(self, ticker):
        if not self.token: return 0
        code = ticker.split(".")[0]
        headers = {
            "content-type": "application/json",
            "authorization": f"Bearer {self.token}",
            "appkey": self.app_key,
            "appsecret": self.app_secret,
            "tr_id": "FHKST03010100"
        }
        start_dt = (datetime.now() - timedelta(days=14)).strftime("%Y%m%d")
        end_dt = datetime.now().strftime("%Y%m%d")
        params = {
            "FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": code,
            "FID_INPUT_DATE_1": start_dt, "FID_INPUT_DATE_2": end_dt
        }
        try:
            time.sleep(0.3)
            res = requests.get(f"{self.base_url}/uapi/domestic-stock/v1/quotations/inquire-investor", headers=headers, params=params, timeout=5)
            data = res.json()
            if "output" not in data: return 0
            rows = data["output"][:5]
            if not rows: return 0
            
            total_net = sum([int(r.get("frgn_ntby_qty",0)) + int(r.get("orgn_ntby_qty",0)) for r in rows])
            total_vol = sum([int(r.get("acml_vol",1)) for r in rows])
            
            if total_vol == 0: return 0
            ratio = total_net / total_vol
            
            if ratio > 0.05: return 20
            elif ratio > 0.03: return 15
            elif ratio > 0.01: return 10
            elif ratio > 0.005: return 5
            elif ratio < -0.05: return -20
            elif ratio < -0.03: return -15
            elif ratio < -0.01: return -10
            elif ratio < -0.005: return -5
            return 0
        except Exception as e:
            if hasattr(logger, 'log_error'):
                logger.log_error(ticker, "KIS_NetBuy", str(e))
            else:
                logger.error(f"KIS_NetBuy error for {ticker}: {e}")
            return 0

def get_benchmark_data(ticker="SPY", days=60):
    """Benchmark Data Loader for RS Gate"""
    try:
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days*2)
        df = yf.download(ticker, start=start_date, end=end_date, progress=False, auto_adjust=True)
        if isinstance(df.columns, pd.MultiIndex): 
            df.columns = df.columns.get_level_values(0)
        return df['Close']
    except Exception as e:
        logger.error(f"get_benchmark_data error for {ticker}: {e}")
        return None
