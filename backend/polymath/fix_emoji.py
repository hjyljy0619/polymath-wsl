# Safe Emoji Replacement Script
# Replaces problematic Unicode characters with ASCII equivalents

import os
import shutil

FILE_PATH = 'd:/temp/v34/super_screener_v34_pro.py'
BACKUP_PATH = 'd:/temp/v34/super_screener_v34_pro.py.bak'

# Emoji to ASCII mapping
REPLACEMENTS = {
    '→': '->',
    '★': '*',
    '⚠': '[WARN]',
    '⛔': '[STOP]',
    'ℹ': '[INFO]',
}

# Read original file
with open(FILE_PATH, 'r', encoding='utf-8') as f:
    content = f.read()

# Create backup
shutil.copy(FILE_PATH, BACKUP_PATH)
print(f"Backup created: {BACKUP_PATH}")

# Count and replace
total_replaced = 0
for emoji, ascii_eq in REPLACEMENTS.items():
    count = content.count(emoji)
    if count > 0:
        content = content.replace(emoji, ascii_eq)
        print(f"Replaced '{emoji}' with '{ascii_eq}': {count} occurrences")
        total_replaced += count

# Write back
with open(FILE_PATH, 'w', encoding='utf-8') as f:
    f.write(content)

print(f"\nTotal replacements: {total_replaced}")
print("File updated successfully.")
