
import json
import os
import datetime
from datetime import timedelta

STATUS_FILE = "circuit_breaker_status.json"

class CircuitBreaker:
    def __init__(self, output_dir):
        self.file_path = os.path.join(output_dir, STATUS_FILE)
        self.state = "NORMAL" # NORMAL, OPEN (Halted), RECOVERY (Testing)
        self.trigger_date = None
        self.cooldown_days = 10 # Default cooling period
        self.last_dd = 0.0
        self.load_state()

    def load_state(self):
        if os.path.exists(self.file_path):
            try:
                with open(self.file_path, 'r') as f:
                    data = json.load(f)
                    self.state = data.get('state', 'NORMAL')
                    self.trigger_date = data.get('trigger_date')
                    self.last_dd = data.get('last_dd', 0.0)
            except:
                self.reset()
        else:
            self.reset()

    def save_status(self):
        data = {
            'state': self.state,
            'trigger_date': self.trigger_date,
            'last_dd': self.last_dd,
            'updated_at': str(datetime.datetime.now())
        }
        try:
            from atomic_file_ops import atomic_save_json
            atomic_save_json(self.file_path, data)
        except Exception as e:
            print(f"[CircuitBreaker] Save failed: {e}")
    
    def save_state(self):
        """Alias for save_status() - maintains backward compatibility"""
        return self.save_status()

    def reset(self):
        self.state = "NORMAL"
        self.trigger_date = None
        self.last_dd = 0.0
        self.save_status()

    def check_market_allowance(self, current_dd, market_regime_bull):
        """
        Main logic gate.
        Returns: (allowed_exposure_ratio, message)
        """
        today_str = datetime.datetime.now().strftime("%Y-%m-%d")
        
        # 1. Check Trigger (If currently NORMAL)
        if self.state == "NORMAL":
            # Rule: DD > 10% (e.g. -0.12) -> Trigger
            if current_dd < -0.10:
                self.state = "OPEN"
                self.trigger_date = today_str
                self.last_dd = current_dd
                self.save_state()
                return 0.0, f"[CRITICAL] Circuit Breaker ACTIVATED (DD {current_dd*100:.1f}% < -10%). Trading HALTED for {self.cooldown_days} days."
            else:
                return 1.0, "Normal Operation"

        # 2. Check Cooldown (If OPEN)
        if self.state == "OPEN":
            # Calc days passed
            try:
                t_date = datetime.datetime.strptime(self.trigger_date, "%Y-%m-%d")
                curr_date = datetime.datetime.now()
                days_passed = (curr_date - t_date).days
            except:
                days_passed = 0
            
            remaining = self.cooldown_days - days_passed
            
            if days_passed < self.cooldown_days:
                return 0.0, f"[HALTED] Cooling down ({remaining} days left). Last DD: {self.last_dd*100:.1f}%"
            
            # Cooldown over, Check Recovery Conditions
            if current_dd > -0.05 and market_regime_bull:
                 self.state = "RECOVERY"
                 self.save_state()
                 return 0.5, "[RECOVERY] Cooldown finished & Market stabilized. Testing entry (50% Exposure)."
            else:
                 # Extend wait
                 return 0.0, f"[HALTED] Cooldown finished but Conditions not met (DD {current_dd*100:.1f}%, Bull: {market_regime_bull}). Waiting..."

        # 3. Check Recovery (If RECOVERY)
        if self.state == "RECOVERY":
            if current_dd > -0.03 and market_regime_bull:
                self.reset() # Back to NORMAL
                return 1.0, "[NORMAL] System fully recovered."
            elif current_dd < -0.08:
                # Relapse
                self.state = "OPEN"
                self.trigger_date = today_str
                self.save_state()
                return 0.0, "[CRITICAL] Relapse detected during Recovery. Breaker Re-Opened."
            else:
                return 0.5, "[RECOVERY] Cautious trading (50% Exposure)."

        return 1.0, "Unknown State (Defaulting to Normal)"

