import threading
import time
import os
import datetime
from typing import Callable

class DailyScheduler:
    """
    Background scheduler for Daily Emergence Loop.
    Triggered if DAILY_IDEA_ENABLED=1.
    """
    def __init__(self, maestro):
        self.maestro = maestro
        self.running = False
        self.target_hour = int(os.getenv("DAILY_IDEA_HOUR", 8))
        self.target_minute = int(os.getenv("DAILY_IDEA_MINUTE", 0))
        self.last_run_date = None

    def start(self):
        if os.getenv("DAILY_IDEA_ENABLED", "0") != "1":
            print("[Scheduler] Daily Idea Loop DISABLED (Set DAILY_IDEA_ENABLED=1 to enable)")
            return
        
        self.running = True
        thread = threading.Thread(target=self._loop, daemon=True)
        thread.start()
        print(f"[Scheduler] Started. Target Time: {self.target_hour:02d}:{self.target_minute:02d}")

    def _loop(self):
        while self.running:
            now = datetime.datetime.now()
            
            # Check if time matches (within 1 minute window) AND not run today
            if (now.hour == self.target_hour and 
                now.minute == self.target_minute and 
                self.last_run_date != now.date()):
                
                print("[Scheduler] ⏰ Triggering Daily Emergence Loop...")
                self.run_daily_job()
                self.last_run_date = now.date()
                
            time.sleep(60) # Check every minute

    def run_daily_job(self):
        try:
            # 1. Determine Scope [V7]
            from .market_scope import get_markets_from_env
            markets = get_markets_from_env(default=("KR", "US"))
            print(f"[Scheduler] Running Dual-Market Loop for: {markets}")

            # 2. Loop through Markets
            for mkt in markets:
                print(f"[Scheduler] ==> Processing {mkt} Market Champion...")
                
                # A. Capture v34 Systematic Data [V4/V6]
                from .adapters.screener_adapter import ScreenerAdapter
                from .v34_market_mapper import map_v34_sheet_to_market
                adapter = ScreenerAdapter()
                # Use v34 data if available
                v34_snap = adapter.get_snapshot()

                # B. Capture Integrated Market Snapshot [V6/V7]
                from .market_snapshot import create_market_snapshot, build_market_snapshot_text
                # V7 Strategy: Limit snapshot focus to current loop market + US/KR essentials
                snap = create_market_snapshot(markets=[mkt], include_v34=v34_snap)
                snapshot_text = build_market_snapshot_text(snap)

                # C. Construct Market-Specific Prompt
                focus = os.getenv("DAILY_IDEA_FOCUS", "투자/자산")
                prompt = f"[{mkt} 시장 특화] 오늘의 {focus} 및 시장 기회에 대한 최신 창발적 아이디어를 제안해줘.\n{snapshot_text}"
                
                # D. Execute for this market
                print(f"[Scheduler] Executing Pipeline for {mkt}...")
                response = self.maestro.emergence.generate(
                    prompt, 
                    custom_ctx={"market_snapshot_id": snap["snapshot_id"], "target_market": mkt}
                )
                print(f"[Scheduler] {mkt} Job Complete.")
            
            print("[Scheduler] All market jobs finished.")
            
        except Exception as e:
            print(f"[Scheduler] Job Failed: {e}")

# Integration helper
def init_scheduler(maestro):
    scheduler = DailyScheduler(maestro)
    scheduler.start()
    return scheduler
