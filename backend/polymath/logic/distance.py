import random
from typing import List, Dict, Set, Optional
from dataclasses import dataclass

@dataclass
class Discipline:
    name: str
    category: str
    keywords: List[str]

# 33 Disciplines Definition
DISCIPLINES: List[Discipline] = [
    # Humanities
    Discipline("Philosophy", "Humanities", ["metaphysics", "ontology", "epistemology", "ethics", "logic", "existentialism"]),
    Discipline("History", "Humanities", ["past", "ancient", "war", "civilization", "revolution", "archive"]),
    Discipline("Literature", "Humanities", ["novel", "poetry", "fiction", "narrative", "author", "literary"]),
    Discipline("Theology", "Humanities", ["god", "religion", "faith", "spiritual", "sacred", "divine"]),
    Discipline("Linguistics", "Humanities", ["language", "grammar", "speech", "syntax", "semantics", "phonetics"]),
    Discipline("Art", "Humanities", ["painting", "sculpture", "visual", "aesthetics", "creative", "design"]),
    Discipline("Music", "Humanities", ["sound", "rhythm", "melody", "composition", "harmony", "instrument"]),
    Discipline("Archaeology", "Humanities", ["excavation", "ruins", "artifact", "ancient", "remains", "dating"]),

    # Social Sciences
    Discipline("Psychology", "Social", ["mind", "brain", "behavior", "cognitive", "emotion", "mental"]),
    Discipline("Sociology", "Social", ["society", "culture", "community", "social", "group", "hierarchy"]),
    Discipline("Economics", "Social", ["market", "money", "finance", "trade", "capital", "wealth"]),
    Discipline("Political Science", "Social", ["government", "policy", "power", "democracy", "state", "law"]),
    Discipline("Law", "Social", ["legal", "court", "justice", "rights", "regulation", "statute"]),
    Discipline("Anthropology", "Social", ["human", "culture", "evolution", "tribe", "society", "ethnography"]),
    Discipline("Geography", "Social", ["map", "location", "place", "region", "spatial", "terrain"]),
    Discipline("Education", "Social", ["learning", "school", "teaching", "student", "pedagogy", "curriculum"]),

    # Natural Sciences
    Discipline("Physics", "Natural", ["energy", "matter", "force", "quantum", "gravity", "particles"]),
    Discipline("Chemistry", "Natural", ["element", "molecule", "reaction", "compound", "atom", "organic"]),
    Discipline("Biology", "Natural", ["life", "cell", "organism", "genetics", "evolution", "species"]),
    Discipline("Astronomy", "Natural", ["star", "planet", "galaxy", "universe", "cosmos", "telescope"]),
    Discipline("Earth Science", "Natural", ["geology", "climate", "atmosphere", "ocean", "weather", "environment"]),
    Discipline("Neuroscience", "Natural", ["brain", "neural", "synapse", "nervous", "cortex", "cognitive"]),

    # Formal Sciences
    Discipline("Mathematics", "Formal", ["number", "algebra", "calculus", "geometry", "equation", "proof"]),
    Discipline("Logic", "Formal", ["reasoning", "deduction", "inference", "validity", "argument", "symbolic"]),
    Discipline("Computer Science", "Formal", ["algorithm", "code", "software", "data", "compute", "program"]),
    Discipline("Statistics", "Formal", ["data", "probability", "analysis", "trend", "distribution", "correlation"]),
    Discipline("Systems Theory", "Formal", ["system", "complex", "feedback", "dynamics", "network", "cybernetics"]),

    # Applied Sciences
    Discipline("Engineering", "Applied", ["design", "build", "machinery", "structure", "mechanics", "technology"]),
    Discipline("Medicine", "Applied", ["health", "disease", "treatment", "clinical", "doctor", "therapy"]),
    Discipline("Architecture", "Applied", ["building", "design", "planning", "urban", "construction", "space"]),
    Discipline("Agriculture", "Applied", ["farming", "crop", "food", "soil", "cultivation", "harvest"]),
    Discipline("Management", "Applied", ["business", "strategy", "organization", "leadership", "planning", "corporate"]),
    Discipline("Communication", "Applied", ["media", "journalism", "information", "message", "broadcast", "digital"]),
]

def _calculate_relevance(context: str, discipline: Discipline) -> float:
    """Check how many keywords match the context. Simple heuristic."""
    context_lower = context.lower()
    matches = sum(1 for kw in discipline.keywords if kw in context_lower)
    return matches / len(discipline.keywords) if discipline.keywords else 0.0

def select_distant_disciplines(context: str, k: int = 3) -> List[str]:
    """
    Selects k disciplines using a Distance Gate logic (MMR-like).
    1. Identify 'current' categories based on context.
    2. Prioritize disciplines from 'distant' categories.
    3. Ensure diversity among selected disciplines.
    """
    # 1. Calculate relevance for all disciplines
    scores = {d.name: _calculate_relevance(context, d) for d in DISCIPLINES}
    
    # 2. Identify active categories (where score > 0)
    active_categories = set()
    for d in DISCIPLINES:
        if scores[d.name] > 0:
            active_categories.add(d.category)
            
    # 3. Filter candidates:
    # - Must assume context implies some category if any match found.
    # - If no match found (score 0 for all), active_categories is empty -> all allowed.
    candidates: List[tuple[Discipline, float]] = []
    for d in DISCIPLINES:
        # Penalize if in active category
        penalty = 1.0 if d.category in active_categories else 0.0
        # Diversity score: inverse of relevance + penalty for same category
        # We want LOW relevance, DIFFERENT category.
        # Score = Random check + Category Bonus
        # Base weight: 1.0
        # If in active category: -0.8
        # If high relevance: -0.5 * score
        weight = 1.0
        if d.category in active_categories:
            weight -= 0.8
        if scores[d.name] > 0.0:
            weight -= scores[d.name] * 2.0
            
        candidates.append((d, weight))
        
    # 4. Selection Loop (MMR-lite) WITH ROBUSTNESS
    selected: List[Discipline] = []
    
    # [Robustness] Handle case where validation fails or candidates are empty
    if not candidates:
        # Fallback to random selection if no candidates processed (should not happen with current logic)
        return [d.name for d in random.sample(DISCIPLINES, min(k, len(DISCIPLINES)))]

    for _ in range(k):
        # Sort candidates by weight, add some randomness for diversity
        # [Robustness] Use secure random or controlled jitter
        candidates.sort(key=lambda x: x[1] + random.uniform(-0.15, 0.15), reverse=True)
        
        best_candidate = None
        for cand, weight in candidates:
            if cand in selected:
                continue
                
            # Check diversity against ALREADY selected
            # Penalize if category matches already selected
            is_duplicate_category = any(s.category == cand.category for s in selected)
            
            # [Robustness] Relax constraint if we are running out of options
            if is_duplicate_category and len(selected) < k - 1:
                continue
            
            best_candidate = cand
            break
        
        # Fallback if strict diversity failed (pick best score regardless of category)
        if not best_candidate:
            for cand, weight in candidates:
                if cand not in selected:
                    best_candidate = cand
                    break
        
        if best_candidate:
            selected.append(best_candidate)
            
    return [d.name for d in selected]

if __name__ == "__main__":
    # Simple test
    test_context = "The stock market crashed due to high inflation and government policy."
    print(f"Context: {test_context}")
    print(f"Selected: {select_distant_disciplines(test_context)}")
    
    test_context_2 = "Quantum physics explores the nature of particles and energy."
    print(f"Context: {test_context_2}")
    print(f"Selected: {select_distant_disciplines(test_context_2)}")
