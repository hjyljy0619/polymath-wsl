# -*- coding: utf-8 -*-
"""
Polymath - 초학문적 천재 AI
LogicCore: 정확한 계산 엔진 (v2.0 - Comprehensive)

카테고리:
- 날짜/시간: days_between, weekday, age
- 기초 수학: percent, compound_interest, ratio
- 통계: mean, median, std_dev (기존)
- 단위 변환: km↔miles, kg↔lbs, celsius↔fahrenheit
- 텍스트: word_count, char_count
- 퀀트: sharpe, mdd, rsi (기존)
- 명리/천문/법률 (기존)
"""

import datetime
import re
from typing import Union, List, Optional


class LogicCore:
    """
    정확한 계산 엔진 - LLM이 못하는 산술/변환을 수행
    
    원칙: 정확한 답이 필요한 것은 여기서 Python으로 계산
    """
    
    # 정윤님과의 대화 시작일 (soul.md 기준)
    START_DATE = datetime.date(2026, 1, 8)
    
    def __init__(self):
        self.gan = list("갑을병정무기경신임계")
        self.zhi = list("자축인묘진사오미신유술해")
    
    # ==================== 날짜/시간 계산 ====================
    
    def days_between(self, date1_str: str = None, date2_str: str = None) -> str:
        """
        두 날짜 사이의 일수 계산
        date1_str, date2_str: YYYY-MM-DD 형식 (None이면 오늘)
        """
        try:
            today = datetime.date.today()
            
            if date1_str:
                date1 = datetime.datetime.strptime(date1_str, "%Y-%m-%d").date()
            else:
                date1 = today
            
            if date2_str:
                date2 = datetime.datetime.strptime(date2_str, "%Y-%m-%d").date()
            else:
                date2 = today
            
            diff = abs((date2 - date1).days)
            
            return f"""[🗓️ 날짜 계산]
- 시작일: {date1}
- 종료일: {date2}
- 차이: {diff}일"""
        except Exception as e:
            return f"[🗓️ 날짜] 계산 오류: {str(e)}"
    
    def days_with_user(self) -> str:
        """정윤님과 함께한 일수"""
        today = datetime.date.today()
        days = (today - self.START_DATE).days + 1  # 당일 포함
        
        return f"""[🗓️ 우리의 인연]
- 시작일: {self.START_DATE}
- 오늘: {today}
- 함께한 날: **{days}일차** 🎉"""
    
    def get_weekday(self, date_str: str = None) -> str:
        """요일 계산"""
        try:
            if date_str:
                dt = datetime.datetime.strptime(date_str, "%Y-%m-%d")
            else:
                dt = datetime.datetime.now()
            
            weekdays = ["월요일", "화요일", "수요일", "목요일", "금요일", "토요일", "일요일"]
            weekday = weekdays[dt.weekday()]
            
            return f"""[🗓️ 요일 계산]
- 날짜: {dt.strftime('%Y-%m-%d')}
- 요일: {weekday}"""
        except Exception as e:
            return f"[🗓️ 요일] 계산 오류: {str(e)}"
    
    def calculate_age(self, birth_date_str: str) -> str:
        """나이 계산"""
        try:
            birth = datetime.datetime.strptime(birth_date_str, "%Y-%m-%d").date()
            today = datetime.date.today()
            
            age = today.year - birth.year
            if (today.month, today.day) < (birth.month, birth.day):
                age -= 1
            
            korean_age = today.year - birth.year + 1
            
            return f"""[🗓️ 나이 계산]
- 생년월일: {birth_date_str}
- 만 나이: {age}세
- 한국식 나이: {korean_age}세"""
        except Exception as e:
            return f"[🗓️ 나이] 계산 오류: {str(e)}"
    
    # ==================== 기초 수학 ====================
    
    def calculate_percent(self, part: float, whole: float) -> str:
        """퍼센트 계산"""
        if whole == 0:
            return "[📐 퍼센트] 전체 값이 0이면 계산 불가"
        
        percent = (part / whole) * 100
        return f"""[📐 퍼센트 계산]
- 부분: {part}
- 전체: {whole}
- 비율: {percent:.2f}%"""
    
    def calculate_percent_change(self, old_value: float, new_value: float) -> str:
        """변화율 계산"""
        if old_value == 0:
            return "[📐 변화율] 이전 값이 0이면 계산 불가"
        
        change = ((new_value - old_value) / old_value) * 100
        direction = "증가 📈" if change > 0 else "감소 📉" if change < 0 else "변화없음"
        
        return f"""[📐 변화율 계산]
- 이전: {old_value}
- 이후: {new_value}
- 변화율: {change:+.2f}% ({direction})"""
    
    def calculate_compound_interest(self, principal: float, rate: float, years: int, n: int = 12) -> str:
        """복리 계산 (n = 연간 복리 횟수, 기본 월복리)"""
        # A = P(1 + r/n)^(nt)
        amount = principal * (1 + rate / n) ** (n * years)
        interest = amount - principal
        
        return f"""[📐 복리 계산]
- 원금: {principal:,.0f}원
- 연이율: {rate*100:.1f}%
- 기간: {years}년 ({n}회/년 복리)
- 최종 금액: {amount:,.0f}원
- 이자 수익: {interest:,.0f}원"""
    
    def calculate_ratio(self, a: float, b: float) -> str:
        """비율/배수 계산"""
        if b == 0:
            return "[📐 비율] 두 번째 값이 0이면 계산 불가"
        
        ratio = a / b
        
        return f"""[📐 비율 계산]
- A: {a}
- B: {b}
- A/B: {ratio:.4f}배
- A:B = {a/gcd_float(a,b):.0f}:{b/gcd_float(a,b):.0f} (근사)"""
    
    # ==================== 단위 변환 ====================
    
    def convert_km_miles(self, value: float, to_miles: bool = True) -> str:
        """km ↔ miles 변환"""
        if to_miles:
            result = value * 0.621371
            return f"[📏 단위 변환] {value} km = {result:.2f} miles"
        else:
            result = value * 1.60934
            return f"[📏 단위 변환] {value} miles = {result:.2f} km"
    
    def convert_kg_lbs(self, value: float, to_lbs: bool = True) -> str:
        """kg ↔ lbs 변환"""
        if to_lbs:
            result = value * 2.20462
            return f"[📏 단위 변환] {value} kg = {result:.2f} lbs"
        else:
            result = value * 0.453592
            return f"[📏 단위 변환] {value} lbs = {result:.2f} kg"
    
    def convert_temperature(self, value: float, to_fahrenheit: bool = True) -> str:
        """섭씨 ↔ 화씨 변환"""
        if to_fahrenheit:
            result = (value * 9/5) + 32
            return f"[🌡️ 온도 변환] {value}°C = {result:.1f}°F"
        else:
            result = (value - 32) * 5/9
            return f"[🌡️ 온도 변환] {value}°F = {result:.1f}°C"
    
    def convert_currency(self, amount: float, from_currency: str, to_currency: str) -> str:
        """환율 변환 (고정 환율 - 실시간 아님)"""
        # 고정 환율 (2026년 1월 기준 가정)
        rates_to_krw = {
            "USD": 1450,
            "EUR": 1550,
            "JPY": 9.5,
            "CNY": 200,
            "KRW": 1
        }
        
        from_curr = from_currency.upper()
        to_curr = to_currency.upper()
        
        if from_curr not in rates_to_krw or to_curr not in rates_to_krw:
            return f"[💱 환율] 지원 통화: USD, EUR, JPY, CNY, KRW"
        
        # 먼저 KRW로 변환 후 목표 통화로
        krw_amount = amount * rates_to_krw[from_curr]
        result = krw_amount / rates_to_krw[to_curr]
        
        return f"""[💱 환율 변환]
- 원래: {amount:,.2f} {from_curr}
- 변환: {result:,.2f} {to_curr}
- (참고용 고정환율, 실시간 아님)"""
    
    # ==================== 텍스트 분석 ====================
    
    def count_text(self, text: str) -> str:
        """텍스트 통계"""
        char_count = len(text)
        char_no_space = len(text.replace(" ", ""))
        word_count = len(text.split())
        line_count = len(text.splitlines())
        
        return f"""[📝 텍스트 분석]
- 글자 수 (공백 포함): {char_count}
- 글자 수 (공백 제외): {char_no_space}
- 단어 수: {word_count}
- 줄 수: {line_count}"""
    
    # ==================== 통합 계산 디스패처 ====================
    
    def calculate_anything(self, query: str) -> str:
        """
        통합 계산 디스패처 - 질문 분석 후 적절한 함수 호출
        """
        query_lower = query.lower()
        
        # 정윤님과의 일수
        if any(kw in query_lower for kw in ["몇일차", "며칠차", "우리", "함께"]):
            return self.days_with_user()
        
        # 날짜 차이
        if any(kw in query_lower for kw in ["날짜", "일수", "며칠"]):
            dates = re.findall(r'\d{4}-\d{2}-\d{2}', query)
            if len(dates) >= 2:
                return self.days_between(dates[0], dates[1])
            elif len(dates) == 1:
                return self.days_between(dates[0])
        
        # 요일
        if "요일" in query_lower:
            dates = re.findall(r'\d{4}-\d{2}-\d{2}', query)
            return self.get_weekday(dates[0] if dates else None)
        
        # 나이
        if any(kw in query_lower for kw in ["나이", "몇살", "세"]):
            dates = re.findall(r'\d{4}-\d{2}-\d{2}', query)
            if dates:
                return self.calculate_age(dates[0])
        
        # 퍼센트
        if "퍼센트" in query_lower or "%" in query:
            numbers = re.findall(r'[-+]?\d*\.?\d+', query)
            if len(numbers) >= 2:
                return self.calculate_percent(float(numbers[0]), float(numbers[1]))
        
        # 복리
        if "복리" in query_lower:
            numbers = re.findall(r'[-+]?\d*\.?\d+', query)
            if len(numbers) >= 3:
                return self.calculate_compound_interest(
                    float(numbers[0]), 
                    float(numbers[1])/100, 
                    int(float(numbers[2]))
                )
        
        # 단위 변환
        if any(kw in query_lower for kw in ["km", "mile", "킬로", "마일"]):
            numbers = re.findall(r'[-+]?\d*\.?\d+', query)
            if numbers:
                to_miles = "mile" in query_lower or "마일" in query_lower
                return self.convert_km_miles(float(numbers[0]), to_miles)
        
        if any(kw in query_lower for kw in ["kg", "lb", "킬로그램", "파운드"]):
            numbers = re.findall(r'[-+]?\d*\.?\d+', query)
            if numbers:
                to_lbs = "lb" in query_lower or "파운드" in query_lower
                return self.convert_kg_lbs(float(numbers[0]), to_lbs)
        
        if any(kw in query_lower for kw in ["섭씨", "화씨", "celsius", "fahrenheit"]):
            numbers = re.findall(r'[-+]?\d*\.?\d+', query)
            if numbers:
                to_f = "화씨" in query_lower or "fahrenheit" in query_lower
                return self.convert_temperature(float(numbers[0]), to_f)
        
        if any(kw in query_lower for kw in ["환율", "달러", "엔", "원"]):
            return self.convert_currency(1, "USD", "KRW")  # 기본값
        
        # 글자 수
        if any(kw in query_lower for kw in ["글자", "단어", "몇 자"]):
            # 따옴표 안의 텍스트 추출
            quoted = re.findall(r'"([^"]*)"', query)
            if quoted:
                return self.count_text(quoted[0])
        
        # 기존 함수들로 폴백
        return None  # None이면 기존 로직 사용


