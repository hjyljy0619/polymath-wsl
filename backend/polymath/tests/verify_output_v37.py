import pandas as pd
import os

# Find latest file
output_dir = 'screen_output'
files = [f for f in os.listdir(output_dir) if f.startswith('SuperScreener_v34_ProAI_20251229_14')]
latest_file = sorted(files)[-1]
path = os.path.join(output_dir, latest_file)

print(f"Analyzing: {latest_file}")

try:
    df = pd.read_excel(path, sheet_name='All_Results')
    
    print(f"Total Candidates: {len(df)}")
    
    if 'Regime' in df.columns:
        print(f"Market Regime: {df['Regime'].iloc[0]}")
    
    # Check returns
    # Note: The excel might not have raw returns columns, but has 'Perfect_Score' etc.
    # We check 'Reason' column for 'Negative' tags
    
    negative_tags = df[df['Reason'].str.contains('Negative', na=False)]
    print(f"Stocks with 'Negative' reason: {len(negative_tags)}")
    
    # Check Top Picks
    if 'Weight' in df.columns:
        print("\nTop 5 Weights:")
        print(df.sort_values('Weight', ascending=False)[['Ticker', 'Weight', 'Total_Score', 'Reason']].head(5))

except Exception as e:
    print(f"Error: {e}")
