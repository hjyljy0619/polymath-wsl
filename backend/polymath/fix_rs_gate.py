import re

with open('super_screener_v34_pro.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Fix 1: RS Gate ret_20d condition - use exact indentation from file
old1 = '''                     if stock_ret_20d <= 0:
                         return False, f"RISK_OFF: Negative Ret ({stock_ret_20d*100:.1f}%)"'''
new1 = '''                     if stock_ret_20d < -0.03 and not has_crisis_alpha:
                         return False, f"RISK_OFF: Negative Ret ({stock_ret_20d*100:.1f}% < -3%)", 0'''

# Fix 2: RS Gate rs < 0 condition
old2 = '''                     if rs < 0:  # 버퍼 없음
                         return False, f"RISK_OFF: Weak RS ({rs*100:.1f}% vs Mkt)"'''
new2 = '''                     if rs < 0 and not has_crisis_alpha:  # RS 음수라도 CrisisAlpha면 허용
                         return False, f"RISK_OFF: Weak RS ({rs*100:.1f}% vs Mkt)", 0'''

# Fix 3: 60d RS gate
old3 = '''                             if rs_60 < -0.05:  # 60일 알파 -5% 이하면 추가 경고
                                 return False, f"RISK_OFF: Weak Long-term RS (20d: {rs*100:.1f}%, 60d: {rs_60*100:.1f}%)"'''
new3 = '''                             if rs_60 < -0.05 and not has_crisis_alpha:
                                 return False, f"RISK_OFF: Weak Long-term RS (20d: {rs*100:.1f}%, 60d: {rs_60*100:.1f}%)", 0'''

# Fix 4: RISK_ON rs
old4 = '''                     if rs < -0.10:
                         return False, f"Weak RS ({rs*100:.1f}% vs Mkt)"'''
new4 = '''                     if rs < -0.10:
                         return False, f"Weak RS ({rs*100:.1f}% vs Mkt)", 0'''

changes = [
    (old1, new1),
    (old2, new2),
    (old3, new3),
    (old4, new4),
]

for old, new in changes:
    if old in content:
        content = content.replace(old, new)
        print(f"Applied fix: {old[:60]}...")
    else:
        print(f"NOT FOUND: {old[:60]}...")

with open('super_screener_v34_pro.py', 'w', encoding='utf-8') as f:
    f.write(content)

print("\nDone!")
