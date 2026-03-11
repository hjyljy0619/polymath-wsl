import os
from pathlib import Path

# === Part 4: Arts, Futures & Lenses (통합) ===
# User Requirement: Include "Academic Guides (Lenses)" mentioned earlier.
# Strategy: Combine deep knowledge of Arts/Futures with the 'Lens' framework.

LIBRARY_DIR_ART = Path("data/library/part4_arts_futures")
LIBRARY_DIR_ART.mkdir(parents=True, exist_ok=True)

# LENSES_DIR is where we stored the "Cheat Sheets" (1-2 pages each)
LENSES_DIR = Path("data/lenses") 

KNOWLEDGE_ART = {
    "Future_Studies.md": """# Future Studies (미래학)
## 1. Forecasting Methods
- **Delphi Method**: Expert consensus via iterative questionnaires.
- **Scenario Planning**: Best case, Worst case, Most likely case.
- **Backcasting**: Working backward from a desired future to the present.

## 2. Megatrends (2025-2035)
- **Aging Society**: Demographic cliff, Silver economy.
- **Climate Crisis**: Energy transition, ESG, Carbon tax.
- **AI Singularity**: AGI, Post-labor economy, Universal Basic Income (UBI).

## 3. Systems Thinking
- **Feedback Loops**: Reinforcing (Exponential growth) vs Balancing (Stabilization).
- **Black Swans**: High impact, low probability events (Taleb).
""",

    "Arts_Creativity.md": """# Arts & Creativity (예술과 창의성)
## 1. Creative Process
- **Divergent Thinking**: Generating many ideas.
- **Convergent Thinking**: Selecting the best idea.
- **Flow State**: Optimal experience challenge/skill balance (Csikszentmihalyi).

## 2. Design Thinking
- **Empathize -> Define -> Ideate -> Prototype -> Test**.
- **Human-Centric**: Solving problems for people, not just tech.

## 3. Aesthetics
- **Golden Ratio (Phi)**: 1.618. Found in nature and art.
- **Minimalism**: "Less is more." Removing the non-essential.
- **Wabi-Sabi**: Beauty in imperfection and transience.
""",

    "Complexity_Science.md": """# Complexity Science (복잡계 과학)
## 1. Emergence
- **The Whole > Sum of Parts**: Properties that arise from interaction (e.g., Consciousness from neurons, Market crash from traders).
- **Self-Organization**: Spontaneous order without central control.

## 2. Network Theory
- **Small World**: Six degrees of separation.
- **Scale-Free Networks**: Hubs (Power law distribution, 80/20 rule).
- **Robustness vs Fragility**: Efficient but prone to cascading failure (e.g., Supply chains).

## 3. Chaos Theory
- **Butterfly Effect**: Sensitive dependence on initial conditions.
- **Attractors**: States toward which a system tends to evolve.
"""
}

def generate():
    print(f"Constructing Deep Library Part 4 (Arts/Futures) in {LIBRARY_DIR_ART}...")
    for filename, content in KNOWLEDGE_ART.items():
        path = LIBRARY_DIR_ART / filename
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        print(f" - [Saved] {filename}")
    
    print("\n[Verification] Checking Lenses (Guides)...")
    lens_count = len(list(LENSES_DIR.glob("*.md")))
    print(f" - Found {lens_count} existing 'Lens' files in {LENSES_DIR}. (These will be used as Cognitive Guides)")
    
    print("Part 4 & Lenses Integration Complete.")

if __name__ == "__main__":
    generate()
