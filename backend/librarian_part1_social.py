import os
from pathlib import Path

# === 설정: 저장 효율성을 위한 Markdown 구조 ===
# User Requirement: Optimize for storage efficiency.
# Logic: Use high-density markdown (Headings, Bullet points) instead of verbose prose.
#        This reduces token count while maintaining semantic depth for RAG.

LIBRARY_DIR = Path("data/library/part1_social_finance")
LIBRARY_DIR.mkdir(parents=True, exist_ok=True)

# === Schema ===
# Dictionary[Filename, Content]
# 주식 투자 관련 심층 지식 강화 (Finance, Behavioral Finance, Technical Analysis)

KNOWLEDGE = {
    "Economics_Macro.md": """# Macroeconomics (거시경제학)
## 1. Growth & Cycles
- **GDP**: Measure of aggregate output. Real vs Nominal.
- **Business Cycles**: Expansion, Peak, Contraction, Trough. Driven by aggregate demand/supply shocks.
- **Inflation**: CPI, PCE. Causes: Demand-pull, Cost-push, Monetary expansion.

## 2. Fiscal & Monetary Policy
- **Central Banks (Fed)**: Interest rate targeting (Taylor Rule), Open Market Operations, QE.
- **Fiscal Multipliers**: Government spending impact on GDP. Crowding-out effect.
- **Impossible Trinity**: Fixed Exchange Rate, Free Capital Flow, Independent Monetary Policy (Pick 2).

## 3. International Economics
- **Comparative Advantage**: Ricardo's theory of trade.
- **Balance of Payments**: Current Account vs Capital Account.
- **Exchange Rates**: PPP (Purchasing Power Parity), IRP (Interest Rate Parity).
""",

    "Finance_Investment.md": """# Modern Finance & Investment (현대 금융 및 투자)
## 1. Portfolio Theory
- **Markowitz Efficient Frontier**: Optimization of Risk (Volatility) vs Return.
- **CAPM (Capital Asset Pricing Model)**: E(Ri) = Rf + beta(Rm - Rf). Systemic vs Idiosyncratic risk.
- **Alpha vs Beta**: Excess return (skill) vs Market return (exposure).

## 2. Valuation Models
- **DCF (Discounted Cash Flow)**: Intrinsic value = Sum of future cash flows / (1+r)^t.
- **Multiples**: P/E, EV/EBITDA, P/B. Relative valuation.
- **Gordon Growth Model**: D1 / (k - g).

## 3. Derivatives & Risk
- **Options**: Call/Put. Black-Scholes Model (Greeks: Delta, Gamma, Theta, Vega).
- **Futures/Forwards**: Hedging commodity/currency risk.
- **VaR (Value at Risk)**: Probabilistic loss estimation.
""",

    "Behavioral_Finance.md": """# Behavioral Finance (행동재무학 - 주식 심리)
## 1. Heuristics & Biases
- **Loss Aversion**: Pain of losing is 2x joy of gaining (Prospect Theory). Explains panic selling.
- **Confirmation Bias**: Seeking info that supports existing beliefs.
- **Anchoring**: Fixating on irrelevant numbers (e.g., purchase price).

## 2. Market Anomalies
- **Momentum**: Winners keep winning.
- **Value Effect**: Low P/E stocks outperform over time.
- **Calendar Effects**: January effect, Sell in May.

## 3. Psychology of Trading
- **Herd Behavior**: FOMO (Fear Of Missing Out) and bubbles.
- **Overconfidence**: Excessive trading volume leads to lower returns.
- **Dispostion Effect**: Selling winners too early, holding losers too long.
""",

    "Technical_Analysis.md": """# Technical Analysis (기술적 분석)
## 1. Philosophy
- "Price discounts everything."
- "History repeats itself."
- "Prices move in trends."

## 2. Key Indicators
- **Trend**: MA (Moving Averages), MACD, ADX.
- **Momentum**: RSI (Overbought > 70, Oversold < 30), Stochastic.
- **Volatility**: Bollinger Bands (Standard Deviation channels).
- **Volume**: OBV (On-Balance Volume), VWAP.

## 3. Chart Patterns
- **Reversal**: Head & Shoulders, Double Top/Bottom.
- **Continuation**: Flags, Pennants, Triangles.
- **Candlesticks**: Doji (Indecision), Hammer (Reversal), Engulfing.
""",

    "Psychology.md": """# Psychology (심리학)
## 1. Cognitive Psychology
- **Memory**: Sensory -> Short-term -> Long-term. Encoding/Retrieval. Context-dependent memory.
- **Attention**: Selective attention, Inattentional blindness.
- **Metacognition**: Thinking about thinking.

## 2. Social Psychology
- **Conformity (Asch)**: Yielding to group pressure.
- **Obedience (Milgram)**: Following authority.
- **Bystander Effect**: Diffusion of responsibility.

## 3. Personality
- **Big Five (OCEAN)**: Openness, Conscientiousness, Extraversion, Agreeableness, Neuroticism.
- **Defense Mechanisms**: Repression, Projection, Sublimation (Freud).
""",

    "Sociology.md": """# Sociology (사회학)
## 1. Social Structure
- **Institutions**: Family, Education, Religion, Economy, State.
- **Stratification**: Class, Status, Power (Weber). Social mobility.
- **Social Capital**: Networks of relationships (Bonding vs Bridging).

## 2. Social Theory
- **Functionalism**: Society as an organism (Durkheim).
- **Conflict Theory**: Power struggle (Marx).
- **Symbolic Interactionism**: Micro-level meaning making (Mead).

## 3. Contemporary Issues
- **Digital divide**: Inequality in information access.
- **Globalization**: Glocalization, Cultural homogenization.
""",
    
    "Philosophy_Eastern.md": """# Eastern Philosophy (동양 철학)
## 1. Confucianism (유교)
- **Ren (인)**: Benevolence, humaneness.
- **Li (예)**: Ritual, propriety.
- **Junzi (군자)**: The exemplary person.

## 2. Daoism (도교)
- **Wu Wei (무위)**: Non-action, effortless action. Flow with the Dao.
- **Yin-Yang**: Dualism, complementary opposites.

## 3. Buddhism (불교)
- **Four Noble Truths**: Life is suffering (Dukkha), Cause is attachment, Cessation is possible, Path is Eightfold.
- **Impermanence (Anicca)**: Nothing lasts.
- **No-Self (Anatta)**: The ego is an illusion.
"""
}

def generate():
    print(f"Constructing Deep Library Part 1 (Social/Finance) in {LIBRARY_DIR}...")
    for filename, content in KNOWLEDGE.items():
        file_path = LIBRARY_DIR / filename
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(content)
        print(f" - [Saved] {filename} ({len(content.encode('utf-8'))} bytes)")
    print("Part 1 Generation Complete.")

if __name__ == "__main__":
    generate()
