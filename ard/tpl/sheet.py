import sys
from PIL import Image
fs = sys.argv[2:]
cols = 3
w, h = 620, 349
sh = Image.new('RGB', (cols * w + (cols - 1) * 6, ((len(fs) + cols - 1) // cols) * (h + 6)), 'white')
for i, f in enumerate(fs):
    sh.paste(Image.open(f).resize((w, h)), ((i % cols) * (w + 6), (i // cols) * (h + 6)))
sh.save(sys.argv[1], quality=85)