def gcd_float(a: float, b: float) -> float:
    """부동소수점 최대공약수 (근사)"""
    import math
    if b == 0:
        return a
    return gcd_float(b, a % b) if b > 0.0001 else a

    def get_ganzhi_year(self, year):
        # 1984년 = 갑자년 (Reference)
        offset = year - 1984
        gan_idx = (0 + offset) % 10
        zhi_idx = (0 + offset) % 12
        return f"{self.gan[gan_idx]}{self.zhi[zhi_idx]}년"

    def get_ganzhi_month(self, year, month):
        # 간단한 월건 계산 (절기 무시, 근사치)
        # 갑기년 -> 병인월 시작
        # 을경년 -> 무인월 시작
        # 병신년 -> 경인월 시작
        # 정임년 -> 임인월 시작
        # 무계년 -> 갑인월 시작
        year_gan_idx = (year - 1984) % 10
        monthly_gan_start = [2, 4, 6, 8, 0][year_gan_idx % 5] # 병, 무, 경, 임, 갑
        
        # month는 1월이 아니라 '인월(2월)'부터 시작하므로 보정 필요
        # 양력 2월 입춘 기준을 대략 2월로 간주
        eff_month = month if month >= 2 else month + 12
        month_offset = eff_month - 2
        
        gan_idx = (monthly_gan_start + month_offset) % 10
        zhi_idx = (2 + month_offset) % 12 # 인(2)부터 시작
        
        return f"{self.gan[gan_idx]}{self.zhi[zhi_idx]}월"

    def get_myeongri_analysis(self, date_str):
        """
        날짜(YYYY-MM-DD)를 입력받아 사주(간지) 정보를 반환
        """
        try:
            dt = datetime.datetime.strptime(date_str, "%Y-%m-%d")
            year_gz = self.get_ganzhi_year(dt.year)
            month_gz = self.get_ganzhi_month(dt.year, dt.month)
            # 일주 계산은 복잡하므로 약식(Demo)으로 처리하거나 추후 정밀 라이브러리 도입
            # 여기서는 연/월 위주로 제공
            return f"""
[📊 명리학 계산 결과]
- 입력 날짜: {date_str}
- 연주(Year Pillar): {year_gz}
- 월주(Month Pillar): {month_gz} (절기 보정 전 근사치)
- 분석: 이 시기는 {year_gz}의 기운이 지배하며, {month_gz}의 흐름이 더해집니다.
"""
        except Exception as e:
            return f"명리 계산 오류: {str(e)}"

    def get_financial_analysis(self, entity_name):
        """
        대상(기업/국가)에 대한 가상의 재무 분석 데이터 생성 (Code Execution Demo)
        """
        # 실제 API 연동 전이므로 논리적 구조만 제공
        if "미국" in entity_name:
            return """
[💰 회계/재무 시뮬레이션: 미국(USA)]
- GDP (2025 est): $29.5 Trillion
- GDP Growth: +2.1% (Stable)
- Debt/GDP Ratio: 124% (Warning ⚠️)
- Key Insight: 부채 비율이 높으나 기축통화국 지위로 인해 유동성 리스크는 낮음.
"""
        elif "애플" in entity_name or "Apple" in entity_name:
             return """
[💰 회계/재무 시뮬레이션: Apple Inc.]
- Market Cap: $3.4 Trillion
- P/E Ratio: 32.5
- Revenue Growth: +5.2% YoY
- Key Insight: 서비스 부문 매출 비중 확대로 이익률 개선세 지속.
"""
        else:
            return f"[💰 정보] '{entity_name}'에 대한 구체적 재무 데이터가 DB에 없습니다."

    # ==================== NEW: Precision Logic Functions ====================
    
    def calculate_math(self, expression):
        """
        수학 표현식 계산 (안전한 eval)
        """
        try:
            # 위험한 함수 제거
            allowed_chars = set("0123456789+-*/().x= ")
            if not all(c in allowed_chars for c in expression.replace(" ", "")):
                return "[📐 수학] 복잡한 수식은 지원하지 않습니다. 기본 연산만 가능합니다."
            
            # 간단한 방정식 풀기 (ax + b = c 형태)
            if "x" in expression and "=" in expression:
                parts = expression.split("=")
                # 예: 2x + 5 = 15
                left = parts[0].strip()
                right = float(parts[1].strip())
                
                # 간단한 1차 방정식 파싱
                if "x" in left:
                    # 계수 추출 (단순화된 버전)
                    left = left.replace(" ", "")
                    if "+" in left:
                        coef_part, const_part = left.split("+")
                        coef = float(coef_part.replace("x", "") or "1")
                        const = float(const_part)
                        x = (right - const) / coef
                        return f"[📐 수학 계산 결과]\\n- 방정식: {expression}\\n- 해: x = {x}"
                    elif "-" in left and left.index("-") > 0:
                        coef_part, const_part = left.split("-")
                        coef = float(coef_part.replace("x", "") or "1")
                        const = float(const_part)
                        x = (right + const) / coef
                        return f"[📐 수학 계산 결과]\\n- 방정식: {expression}\\n- 해: x = {x}"
                    else:
                        coef = float(left.replace("x", "") or "1")
                        x = right / coef
                        return f"[📐 수학 계산 결과]\\n- 방정식: {expression}\\n- 해: x = {x}"
            
            # 단순 계산
            result = eval(expression)
            return f"[📐 수학 계산 결과]\\n- 수식: {expression}\\n- 결과: {result}"
        except Exception as e:
            return f"[📐 수학] 계산 오류: {str(e)}"

    def calculate_physics(self, query):
        """
        물리학 공식 계산
        """
        import re
        
        # 속력-거리-시간 문제
        speed_match = re.search(r'시속\s*(\d+)\s*km.*?(\d+)\s*시간', query)
        if speed_match:
            speed = float(speed_match.group(1))
            time = float(speed_match.group(2))
            distance = speed * time
            return f"""[🔬 물리학 계산 결과]
- 공식: 거리 = 속력 × 시간
- 입력: 속력 = {speed} km/h, 시간 = {time}시간
- 결과: 거리 = {distance} km"""

        # 에너지 (E=mc²)
        mass_match = re.search(r'질량\s*(\d+\.?\d*)\s*(kg|g)', query)
        if mass_match and ("에너지" in query or "E=mc" in query):
            mass = float(mass_match.group(1))
            unit = mass_match.group(2)
            if unit == "g":
                mass = mass / 1000
            c = 3e8  # 광속
            e = mass * c * c
            return f"""[🔬 물리학 계산 결과]
- 공식: E = mc²
- 입력: 질량 = {mass} kg, c = 3×10⁸ m/s
- 결과: 에너지 = {e:.2e} J (줄)"""

        # 힘 (F=ma)
        force_match = re.search(r'(\d+\.?\d*)\s*kg.*?(\d+\.?\d*)\s*m/s', query)
        if force_match:
            mass = float(force_match.group(1))
            accel = float(force_match.group(2))
            force = mass * accel
            return f"""[🔬 물리학 계산 결과]
- 공식: F = ma
- 입력: 질량 = {mass} kg, 가속도 = {accel} m/s²
- 결과: 힘 = {force} N (뉴턴)"""
        
        return "[🔬 물리학] 인식된 물리 공식이 없습니다. 예: '시속 100km로 2시간 달리면?'"

    def calculate_statistics(self, data_str):
        """
        통계 분석 (평균, 표준편차)
        """
        import re
        
        # 숫자 추출
        numbers = re.findall(r'[-+]?\d*\.?\d+', data_str)
        if not numbers:
            return "[📊 통계] 분석할 숫자 데이터가 없습니다."
        
        data = [float(n) for n in numbers]
        n = len(data)
        mean = sum(data) / n
        variance = sum((x - mean) ** 2 for x in data) / n
        std = variance ** 0.5
        
        return f"""[📊 통계 분석 결과]
- 데이터: {data}
- 개수(n): {n}
- 평균(Mean): {mean:.2f}
- 분산(Variance): {variance:.2f}
- 표준편차(Std): {std:.2f}"""

    def get_astronomy_info(self, date_str=None):
        """
        천문학 정보 (별자리, 태양 위치)
        """
        if date_str is None:
            date_str = datetime.datetime.now().strftime("%Y-%m-%d")
        
        try:
            dt = datetime.datetime.strptime(date_str, "%Y-%m-%d")
            month, day = dt.month, dt.day
            
            # 황도 12궁 별자리 (태양 기준, 근사치)
            zodiac = [
                (1, 20, "물병자리(Aquarius)"), (2, 19, "물고기자리(Pisces)"),
                (3, 21, "양자리(Aries)"), (4, 20, "황소자리(Taurus)"),
                (5, 21, "쌍둥이자리(Gemini)"), (6, 21, "게자리(Cancer)"),
                (7, 23, "사자자리(Leo)"), (8, 23, "처녀자리(Virgo)"),
                (9, 23, "천칭자리(Libra)"), (10, 23, "전갈자리(Scorpio)"),
                (11, 22, "사수자리(Sagittarius)"), (12, 22, "염소자리(Capricorn)")
            ]
            
            sign = "염소자리(Capricorn)"  # Default
            for i, (m, d, s) in enumerate(zodiac):
                if (month == m and day >= d) or (month == m + 1 and day < zodiac[(i+1)%12][1]):
                    sign = s
                    break
            
            # 계절
            if month in [3, 4, 5]: season = "봄"
            elif month in [6, 7, 8]: season = "여름"
            elif month in [9, 10, 11]: season = "가을"
            else: season = "겨울"
            
            return f"""[🌌 천문학 분석 결과]
- 날짜: {date_str}
- 태양 별자리: {sign}
- 계절: {season}
- 참고: 황도 12궁 기준, 실제 천문학적 위치와 약간 다를 수 있음."""
        except Exception as e:
            return f"[🌌 천문학] 분석 오류: {str(e)}"

    def get_law_reference(self, topic):
        """
        법률 참조 (주요 조항 데이터베이스 - Mock)
        """
        law_db = {
            "계약": """[⚖️ 법률 참조: 계약법]
- 민법 제527조: 계약은 청약과 승낙의 합치로 성립
- 민법 제543조: 계약해제권 (채무불이행 시)
- 핵심: 계약서 작성, 쌍방 서명, 이행 의무""",
            "형사": """[⚖️ 법률 참조: 형사법]
- 형법 제1조: 죄형법정주의 (법률 없으면 형벌 없음)
- 형사소송법 제200조: 영장주의 원칙
- 핵심: 무죄 추정, 적법 절차""",
            "헌법": """[⚖️ 법률 참조: 헌법]
- 헌법 제10조: 인간의 존엄과 가치
- 헌법 제37조: 기본권 제한 (법률로써, 본질 침해 금지)
- 핵심: 기본권 보장, 권력분립""",
            "노동": """[⚖️ 법률 참조: 노동법]
- 근로기준법 제50조: 법정근로시간 (주 40시간)
- 근로기준법 제60조: 연차유급휴가
- 핵심: 최저임금, 퇴직금, 부당해고 금지"""
        }
        
        for key, value in law_db.items():
            if key in topic:
                return value
        
        return f"[⚖️ 법률] '{topic}' 관련 법률 데이터가 없습니다. (계약, 형사, 헌법, 노동 키워드 지원)"

    # ==================== QUANT FINANCE CALCULATORS ====================
    
    def calculate_sharpe_ratio(self, returns_str):
        """
        샤프비율 계산 (연환산)
        returns_str: 쉼표로 구분된 수익률 (예: "0.05, 0.02, -0.03, 0.04")
        """
        import re
        
        numbers = re.findall(r'[-+]?\d*\.?\d+', returns_str)
        if len(numbers) < 2:
            return "[📈 퀀트] 최소 2개 이상의 수익률 데이터가 필요합니다."
        
        returns = [float(n) for n in numbers]
        mean_return = sum(returns) / len(returns)
        variance = sum((r - mean_return) ** 2 for r in returns) / len(returns)
        std = variance ** 0.5
        
        if std == 0:
            return "[📈 퀀트] 변동성이 0이라 샤프비율을 계산할 수 없습니다."
        
        # 무위험 수익률 가정 (연 2%)
        rf = 0.02 / 252  # 일간 기준
        sharpe = (mean_return - rf) / std
        annualized_sharpe = sharpe * (252 ** 0.5)  # 연환산
        
        rating = "우수" if annualized_sharpe > 1.5 else "양호" if annualized_sharpe > 1.0 else "보통" if annualized_sharpe > 0.5 else "미흡"
        
        return f"""[📈 퀀트 분석: 샤프비율]
- 평균 수익률: {mean_return:.4f}
- 변동성(Std): {std:.4f}
- 샤프비율(연환산): {annualized_sharpe:.2f}
- 평가: {rating}
- 해석: {'위험 대비 수익이 우수합니다.' if annualized_sharpe > 1.0 else '위험 대비 수익 개선이 필요합니다.'}"""

    def calculate_max_drawdown(self, equity_str):
        """
        최대낙폭(MDD) 계산
        equity_str: 자산 가치 시계열 (예: "100, 105, 98, 110, 95")
        """
        import re
        
        numbers = re.findall(r'[-+]?\d*\.?\d+', equity_str)
        if len(numbers) < 2:
            return "[📈 퀀트] 최소 2개 이상의 자산 데이터가 필요합니다."
        
        equity = [float(n) for n in numbers]
        peak = equity[0]
        max_dd = 0
        
        for value in equity:
            if value > peak:
                peak = value
            dd = (peak - value) / peak
            if dd > max_dd:
                max_dd = dd
        
        severity = "심각 ⚠️" if max_dd > 0.3 else "경고" if max_dd > 0.2 else "주의" if max_dd > 0.1 else "양호"
        
        return f"""[📈 퀀트 분석: 최대낙폭(MDD)]
- 입력 데이터 수: {len(equity)}개
- 최대낙폭: {max_dd:.1%}
- 위험 수준: {severity}
- 해석: {'하락장 방어 로직 강화 필요' if max_dd > 0.2 else '리스크 관리 양호'}"""

    def calculate_rsi(self, prices_str, period=14):
        """
        RSI(상대강도지수) 계산
        """
        import re
        
        numbers = re.findall(r'[-+]?\d*\.?\d+', prices_str)
        if len(numbers) < period + 1:
            return f"[📈 퀀트] RSI 계산에는 최소 {period + 1}개의 가격 데이터가 필요합니다."
        
        prices = [float(n) for n in numbers]
        changes = [prices[i] - prices[i-1] for i in range(1, len(prices))]
        
        gains = [c if c > 0 else 0 for c in changes[-period:]]
        losses = [-c if c < 0 else 0 for c in changes[-period:]]
        
        avg_gain = sum(gains) / period
        avg_loss = sum(losses) / period
        
        if avg_loss == 0:
            rsi = 100
        else:
            rs = avg_gain / avg_loss
            rsi = 100 - (100 / (1 + rs))
        
        signal = "과매수 🔴" if rsi > 70 else "과매도 🟢" if rsi < 30 else "중립"
        
        return f"""[📈 퀀트 분석: RSI]
- 기간: {period}일
- RSI: {rsi:.1f}
- 신호: {signal}
- 해석: {'매도 고려' if rsi > 70 else '매수 고려' if rsi < 30 else '관망'}"""

    def detect_market_regime(self, query):
        """
        시장 레짐 감지 (간단한 규칙 기반)
        """
        # VIX나 시장 상황 키워드 기반 판단
        if any(kw in query.lower() for kw in ["vix 30", "vix 40", "폭락", "공포", "위기"]):
            regime = "CRISIS 🔴"
            desc = "시장 패닉 상태. 현금 비중 극대화, 방어적 자산 선호."
        elif any(kw in query.lower() for kw in ["vix 20", "하락", "약세", "bear"]):
            regime = "BEAR 🟠"
            desc = "약세장. 변동성 관리 강화, 모멘텀 전략 약화."
        elif any(kw in query.lower() for kw in ["vix 15", "vix 12", "상승", "강세", "bull"]):
            regime = "BULL 🟢"
            desc = "강세장. 모멘텀 전략 유리, 공격적 포지션 가능."
        else:
            regime = "NEUTRAL ⚪"
            desc = "중립. 혼합 신호, 분산 투자 유지."
        
        return f"""[📈 퀀트 분석: 시장 레짐]
- 감지된 레짐: {regime}
- 설명: {desc}
- 전략 제안: {'방어 모드 전환' if 'CRISIS' in regime or 'BEAR' in regime else '공격적 운용 유지'}"""

    def get_quant_analysis(self, query):
        """
        통합 퀀트 분석 (여러 지표 종합)
        """
        results = []
        
        # 샤프비율 키워드
        if any(kw in query for kw in ["샤프", "sharpe", "수익률"]):
            results.append(self.calculate_sharpe_ratio(query))
        
        # 낙폭 키워드
        if any(kw in query for kw in ["낙폭", "mdd", "drawdown", "손실"]):
            results.append(self.calculate_max_drawdown(query))
        
        # RSI 키워드
        if any(kw in query for kw in ["rsi", "상대강도", "과매수", "과매도"]):
            results.append(self.calculate_rsi(query))
        
        # 레짐 키워드
        if any(kw in query for kw in ["레짐", "시장", "bull", "bear", "vix"]):
            results.append(self.detect_market_regime(query))
        
        if not results:
            return """[📈 퀀트/트레이딩 분석]
- 인식된 퀀트 키워드가 없습니다.
- 지원: 샤프비율, 최대낙폭(MDD), RSI, 시장레짐
- 예시: "이 수익률의 샤프비율 계산해줘: 0.05, 0.02, -0.03" """
        
        return "\n".join(results)


