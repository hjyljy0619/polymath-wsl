lines_to_remove_start = 1015
lines_to_remove_end = 1069
file_path = r"c:\Polymath\backend\polymath\maestro.py"

with open(file_path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Convert 1-based inclusive to 0-based slice
start_idx = lines_to_remove_start - 1
end_idx = lines_to_remove_end  # Slice is exclusive at the end

print(f"Removing lines {lines_to_remove_start} to {lines_to_remove_end}")
print(f"Line {lines_to_remove_start}: {lines[start_idx]}")
print(f"Line {lines_to_remove_end}: {lines[end_idx-1]}")

# Remove the slice
del lines[start_idx:end_idx]

with open(file_path, 'w', encoding='utf-8') as f:
    f.writelines(lines)

print("Done.")
