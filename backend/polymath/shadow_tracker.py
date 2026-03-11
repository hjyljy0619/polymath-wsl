# -*- coding: utf-8 -*-
"""
Shadow Tracker V20 Pro
======================
ML-Ready Performance Tracking for Recommended Stocks.

Features:
- Extended schema for feature snapshots (ML training data)
- Unique index to prevent duplicate performance entries
- JSON-safe serialization for complex data types
- Auto-migration for schema upgrades
"""

import pandas as pd
import numpy as np
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional
import json
import sqlite3

# Version for schema migration tracking
SCHEMA_VERSION = 2

class ShadowTracker:
    
    def __init__(self, db_path: str = 'shadow_tracking_v34.db'):
        self.db_path = Path(db_path)
        self._init_db()
        self._migrate_schema()
        
    def _init_db(self):
        """Initialize SQLite database with extended schema."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Recommendations table (Extended for ML)
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS recommendations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                ts_epoch INTEGER,
                ticker TEXT NOT NULL,
                score REAL,
                price_at_rec REAL,
                weight REAL,
                regime TEXT,
                rationale TEXT,
                features_json TEXT,
                scores_json TEXT,
                costs_json TEXT,
                reasons_json TEXT,
                meta_json TEXT,
                version TEXT
            )
        ''')
        
        # Performance tracking table with unique constraint
        # [V22 P0-5] Added horizon column for cleaner multi-horizon queries
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS performance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                rec_id INTEGER NOT NULL,
                track_date TEXT NOT NULL,
                track_epoch INTEGER,
                current_price REAL,
                return_pct REAL,
                mdd_since_rec REAL,
                volatility REAL,
                horizon INTEGER DEFAULT NULL,
                FOREIGN KEY (rec_id) REFERENCES recommendations(id),
                UNIQUE(rec_id, track_date)
            )
        ''')
        
        # Create index for faster lookups
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_rec_timestamp ON recommendations(timestamp)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_perf_rec_id ON performance(rec_id)')
        
        # Schema version table
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS schema_info (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        ''')
        
        conn.commit()
        conn.close()
        
    def _migrate_schema(self):
        """Auto-migrate schema if needed."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Check current version
        cursor.execute("SELECT value FROM schema_info WHERE key='version'")
        row = cursor.fetchone()
        current_version = int(row[0]) if row else 1
        
        if current_version < SCHEMA_VERSION:
            print(f"[ShadowTracker] Migrating schema from v{current_version} to v{SCHEMA_VERSION}")
            
            # Add new columns if they don't exist (safe migration)
            new_columns = [
                ('ts_epoch', 'INTEGER'),
                ('features_json', 'TEXT'),
                ('scores_json', 'TEXT'),
                ('costs_json', 'TEXT'),
                ('reasons_json', 'TEXT'),
                ('meta_json', 'TEXT'),
                ('version', 'TEXT')
            ]
            
            for col_name, col_type in new_columns:
                try:
                    cursor.execute(f"ALTER TABLE recommendations ADD COLUMN {col_name} {col_type}")
                except sqlite3.OperationalError:
                    pass  # Column already exists
            
            # Add performance columns
            perf_columns = [
                ('track_epoch', 'INTEGER'),
                ('mdd_since_rec', 'REAL'),
                ('volatility', 'REAL')
            ]
            
            for col_name, col_type in perf_columns:
                try:
                    cursor.execute(f"ALTER TABLE performance ADD COLUMN {col_name} {col_type}")
                except sqlite3.OperationalError:
                    pass
            
            # Update version
            cursor.execute("INSERT OR REPLACE INTO schema_info (key, value) VALUES ('version', ?)",
                          (str(SCHEMA_VERSION),))
            
            conn.commit()
            print(f"[ShadowTracker] Migration complete.")
            
        conn.close()
        
    def _to_json_safe(self, obj: Any) -> str:
        """Convert object to JSON-safe string."""
        def default_serializer(o):
            if isinstance(o, (pd.Timestamp, datetime)):
                return o.isoformat()
            if isinstance(o, np.integer):
                return int(o)
            if isinstance(o, np.floating):
                return float(o)
            if isinstance(o, np.ndarray):
                return o.tolist()
            if pd.isna(o):
                return None
            return str(o)
        
        try:
            return json.dumps(obj, default=default_serializer, ensure_ascii=False)
        except:
            return json.dumps({})
        
    def log_recommendations(self, 
                           recommendations: List[Dict],
                           features: Optional[Dict[str, Dict]] = None,
                           meta: Optional[Dict] = None) -> List[int]:
        """
        Log new recommendations with full context.
        
        Args:
            recommendations: List of {ticker, score, price, weight, regime, rationale}
            features: Optional dict of {ticker: row_dict} for ML features
            meta: Optional run metadata {run_time, regime, vix, etc.}
            
        Returns:
            List of recommendation IDs
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        rec_ids = []
        now = datetime.now()
        timestamp = now.isoformat()
        ts_epoch = int(now.timestamp())
        
        # Default version (can be overridden per-rec)
        default_version = meta.get('version', 'v34_pro') if meta else 'v34_pro'
        
        meta_json = self._to_json_safe(meta) if meta else '{}'
        
        for rec in recommendations:
            ticker = rec.get('ticker', '')
            # Use per-rec version if available, else default
            version = rec.get('version', default_version)
            
            # Get features for this ticker
            ticker_features = features.get(ticker, {}) if features else {}
            features_json = self._to_json_safe(ticker_features)
            
            # Extract sub-scores if available
            scores_dict = {
                'grand_score': rec.get('score', 0),
                'ai_score': ticker_features.get('AI_Score', 0),
                'quant_score': ticker_features.get('Quant_Score', 0),
                'risk_score': ticker_features.get('Risk_Score', 0)
            }
            scores_json = self._to_json_safe(scores_dict)
            
            # Extract cost assumptions
            costs_dict = {
                'expected_edge': ticker_features.get('Expected_Edge', 0),
                'slippage_bps': ticker_features.get('Slippage_BPS', 0)
            }
            costs_json = self._to_json_safe(costs_dict)
            
            # Rationale/reasons
            reasons_dict = {
                'investment_point': ticker_features.get('Investment_Point', ''),
                'reason': ticker_features.get('Reason', ''),
                'warnings': ticker_features.get('Warnings', '')
            }
            reasons_json = self._to_json_safe(reasons_dict)
            
            cursor.execute('''
                INSERT INTO recommendations 
                (timestamp, ts_epoch, ticker, score, price_at_rec, weight, regime, rationale,
                 features_json, scores_json, costs_json, reasons_json, meta_json, version)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                timestamp,
                ts_epoch,
                ticker,
                rec.get('score', 0),
                rec.get('price', 0),
                rec.get('weight', 0),
                rec.get('regime', 'UNKNOWN'),
                rec.get('rationale', ''),
                features_json,
                scores_json,
                costs_json,
                reasons_json,
                meta_json,
                version
            ))
            rec_ids.append(cursor.lastrowid)
            
        conn.commit()
        conn.close()
        
        print(f"[ShadowTracker] Logged {len(rec_ids)} recommendations to {self.db_path}")
        return rec_ids
        
    def update_performance(self, price_func, days_back: int = 30):
        """
        Update performance for all active recommendations.
        Uses INSERT OR REPLACE to prevent duplicates.
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Get all recommendations from specified period
        cursor.execute('''
            SELECT id, ticker, price_at_rec FROM recommendations
            WHERE ts_epoch > ? OR datetime(timestamp) > datetime('now', ?)
        ''', (int((datetime.now().timestamp()) - days_back * 86400), f'-{days_back} days'))
        
        recs = cursor.fetchall()
        now = datetime.now()
        track_date = now.strftime('%Y-%m-%d')  # Use date only for uniqueness
        track_epoch = int(now.timestamp())
        
        updated = 0
        for rec_id, ticker, price_at_rec in recs:
            try:
                current_price = price_func(ticker)
                if current_price and price_at_rec and price_at_rec > 0:
                    return_pct = (current_price - price_at_rec) / price_at_rec * 100
                    
                    # INSERT OR REPLACE to handle duplicates
                    cursor.execute('''
                        INSERT OR REPLACE INTO performance 
                        (rec_id, track_date, track_epoch, current_price, return_pct)
                        VALUES (?, ?, ?, ?, ?)
                    ''', (rec_id, track_date, track_epoch, current_price, return_pct))
                    updated += 1
            except Exception as e:
                pass
                
        conn.commit()
        conn.close()
        
        if updated > 0:
            print(f"[ShadowTracker] Updated performance for {updated} recommendations")
    
    def update_multi_horizon_performance(self, price_func, horizons: List[int] = None):
        """
        Update performance at multiple horizons (5, 20, 60 days).
        
        Only updates when recommendation age matches horizon.
        """
        horizons = horizons or [5, 20, 60]
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Get all recommendations
        cursor.execute('''
            SELECT id, ticker, price_at_rec, ts_epoch FROM recommendations
            WHERE ts_epoch > ?
        ''', (int(datetime.now().timestamp() - 90 * 86400),))  # Last 90 days
        
        recs = cursor.fetchall()
        now = datetime.now()
        now_epoch = int(now.timestamp())
        
        updates = {h: 0 for h in horizons}
        
        for rec_id, ticker, price_at_rec, rec_epoch in recs:
            try:
                days_held = (now_epoch - rec_epoch) // 86400
                
                # Check if we should record for any horizon
                for horizon in horizons:
                    # Record at exact horizon or first day after
                    if days_held == horizon or (days_held > horizon and days_held <= horizon + 1):
                        current_price = price_func(ticker)
                        if current_price and price_at_rec and price_at_rec > 0:
                            return_pct = (current_price - price_at_rec) / price_at_rec * 100
                            
                            # Use horizon-specific track_date
                            track_date = f"H{horizon}_{now.strftime('%Y%m%d')}"
                            
                            cursor.execute('''
                                INSERT OR REPLACE INTO performance 
                                (rec_id, track_date, track_epoch, current_price, return_pct)
                                VALUES (?, ?, ?, ?, ?)
                            ''', (rec_id, track_date, now_epoch, current_price, return_pct))
                            
                            updates[horizon] += 1
            except:
                continue
        
        conn.commit()
        conn.close()
        
        total = sum(updates.values())
        if total > 0:
            print(f"[ShadowTracker] Multi-horizon updates: 5d={updates.get(5, 0)}, 20d={updates.get(20, 0)}, 60d={updates.get(60, 0)}")
        
    def get_performance_report(self, days: int = 30) -> pd.DataFrame:
        """Get performance report for last N days."""
        conn = sqlite3.connect(self.db_path)
        
        query = f'''
            SELECT 
                r.ticker,
                r.score,
                r.price_at_rec,
                r.regime,
                r.timestamp as rec_date,
                r.features_json,
                r.scores_json,
                p.current_price,
                p.return_pct,
                p.track_date
            FROM recommendations r
            LEFT JOIN performance p ON r.id = p.rec_id
            WHERE datetime(r.timestamp) > datetime('now', '-{days} days')
            ORDER BY r.timestamp DESC
        '''
        
        df = pd.read_sql_query(query, conn)
        conn.close()
        return df
        
    def get_training_dataset(self, days: int = 90) -> pd.DataFrame:
        """
        Get dataset suitable for ML training.
        Returns features + actual performance.
        """
        conn = sqlite3.connect(self.db_path)
        
        query = f'''
            SELECT 
                r.ticker,
                r.score,
                r.regime,
                r.features_json,
                r.scores_json,
                r.costs_json,
                (SELECT MAX(p.return_pct) FROM performance p WHERE p.rec_id = r.id) as max_return,
                (SELECT MIN(p.return_pct) FROM performance p WHERE p.rec_id = r.id) as min_return,
                (SELECT AVG(p.return_pct) FROM performance p WHERE p.rec_id = r.id) as avg_return
            FROM recommendations r
            WHERE datetime(r.timestamp) > datetime('now', '-{days} days')
        '''
        
        df = pd.read_sql_query(query, conn)
        conn.close()
        
        # Expand JSON columns
        if not df.empty and 'features_json' in df.columns:
            try:
                features_df = pd.json_normalize(df['features_json'].apply(json.loads))
                features_df.columns = [f'feat_{c}' for c in features_df.columns]
                df = pd.concat([df, features_df], axis=1)
            except:
                pass
        
        return df
        
    def get_hit_rate(self, days: int = 30, threshold: float = 0.0) -> Dict:
        """Calculate hit rate (% of recommendations with positive returns)."""
        df = self.get_performance_report(days)
        
        if df.empty or 'return_pct' not in df.columns:
            return {'hit_rate': 0, 'avg_return': 0, 'count': 0}
            
        valid_df = df.dropna(subset=['return_pct'])
        winners = (valid_df['return_pct'] > threshold).sum()
        total = len(valid_df)
        
        return {
            'hit_rate': winners / total * 100 if total > 0 else 0,
            'avg_return': valid_df['return_pct'].mean() if total > 0 else 0,
            'count': total
        }


if __name__ == "__main__":
    # Test
    tracker = ShadowTracker()
    
    # Mock recommendations
    recs = [
        {'ticker': 'TEST1', 'score': 85, 'price': 50000, 'regime': 'RISK_ON'},
        {'ticker': 'TEST2', 'score': 78, 'price': 30000, 'regime': 'RISK_ON'}
    ]
    
    features = {
        'TEST1': {'AI_Score': 90, 'Quant_Score': 80, 'Investment_Point': 'Strong momentum'},
        'TEST2': {'AI_Score': 75, 'Quant_Score': 82, 'Investment_Point': 'Value play'}
    }
    
    meta = {'run_time': datetime.now().isoformat(), 'regime': 'RISK_ON', 'vix': 18.5}
    
    ids = tracker.log_recommendations(recs, features, meta)
    print(f"Logged IDs: {ids}")
    
    print("\n[OK] Shadow Tracker V20 Pro Ready")
