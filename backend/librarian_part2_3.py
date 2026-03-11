import os
from pathlib import Path

# === Part 2 & 3: 자연과학 & 공학/기술 ===
# User Requirement: Deep knowledge, useful for investment (Stats, Data)
# Strategy: High-density summaries of core scientific principles.

LIBRARY_DIR_SCI = Path("data/library/part2_science")
LIBRARY_DIR_ENG = Path("data/library/part3_engineering")

LIBRARY_DIR_SCI.mkdir(parents=True, exist_ok=True)
LIBRARY_DIR_ENG.mkdir(parents=True, exist_ok=True)

# === Natural Sciences ===
KNOWLEDGE_SCI = {
    "Physics_Modern.md": """# Modern Physics (현대 물리학)
## 1. Quantum Mechanics
- **Wave-Particle Duality**: Matter exhibits both wave and particle properties.
- **Uncertainty Principle (Heisenberg)**: Cannot know position and momentum simultaneously with precision.
- **Quantum Entanglement**: Instantaneous correlation between particles at a distance.

## 2. Relativity
- **Special Relativity**: Time dilation, Length contraction. E=mc^2.
- **General Relativity**: Gravity is the curvature of spacetime.

## 3. Statistical Mechanics
- **Entropy**: Measure of disorder (microstates). S = k*log(W).
- **Boltzmann Distribution**: Probability of a state depends on energy and temperature.
""",

    "Mathematics_Probability.md": """# Probability & Statistics (확률과 통계 - for Finance)
## 1. Probability Theory
- **Bayes' Theorem**: P(A|B) = P(B|A) * P(A) / P(B). Updating beliefs.
- **Law of Large Numbers**: Avg of results converges to expected value.
- **Central Limit Theorem**: Sum of independent variables tends to Normal Dist.

## 2. Statistical Inference
- **Hypothesis Testing**: Null hypothesis, P-value, Significance level.
- **Correlation**: Pearson, Spearman. (Linear vs Monotonic).
- **Regression**: OLS (Ordinary Least Squares). R-squared.

## 3. Stochastic Processes
- **Random Walk**: Brownian motion. Basis of stock price modeling.
- **Markov Chain**: Future state depends only on current state.
- **Monte Carlo Simulation**: Estimating outcomes via random sampling.
""",

    "Neuroscience_Decision.md": """# Neuroscience of Decision Making (뇌과학과 의사결정)
## 1. Brain Areas
- **Prefrontal Cortex (PFC)**: Executive function, planning, impulse control.
- **Amygdala**: Fear processing, emotional memory. (The "Panic" button).
- **Nucleus Accumbens**: Reward processing, dopamine release. (The "Greed" button).

## 2. Neurotransmitters
- **Dopamine**: Prediction error signal. Drives motivation/craving.
- **Serotonin**: Mood regulation, risk aversion.
- **Cortisol**: Stress hormone, impairs risk assessment.

## 3. Decision Flaws
- **Temporal Discounting**: Valuing immediate rewards over larger future ones.
- **Somatic Marker Hypothesis**: Emotions guide (or bias) decision making.
"""
}

# === Engineering & Tech ===
KNOWLEDGE_ENG = {
    "ComputerScience_Algo.md": """# Computer Science Algorithms (알고리즘)
## 1. Complexity
- **Big O Notation**: Time/Space complexity. O(1), O(n), O(log n), O(n^2).
- **P vs NP**: Can verify quickly vs Can solve quickly.

## 2. Data Structures
- **Hash Map**: O(1) lookup. Key-Value pairs.
- **Graph**: Nodes and Edges. BFS, DFS, Dijkstra.
- **Tree**: Hierarchical data. Binary Search Tree (BST), B-Tree.

## 3. Cryptography (Blockchain basis)
- **Public/Private Key**: Asymmetric encryption (RSA, ECC).
- **Hash Functions**: SHA-256. One-way deterministic mapping.
- **Digital Signatures**: Authentication and Integrity.
""",

    "DataScience_ML.md": """# Data Science & Machine Learning (투자 분석용)
## 1. Data Preprocessing
- **Handling Missing Data**: Imputation vs Deletion.
- **Normalization/Standardization**: Scaling features (Z-score).
- **Feature Engineering**: Creating new variables from raw data.

## 2. Models
- **Supervised**: Regression (Price prediction), Classification (Up/Down).
- **Unsupervised**: Clustering (Customer segment), PCA (Dimensionality reduction).
- **Time Series**: ARIMA, LSTM, Transformer.

## 3. Evaluation
- **Overfitting**: High variance (memorizing noise). Fix: Regularization, Drop-out.
- **Backtesting**: Testing strategy on historical data. Look-ahead bias risk.
- **Sharpe Ratio**: Risk-adjusted return.
""",

    "Blockchain_Crypto.md": """# Blockchain & Crypto Assets (블록체인)
## 1. Distributed Ledger
- **Consensus Mechanisms**: PoW (Energy), PoS (Stake), DPoS.
- **Immutability**: Once written, cannot be changed (Merkle Tree).
- **Decentralization**: No single point of failure.

## 2. Smart Contracts
- **Programmable Money**: Code is Law. Ethereum EVM.
- **DeFi (Decentralized Finance)**: AMM (Uniswap), Lending (Aave).
- **Tokenomics**: Supply schedule, Burn mechanism, Utility.

## 3. Risks
- **51% Attack**: Majority control of hash rate.
- **Oracle Problem**: Getting external real-world data on-chain trustlessly.
- **Regulation**: SEC classification (Security vs Commodity).
"""
}

def generate():
    print(f"Constructing Deep Library Part 2 (Science) in {LIBRARY_DIR_SCI}...")
    for filename, content in KNOWLEDGE_SCI.items():
        path = LIBRARY_DIR_SCI / filename
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        print(f" - [Saved] {filename}")

    print(f"Constructing Deep Library Part 3 (Engineering) in {LIBRARY_DIR_ENG}...")
    for filename, content in KNOWLEDGE_ENG.items():
        path = LIBRARY_DIR_ENG / filename
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        print(f" - [Saved] {filename}")

    print("Part 2 & 3 Generation Complete.")

if __name__ == "__main__":
    generate()
