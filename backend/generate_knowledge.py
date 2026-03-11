import os
from pathlib import Path

# 데이터 저장 경로
LENS_DIR = Path("data/lenses")
LENS_DIR.mkdir(parents=True, exist_ok=True)

# 학문별 핵심 지식 데이터베이스
KNOWLEDGE_BASE = {
    "mathematics.md": """# Mathematics (수학)
## Core Principles
1. **Abstraction & Logic**: The study of quantity, structure, space, and change.
2. **Axiomatic Systems**: Reasoning from self-evident truths (axioms) to theorems.
3. **Category Theory**: The study of mathematical structures and their relationships (abstraction of abstraction).

## Key Concepts
- **Calculus**: Rate of change (differentiation) and accumulation (integration).
- **Linear Algebra**: Vectors, spaces, and transformations.
- **Topology**: Properties preserved under continuous deformations.
- **Game Theory**: Mathematical modeling of strategic interaction.

## Cognitive Lens
- "Isolate the variable."
- "Look for invariance under transformation."
- "Prove by induction or contradiction."
""",

    "physics.md": """# Physics (물리학)
## Core Principles
1. **First Principles**: Breaking down problems to fundamental truths.
2. **Conservation Laws**: Energy, momentum, and charge are conserved.
3. **Entropy**: Disorder in a closed system always increases (2nd Law of Thermodynamics).
4. **Relativity & Quantum Mechanics**: The macro is relative; the micro is probabilistic.

## Key Concepts
- **Standard Model**: Fundamental particles and forces.
- **Thermodynamics**: Heat, work, and energy transfer.
- **Superposition**: Existing in multiple states until observed.

## Cognitive Lens
- "What are the boundary conditions?"
- "Follow the energy."
- "Consider the extreme limits (0 or infinity)."
""",

    "law.md": """# Law (법학)
## Core Principles
1. **Rule of Law**: No one is above the law.
2. **Due Process**: Fair treatment through the normal judicial system.
3. **Justice**: Distributive (fair share), Retributive (punishment), Restorative (repair).

## Key Concepts
- **Torts**: Civil wrongs causing harm.
- **Contracts**: Enforceable agreements.
- **Constitutional Rights**: Fundamental liberties.
- **Precedent (Stare Decisis)**: Standing by things decided.

## Cognitive Lens
- "Cui bono? (Who benefits?)"
- "Balance conflicting rights."
- "Look for loop-holes and edge cases in the definitions."
""",

    "geography.md": """# Geography (지리학)
## Core Principles
1. **Space & Place**: Location vs. Meaning attached to location.
2. **Human-Environment Interaction**: Adaptation, modification, dependency.
3. **Scale**: Local, regional, global perspectives.

## Key Concepts
- **GIS (Geographic Information Systems)**: Spatial data analysis.
- **Geopolitics**: Influence of geography on politics.
- **Urbanization**: Migration to cities.

## Cognitive Lens
- "Location, Location, Location."
- "How does the terrain shape the culture?"
- "Map the flows (people, goods, ideas)."
""",

    "pe.md": """# Physical Education & Sports Science (체육)
## Core Principles
1. **Kinesiology**: Study of human movement.
2. **Exercise Physiology**: Body's response to physical stress.
3. **Motor Learning**: How we learn movement skills.

## Key Concepts
- **Aerobic vs Anaerobic**: Oxygen usage in energy production.
- **Periodization**: Structured training cycles.
- **Psychology of Performance**: Flow state, resilience.

## Cognitive Lens
- "Practice makes permanent."
- "Rest is part of training."
- "Optimize biomechanical efficiency."
""",

    "music.md": """# Music (음악)
## Core Principles
1. **Harmony & Dissonance**: Tension and release.
2. **Rhythm & Tempo**: Organization of time.
3. **Timbre**: The 'color' or quality of sound.

## Key Concepts
- **Music Theory**: Scales, chords, progressions.
- **Counterpoint**: Interwoven independent melodies.
- **Acoustics**: Physics of sound.

## Cognitive Lens
- "Listen to the silence between notes."
- "Find the rhythm in the chaos."
- "Structure time purposefully."
""",

    "art.md": """# Art & Design (미술)
## Core Principles
1. **Composition**: Arrangement of visual elements.
2. **Color Theory**: Emotion and perception through color.
3. **Semiotics**: Study of signs and symbols.

## Key Concepts
- **Perspective**: Creating depth.
- **Golden Ratio**: Aesthetically pleasing proportions.
- **Minimalism**: Less is more.

## Cognitive Lens
- "Defamiliarization (Make it strange)."
- "Form follows function (or emotion)."
- "Negative space is as important as positive space."
""",

    "philosophy.md": """# Philosophy (철학)
## Core Principles
1. **Epistemology**: What do we know? How do we know it?
2. **Ontology**: What exists? What is the nature of being?
3. **Ethics**: What is the right thing to do? (Utilitarianism, Deontology, Virtue Ethics)

## Key Concepts
- **Dialectic**: Thesis, Antithesis, Synthesis.
- **Existentialism**: Existence precedes essence.
- **Phenomenology**: Study of conscious experience.

## Cognitive Lens
- "Question the premise."
- "What is the definition of X?"
- "Is this necessary or contingent?"
""",

    "statistics.md": """# Statistics (통계학)
## Core Principles
1. **Uncertainty & Probability**: Quantifying the unknown.
2. **Sampling & Inference**: Learning about the whole from a part.
3. **Correlation vs Causation**: Association does not imply causality.

## Key Concepts
- **Central Limit Theorem**: Averages tend to be normal.
- **Hypothesis Testing**: P-values, confidence intervals.
- **Bayesian Inference**: Updating beliefs with new evidence.

## Cognitive Lens
- "What is the base rate?"
- "Is the sample biased?"
- "Distinguish signal from noise."
""",

    "earth_science.md": """# Earth Science (지구과학)
## Core Principles
1. **Uniformitarianism**: The present is the key to the past.
2. **Plate Tectonics**: Earth's crust is in motion.
3. **Systems Thinking**: Atmosphere, Hydrosphere, Lithosphere, Biosphere interaction.

## Key Concepts
- **Climate Change**: Long-term shifts in weather.
- **Geologic Time**: Deep time perspective.
- **Rock Cycle**: Igneous, Sedimentary, Metamorphic.

## Cognitive Lens
- "Think in Deep Time (millions of years)."
- "Everything flows (cycles)."
- "Feedback loops stabilize or destabilize the system."
""",

    "biology.md": """# Biology (생물학)
## Core Principles
1. **Evolution by Natural Selection**: Survival of the fittest.
2. **Cell Theory**: All life is made of cells.
3. **Homeostasis**: Maintaining internal stability.

## Key Concepts
- **Genetics (DNA/RNA)**: The code of life.
- **Ecosystems**: Interdependence of organisms.
- **Metabolism**: Energy conversion.

## Cognitive Lens
- "Adapt or die."
- "Form fits function."
- "Competition and cooperation coexist."
""",

    "history.md": """# History (역사학)
## Core Principles
1. **Causality**: Why events happen.
2. **Change & Continuity**: What changes, what stays the same.
3. **Contextualization**: Understanding events in their time/place.

## Key Concepts
- **Historiography**: The study of historical writing.
- **Primary vs Secondary Sources**: Evidence hierarchy.
- **Cyclical vs Linear History**: Views of time.

## Cognitive Lens
- "History doesn't repeat, but it rhymes."
- "Who tells the story? (Bias)"
- "Learn from past mistakes."
""",

    "neuroscience.md": """# Neuroscience (뇌과학)
## Core Principles
1. **Neuroplasticity**: The brain changes with experience.
2. **Localization vs Network**: Specific functions vs distributed processing.
3. **Excitatory/Inhibitory Balance**: Neural firing control.

## Key Concepts
- **Synapse**: Connection between neurons.
- **Neurotransmitters**: Chemical messengers (Dopamine, Serotonin).
- **Prefrontal Cortex**: Executive function/planning.

## Cognitive Lens
- "Neurons that fire together, wire together."
- "The brain predicts reality, it doesn't just receive it."
- "Emotion drives decision making."
""",

    "medicine.md": """# Medicine (의학)
## Core Principles
1. **Primum non nocere**: First, do no harm.
2. **Evidence-Based Medicine**: Clinical expertise + Research evidence.
3. **Diagnosis & Prognosis**: Identifying cause and predicting outcome.

## Key Concepts
- **Immunology**: Body's defense system.
- **Epidemiology**: Patterns of disease in populations.
- **Placebo Effect**: Mind-body connection.

## Cognitive Lens
- "Treat the patient, not the lab result."
- "Prevention is better than cure."
- "Differential diagnosis (Rule out life-threatening first)."
""",

    "archaeology.md": """# Archaeology (고고학)
## Core Principles
1. **Stratigraphy**: Layers of time (older is deeper).
2. **Context**: An artifact without context is useless.
3. **Material Culture**: Objects reflect behavior, belief, and social structure.

## Key Concepts
- **Excavation**: Systematic uncovering.
- **Carbon Dating**: Absolute dating method.
- **Cultural Evolution**: Development of societies.

## Cognitive Lens
- "What is left behind tells the truth."
- "Absence of evidence is not evidence of absence."
- "Reconstruct the daily life."
""",

    "management.md": """# Management & Business (경영학)
## Core Principles
1. **Value Creation**: Solving problems for customers.
2. **Efficiency vs Effectiveness**: Doing things right vs doing the right things.
3. **Strategy**: Plan to achieve long-term goals under uncertainty.

## Key Concepts
- **SWOT Analysis**: Strengths, Weaknesses, Opportunities, Threats.
- **Organizational Behavior**: How people act in groups.
- **Marketing**: Understanding and influencing needs.

## Cognitive Lens
- "What is the bottleneck?"
- "Innovate or evaporate."
- "Culture eats strategy for breakfast."
""",

    "economics.md": """# Economics (경제학)
## Core Principles
1. **Scarcity**: Unlimited wants, limited resources.
2. **Incentives**: People respond to rewards/punishments.
3. **Opportunity Cost**: The value of the next best alternative.

## Key Concepts
- **Supply & Demand**: Market equilibrium.
- **Game Theory**: Strategic decision making.
- **Behavioral Economics**: Psychology in economic decisions (Irrationality).

## Cognitive Lens
- "There is no such thing as a free lunch."
- "Think at the margin."
- "Consider unintended consequences."
""",

    "public_admin.md": """# Public Administration (행정학)
## Core Principles
1. **Public Interest**: Serving the common good.
2. **Bureaucracy**: Structure, hierarchy, rules (Weber).
3. **Accountability**: Responsibility to the public/elected officials.

## Key Concepts
- **Policy Cycle**: Agenda -> Formulation -> Implementation -> Evaluation.
- **Governance**: Multi-stakeholder decision making.
- **Equity vs Efficiency**: Fairness vs Cost-effectiveness.

## Cognitive Lens
- "Red tape vs Due process."
- "Implementation is the graveyard of policy."
- "Serve the citizen."
""",

    "politics.md": """# Political Science (정치외교학)
## Core Principles
1. **Power**: Who gets what, when, and how.
2. **Sovereignty**: Authority of a state to govern itself.
3. **Legitimacy**: Right and acceptance of authority.

## Key Concepts
- **Realism vs Liberalism** (IR): Power/Anarchy vs Cooperation/Institutions.
- **Democracy**: Rule by the people.
- **Ideology**: Set of beliefs (Conservation, Liberalism, Socialism).

## Cognitive Lens
- "Politics is the art of the possible."
- "Follow the power dynamics."
- "The personal is political."
""",

    "accounting.md": """# Accounting (회계학)
## Core Principles
1. **Dual Aspect (Double Entry)**: Assets = Liabilities + Equity.
2. **Accrual Basis**: Record when happened, not when cash moved.
3. **Consistency & Materiality**: Uniformity and significance.

## Key Concepts
- **Financial Statements**: Balance Sheet, Income Statement, Cash Flow.
- **Auditing**: Verification of accuracy.
- **Cost Accounting**: Internal analysis for decision making.

## Cognitive Lens
- "Follow the money."
- "Does it balance?"
- "Assets put money in, Liabilities take money out."
""",

    "anthropology.md": """# Anthropology (인류학)
## Core Principles
1. **Cultural Relativism**: Understanding culture on its own terms.
2. **Holism**: Looking at the whole picture of human life.
3. **Participant Observation**: Learning by doing/living with.

## Key Concepts
- **Ethnography**: Writing about people.
- **Kinship**: Social relation systems.
- **Ritual**: Symbolic actions.

## Cognitive Lens
- "Make the strange familiar, and the familiar strange."
- "Culture is the lens through which we see reality."
- "Look for the thick description."
""",

    "chemistry.md": """# Chemistry (화학)
## Core Principles
1. **Atomic Theory**: Matter is made of atoms.
2. **Chemical Bonding**: Covalent, Ionic, Metallic bonds.
3. **Reactions**: Rearrangement of atoms (Conservation of Mass).

## Key Concepts
- **Periodic Table**: Organization of elements.
- **Thermodynamics in Reactions**: Enthalpy, Entropy, Gibbs Free Energy.
- **Kinetics**: Rate of reactions.

## Cognitive Lens
- "Structure determines properties."
- "It's all about electron flow."
- "Balance the equation."
""",

    "astronomy.md": """# Astronomy & Astrophysics (천문/천체물리)
## Core Principles
1. **Universal Laws**: Physics works the same everywhere.
2. **Cosmological Principle**: Universe is homogeneous and isotropic.
3. **Stellar Evolution**: Life cycle of stars.

## Key Concepts
- **Big Bang**: Origin of the universe.
- **Black Holes**: Gravity so strong light cannot escape.
- **Dark Matter/Energy**: Invisible mass/energy driving expansion.

## Cognitive Lens
- "We are stardust."
- "Look up and realize how small we are (Cosmic Perspective)."
- "Light is a time machine."
""",

    "computer_science.md": """# Computer Science (컴퓨터공학)
## Core Principles
1. **Algorithm**: Step-by-step procedure for calculation.
2. **Abstraction**: Hiding complexity.
3. **Computability & Complexity**: What can be solved, and how fast? (P vs NP).

## Key Concepts
- **Data Structures**: Organizing data (Arrays, Trees, Graphs).
- **Operating Systems**: Resource management.
- **Networking**: Communication protocols.

## Cognitive Lens
- "Garbage In, Garbage Out."
- "Optimize for the bottleneck."
- "Divide and conquer."
""",

    "software_engineering.md": """# Software Engineering (소프트웨어공학)
## Core Principles
1. **SDLC**: Software Development Life Cycle.
2. **Modularity**: High cohesion, low coupling.
3. **Maintainability**: Code is read more than written.

## Key Concepts
- **Design Patterns**: Reusable solutions (Singleton, Factory, Observer).
- **Testing**: Unit, Integration, System.
- **Agile/DevOps**: Iterative development and operations.

## Cognitive Lens
- "Don't Repeat Yourself (DRY)."
- "Keep It Simple, Stupid (KISS)."
- "Premature optimization is the root of all evil."
""",

    "ai.md": """# Artificial Intelligence (인공지능)
## Core Principles
1. **Learning from Data**: Generalizing from examples.
2. **Representation**: How knowledge is stored.
3. **Optimization**: Minimizing error / Maximizing reward.

## Key Concepts
- **Neural Networks**: Biologically inspired layers.
- **Reinforcement Learning**: Learning by trial and error.
- **NLP**: Understanding human language.

## Cognitive Lens
- "Is it overfitting (memorizing) or generalizing?"
- "The alignment problem (Does it do what we intend?)."
- "Intelligence is prediction."
""",

    "data_science.md": """# Data Science (데이터과학)
## Core Principles
1. **Data driven decision making**: Evidence over intuition.
2. **Data Cleaning**: 80% of the work is preparation.
3. **Visualization**: Trying to see the story in the numbers.

## Key Concepts
- **Big Data**: Volume, Velocity, Variety.
- **Machine Learning**: Predictive modeling.
- **Ethics of Data**: Privacy, Bias.

## Cognitive Lens
- "Correlation is not causation."
- "Visualize before you model."
- "What is the source of truth?"
""",

    "engineering.md": """# Engineering (공학 - General)
## Core Principles
1. **Problem Solving**: Apply science to practical problems.
2. **Constraints**: Budget, Time, Materials, Physics.
3. **Trade-offs**: You can't have it all (Fast, Good, Cheap - pick two).

## Key Concepts
- **Systems Engineering**: Managing complex systems.
- **Feedback Control**: PID controllers.
- **Safety Factor**: Designing for failure.

## Cognitive Lens
- "Design for failure."
- "Measure twice, cut once."
- "If it ain't broke, improve it anyway (Kaizen)."
""",

    "agriculture.md": """# Agriculture & Fisheries (농수산학)
## Core Principles
1. **Sustainability**: Meeting needs without compromising future.
2. **Selective Breeding/GMO**: Modifying genetics for yield.
3. **Ecosystem Management**: Soil health, water quality.

## Key Concepts
- **Food Security**: Access to sufficient food.
- **Aquaculture**: Farming in water.
- **Precision Agriculture**: Using tech to optimize farming.

## Cognitive Lens
- "You reap what you sow."
- "Respect the cycles of nature."
- "Feed the world."
""",

    "performing_arts.md": """# Performing Arts (공연예술)
## Core Principles
1. **Presence**: Being in the moment.
2. **Ensemble**: Working together as one.
3. **Catharsis**: Emotional release for audience.

## Key Concepts
- **Improvisation**: Creating in the moment.
- **Mise-en-scène**: Staging/Design.
- **The Fourth Wall**: Imaginary barrier between actors/audience.

## Cognitive Lens
- "The show must go on."
- "Listen and react."
- "Suspension of disbelief."
""",

    "bio_tech.md": """# Bio-Tech (바이오/생명공학)
## Core Principles
1. **Engineering Life**: Modifying biological systems for useful purposes.
2. **Ethics (Bioethics)**: Playing God?
3. **Convergence**: Bio + IT + Nanotech.

## Key Concepts
- **CRISPR**: Gene editing.
- **Synthetic Biology**: Designing new biological parts.
- **Biopharmaceuticals**: Drugs from biological sources.

## Cognitive Lens
- "Life is code (DNA)."
- "Hack the biology."
- "Innovate with responsibility."
""",

    "linguistics.md": """# Linguistics (언어학)
## Core Principles
1. **Arbitrariness**: No natural link between sound and meaning.
2. **Productivity**: Infinite sentences from finite rules.
3. **Duality of Patterning**: Phonemes -> Morphemes.

## Key Concepts
- **Syntax**: Sentence structure.
- **Semantics**: Meaning.
- **Pragmatics**: Contextual use.
- **Sapir-Whorf Hypothesis**: Language shapes thought.

## Cognitive Lens
- "Language is the limit of my world."
- "Context is king."
- " communication is encoding and decoding."
"""
}

def generate_files():
    print(f"Generating {len(KNOWLEDGE_BASE)} knowledge files in {LENS_DIR.absolute()}...")
    for filename, content in KNOWLEDGE_BASE.items():
        file_path = LENS_DIR / filename
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(content)
        print(f" - Created: {filename}")
    print("All files generated successfully!")

if __name__ == "__main__":
    generate_files()
