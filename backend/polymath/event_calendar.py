# -*- coding: utf-8 -*-
"""
Event Calendar V20
==================
Tracks market events (FOMC, earnings, options expiry) for risk management.
"""

import pandas as pd
from datetime import datetime, timedelta
from typing import List, Dict, Tuple
from dataclasses import dataclass

@dataclass
class MarketEvent:
    date: datetime
    event_type: str  # FOMC, EARNINGS, OPEX, MACRO
    description: str
    impact_level: int  # 1-3

class EventCalendar:
    
    # Known recurring events (approximate)
    FOMC_DATES_2026 = [
        "2026-01-28", "2026-03-18", "2026-05-06", "2026-06-17",
        "2026-07-29", "2026-09-16", "2026-11-04", "2026-12-16"
    ]
    
    # Options expiry (3rd Friday of each month)
    
    def __init__(self, json_path: str = "market_events.json"):
        self.events = []
        self.json_path = json_path
        self._load_events()
        
    def _load_events(self):
        """Load market events from JSON file."""
        import json
        from pathlib import Path
        
        path = Path(self.json_path)
        if not path.exists():
            # Fallback to empty list or basic heuristics if needed
            print(f"[EventCalendar] Warning: {self.json_path} not found. No events loaded.")
            return

        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                
            for item in data:
                self.events.append(MarketEvent(
                    date=datetime.strptime(item['date'], "%Y-%m-%d"),
                    event_type=item['event_type'],
                    description=item['description'],
                    impact_level=item['impact_level']
                ))
            print(f"[EventCalendar] Loaded {len(self.events)} events from {self.json_path}")
            
        except Exception as e:
            print(f"[EventCalendar] Error loading events: {e}")
            
    def get_upcoming_events(self, days_ahead: int = 7) -> List[MarketEvent]:
        """Get events in the next N days."""
        now = datetime.now()
        future = now + timedelta(days=days_ahead)
        
        return [e for e in self.events if now <= e.date <= future]
        
    def get_risk_adjustment(self, days_ahead: int = 5) -> Tuple[float, List[str]]:
        """
        Calculate risk adjustment based on upcoming events.
        Returns (adjustment_factor, reasons)
        0.0 = no adjustment
        0.1 = reduce risk by 10%
        """
        events = self.get_upcoming_events(days_ahead)
        
        if not events:
            return 0.0, []
            
        total_impact = sum(e.impact_level for e in events)
        reasons = [f"{e.event_type}: {e.description} ({e.date.strftime('%Y-%m-%d')})" for e in events]
        
        # Scale adjustment
        if total_impact >= 6:
            adjustment = 0.20  # High event density
        elif total_impact >= 3:
            adjustment = 0.10
        else:
            adjustment = 0.05
            
        return adjustment, reasons
        
    def should_delay_entry(self, days_ahead: int = 2) -> Tuple[bool, str]:
        """Check if new entries should be delayed due to imminent events."""
        events = self.get_upcoming_events(days_ahead)
        
        high_impact = [e for e in events if e.impact_level >= 3]
        
        if high_impact:
            return True, f"High-impact event: {high_impact[0].description}"
            
        return False, ""
        
    def add_earnings_event(self, ticker: str, date: datetime):
        """Add earnings event for a specific ticker."""
        self.events.append(MarketEvent(
            date=date,
            event_type="EARNINGS",
            description=f"{ticker} Earnings",
            impact_level=2
        ))
