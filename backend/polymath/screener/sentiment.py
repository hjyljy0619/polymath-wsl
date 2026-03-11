# -*- coding: utf-8 -*-
import requests
import xml.etree.ElementTree as ET
import logging

try:
    from transformers import pipeline
    HAS_FINBERT = True
except ImportError:
    HAS_FINBERT = False

try:
    from bs4 import BeautifulSoup
    HAS_BS4 = True
except ImportError:
    HAS_BS4 = False

logger = logging.getLogger(__name__)

class SentimentAnalyzer:
    def __init__(self):
        self.us_pipe = None
        self.kr_pipe = None
        if HAS_FINBERT:
            try:
                self.us_pipe = pipeline("text-classification", model="ProsusAI/finbert", device=-1)
            except Exception as e:
                logger.warning(f"Failed to load US FinBERT: {e}")
            try:
                self.kr_pipe = pipeline("text-classification", model="snunlp/KR-FinBert-SC", device=-1)
            except Exception as e:
                logger.warning(f"Failed to load KR FinBERT: {e}")
        
        self.kr_pos = ['흑자전환', '수주', '공급계약', '호실적', '급등', '성장', '최고치']
        self.kr_neg = ['적자전환', '횡령', '배임', '거래정지', '급락', '우려', '감소']
        self.us_pos = ['Surge', 'Beat', 'Upgrade', 'Jump', 'Record', 'Gain', 'Bull']
        self.us_neg = ['Miss', 'Plunge', 'Downgrade', 'Drop', 'Sue', 'Loss', 'Bear']

    def get_news(self, ticker, is_kr):
        if is_kr:
            if not HAS_BS4: return []
            code = ticker.split(".")[0]
            url = f"https://finance.naver.com/item/main.nhn?code={code}"
            try:
                res = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=3)
                soup = BeautifulSoup(res.text, 'html.parser')
                return [a.get_text().strip() for a in soup.select("div.section_new a")][:7]
            except Exception as e:
                logger.debug(f"Naver news error for {ticker}: {e}")
                return []
        else:
            url = f"https://news.google.com/rss/search?q={ticker}+stock+when:7d&hl=en-US&gl=US&ceid=US:en"
            try:
                res = requests.get(url, timeout=3)
                root = ET.fromstring(res.content)
                return [item.find('title').text for item in root.findall('.//item')][:7]
            except Exception as e:
                logger.debug(f"Google news error for {ticker}: {e}")
                return []

    def analyze(self, ticker):
        is_kr = ".KS" in ticker or ".KQ" in ticker
        titles = self.get_news(ticker, is_kr)
        if not titles: return 0
        
        score = 0
        if is_kr:
            if self.kr_pipe:
                total = 0
                for t in titles:
                    try:
                        res = self.kr_pipe(t)[0]
                        val = 1 if res['label']=='positive' else (-1 if res['label']=='negative' else 0)
                        total += val * res['score']
                    except: pass
                score = (total / len(titles)) * 20
            else:
                for t in titles:
                    for k in self.kr_pos: score += 5 if k in t else 0
                    for k in self.kr_neg: score -= 5 if k in t else 0
        else:
            if self.us_pipe:
                total = 0
                for t in titles:
                    try:
                        res = self.us_pipe(t)[0]
                        val = 1 if res['label']=='positive' else (-1 if res['label']=='negative' else 0)
                        total += val * res['score']
                    except: pass
                score = (total / len(titles)) * 20
            else:
                for t in titles:
                    t_lower = t.lower()
                    for k in self.us_pos: score += 5 if k.lower() in t_lower else 0
                    for k in self.us_neg: score -= 5 if k.lower() in t_lower else 0
        
        return max(-20, min(20, score))
