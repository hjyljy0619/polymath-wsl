import os, base64

# Blue 64x64 PNG
png_b64 = "iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAIAAAAlC+aJAAAAR0lEQVRo3u3PQREAAAgDMCR/yqWAq6cCSSZq5zrXAAECBAgQIECAAAECBAgQIECAAAECBAgQIECAAAECBAgQIECAAAECBP4t8AD1sQfaXb2qzwAAAABJRU5ErkJggg=="
png_data = base64.b64decode(png_b64)

target_dir = "src-tauri/icons"
if not os.path.exists(target_dir):
    os.makedirs(target_dir, exist_ok=True)

# Write PNG
with open(os.path.join(target_dir, "icon.png"), "wb") as f:
    f.write(png_data)

# Write ICO (Embed PNG)
# Header (6) + DirEntry (16) + PNG Data
with open(os.path.join(target_dir, "icon.ico"), "wb") as f:
    f.write(b'\x00\x00\x01\x00\x01\x00') # Header: dir, type 1(ico), count 1
    # Entry: w=64, h=64, pal=0, res=0, planes=1, bpp=32, size=len, offset=22
    f.write(b'\x40\x40\x00\x00\x01\x00\x20\x00') 
    f.write(len(png_data).to_bytes(4, 'little'))
    f.write(b'\x16\x00\x00\x00') # Offset = 6+16=22
    f.write(png_data)

print("Icons generated successfully.")
