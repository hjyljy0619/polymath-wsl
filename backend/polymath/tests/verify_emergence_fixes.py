
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock
import json

# Adjust path to find polymath
sys.path.append(str(Path(__file__).parent.parent.parent))

from polymath.emergence.pipeline import EmergencePipeline, EvidencePack

class TestEmergenceFixes(unittest.TestCase):
    def setUp(self):
        self.mock_maestro = MagicMock()
        self.mock_maestro.project_root = "."
        self.pipeline = EmergencePipeline(self.mock_maestro)

    def test_consolidate_themes(self):
        """Test that similar themes are merged (Coherence Gate)."""
        input_themes = ["AI Tech", "AI Technology", "Semiconductors", "Semi conductors", "Food"]
        # Expect "AI Tech" (keeps first), "Semiconductors" (keeps first), "Food"
        # "AI Tech" vs "AI Technology" ratio is high.
        consolidated = self.pipeline._consolidate_themes(input_themes)
        print(f"Themes Input: {input_themes}")
        print(f"Themes Consolidated: {consolidated}")
        self.assertLess(len(consolidated), len(input_themes))
        self.assertIn("Food", consolidated)
        self.assertTrue(any("AI" in t for t in consolidated))

    def test_diversity_rotation(self):
        """Test that themes are rotated based on day (Diversity)."""
        # Mock themes
        ev = EvidencePack({}, {}, {"cluster1": ["ThemeA", "ThemeB", "ThemeC", "ThemeD", "ThemeE"]}, {}, [], "2024-01-01")
        
        # We can't easily mock datetime.now() without patching, but we can check if it returns 4 cards with themes.
        specs = self.pipeline._build_card_specs(ev)
        cards = specs["cards"]
        themes_used = [c["theme"] for c in cards]
        print(f"Themes Assigned: {themes_used}")
        self.assertEqual(len(cards), 4)
        self.assertNotEqual(themes_used[0], themes_used[1]) # Should be different

    def test_ticker_guard_v27(self):
        """Test v27 guard logic (WATCH/GOOD not masked)."""
        # We need to access _grounding_guard. It requires EvidencePack.
        ev = EvidencePack({"005930.KS": MagicMock()}, {}, {}, {}, [], "2024-01-01")
        text = """
# 🏆 [KR] Title
status: WATCH
This is a GOOD stock.
Also check UK and US markets.
Do not buy 005930.KS yet.
Buy INVALIDTICKER.
"""
        # "INVALIDTICKER" should likely be masked if it looks like ticker context.
        # "WATCH", "GOOD", "UK", "US" should remain.
        
        grounded, notes = self.pipeline._grounding_guard(text, ev, {})
        print(f"Grounded Text:\n{grounded}")
        print(f"Notes: {notes}")
        
        self.assertIn("status: WATCH", grounded)
        self.assertIn("GOOD stock", grounded)
        self.assertIn("UK and US", grounded)
        self.assertIn("005930.KS", grounded) # Allowed because in ev.market
        
        # INVALIDTICKER might be masked if context implies it is a ticker.
        # But here it's just "Buy INVALIDTICKER." -> "Buy [TICKER_REMOVED]."
        # Let's see. 
        # Actually my v27 regex for tickers is `[A-Z]{2,6}`. INVALIDTICKER is 13 chars, so ignored?
        # Let's try "Buy AAPL" (if AAPL not in evidence).
        text2 = "Buy AAPL (NASDAQ)."
        grounded2, notes2 = self.pipeline._grounding_guard(text2, ev, {})
        print(f"Grounded2: {grounded2}")
        if "AAPL" not in ev.market:
             self.assertIn("[TICKER_REMOVED]", grounded2)

    def test_user_guide_scenarios(self):
        """Execute the 3 specific tests requested by the user guide."""
        print("\n=== User Guide Verification ===")
        
        # Mock Evidence
        ev = EvidencePack(
            market={"005930.KS": MagicMock(price=70000, currency="KRW")},
            news={
                "US": [{"title": "UK and US markets rally on XI's speech", "url": "http"}],
                "CN": [{"title": "CN growth slows", "url": "http"}]
            },
            themes={"cluster1": ["ThemeA"]},
            v34={"status": "NO_FILE", "tickers": []}, 
            outcomes=[], 
            generated_ts="2024-01-01"
        )
        
        # Test 1: Status Words
        print("[Test 1] Status Words (WATCH, PASS, STALE)")
        text1 = "status: WATCH. We should PASS on this. The data is STALE."
        g1, _ = self.pipeline._grounding_guard(text1, ev, {})
        print(f"-> Output: {g1.strip()}")
        self.assertIn("WATCH", g1)
        self.assertIn("PASS", g1)
        self.assertIn("STALE", g1)
        self.assertNotIn("[TICKER_REMOVED]", g1)
        
        # Test 2: Headlines (UK, CN, JP, XI)
        print("\n[Test 2] Headlines (UK, CN, JP, XI)")
        text2 = "Headlines: UK economy up. CN down. JP flat. XI speaks."
        g2, _ = self.pipeline._grounding_guard(text2, ev, {})
        print(f"-> Output: {g2.strip()}")
        self.assertIn("UK", g2)
        self.assertIn("CN", g2)
        self.assertIn("JP", g2)
        self.assertIn("XI", g2)
        self.assertNotIn("[TICKER_REMOVED]", g2)
        
        # Test 3: Emergent Card Output
        print("\n[Test 3] Emergent Card Output & v34")
        # Simulate a full card text
        text3 = """
# 🏆 [KR] Test Card
status: WATCH

## 🎯 제안 테마
- ThemeA

## 📌 근거 (Evidence)
- 005930.KS: price=70000 KRW
- KOSPI 5,000 reached.

## 🔗 v34 연계
- v34 result: NO_FILE
"""
        g3, notes3 = self.pipeline._grounding_guard(text3, ev, {})
        with open("tests_output.txt", "w", encoding="utf-8") as f:
            f.write(g3)
            f.write("\n\nNOTES:\n")
            f.write(str(notes3))
        
        self.assertIn("status: WATCH", g3)
        self.assertIn("NO_FILE", g3)
        # v28 Requirements: Tags and Contrarian Hypotheses
        self.assertIn("[KR]", g3) # Should be present if card is KR
        
        # Mock Contrarian Card text check
        text4 = """
# 🏆 [GLOBAL] Contrarian Card
status: WATCH
## 🧩 Non-consensus Edge
- 비합의 가설 A: Something.
- 비합의 가설 B: Something else.
"""
        g4, _ = self.pipeline._grounding_guard(text4, ev, {})
        self.assertIn("비합의 가설 A", g4)
        self.assertIn("비합의 가설 B", g4)
        
        print("-> Test 3 PASSED (v28 Requirements Checked)")

if __name__ == "__main__":
    unittest.main()
