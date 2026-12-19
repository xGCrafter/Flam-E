"""Makes build/Flam-E.ico from the app icon. BuildWindows.bat runs this."""

import sys
from pathlib import Path

from PIL import Image

source = Path("tools/labeller/assets/app_icon.png")
target = Path(sys.argv[1] if len(sys.argv) > 1 else "build/Flam-E.ico")
target.parent.mkdir(parents=True, exist_ok=True)
image = Image.open(source).convert("RGBA")
side = max(image.size)
square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
square.paste(image, ((side - image.width) // 2, (side - image.height) // 2))
sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
big = square.resize((256, 256), Image.NEAREST)
big.save(target, sizes=sizes)
print("wrote", target)
