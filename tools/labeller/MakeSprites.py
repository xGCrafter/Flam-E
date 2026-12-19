"""Makes the app sprites from the real GIFs in docs/preview."""

from pathlib import Path

from PIL import Image

PREVIEW = Path("docs/preview")
OUT = Path("tools/labeller/assets")

CHARCOAL = (35, 35, 37)
SCALE = 10
FRAME_MS = 70

PALETTE = [
    (46, 0, 4), (83, 0, 8), (125, 0, 11), (168, 14, 16), (211, 30, 21), (240, 54, 26),
    (255, 83, 32), (255, 115, 39), (255, 158, 51), (255, 198, 68), (255, 218, 112),
    (255, 238, 166),
]
EYE_BLUE = (150, 225, 255)


def load_frames(name):
    """Reads a 256x256 gif and returns a list of 16x16 images (one pixel per LED)."""
    gif = Image.open(PREVIEW / (name + ".gif"))
    frames = []
    for i in range(gif.n_frames):
        gif.seek(i)
        big = gif.convert("RGB")
        small = Image.new("RGB", (16, 16))
        for y in range(16):
            for x in range(16):
                small.putpixel((x, y), snap(average_cell(big, x, y)))
        frames.append(small)
    return frames


def average_cell(big, x, y):
    """The gifs are dithered (each 16x16 cell has 4 slightly different colors), so take the average."""
    total = [0, 0, 0]
    for dy in range(16):
        for dx in range(16):
            r, g, b = big.getpixel((x * 16 + dx, y * 16 + dy))
            total[0] += r
            total[1] += g
            total[2] += b
    return (total[0] // 256, total[1] // 256, total[2] // 256)


def snap(color):
    """Closest of the real colors: black, the 12 flame colors and the eye blue."""
    choices = [(0, 0, 0)] + PALETTE + [EYE_BLUE]
    best = choices[0]
    best_dist = 10 ** 9
    for c in choices:
        dist = sum((a - b) ** 2 for a, b in zip(color, c))
        if dist < best_dist:
            best = c
            best_dist = dist
    return best


def is_background(color):
    return sum(color) < 30


def is_eye(color):
    r, g, b = color
    return b > 200 and g > 180 and r < 200


def nearest_palette_index(color):
    best = 0
    best_dist = 10 ** 9
    for i, p in enumerate(PALETTE):
        dist = sum((a - b) ** 2 for a, b in zip(color, p))
        if dist < best_dist:
            best = i
            best_dist = dist
    return best


def eye_centers(img):
    """Returns (left_center, right_center) of the blue eye pixels, or None for a side with no eye."""
    left = []
    right = []
    for y in range(16):
        for x in range(16):
            if is_eye(img.getpixel((x, y))):
                if x < 8:
                    left.append((x, y))
                else:
                    right.append((x, y))

    def middle(points):
        if not points:
            return None
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        return ((min(xs) + max(xs)) // 2, (min(ys) + max(ys)) // 2)

    return middle(left), middle(right)


def make_grumpy_frame(img, last_centers):
    """Same flame as the content sprite, but redder, with slanted angry eyes."""
    out = Image.new("RGB", (16, 16), (0, 0, 0))
    left_c, right_c = eye_centers(img)
    if left_c is None:
        left_c = last_centers[0]
    if right_c is None:
        right_c = last_centers[1]

    for y in range(16):
        for x in range(16):
            color = img.getpixel((x, y))
            if is_background(color):
                continue
            if is_eye(color):
                color = body_color_near(img, x, y)
            i = nearest_palette_index(color)
            out.putpixel((x, y), PALETTE[max(0, i - 2)])

    if left_c is not None:
        cx, cy = left_c
        for px, py in [(cx - 1, cy - 1), (cx, cy - 1), (cx, cy), (cx + 1, cy)]:
            out.putpixel((px, py), EYE_BLUE)
    if right_c is not None:
        cx, cy = right_c
        for px, py in [(cx + 1, cy - 1), (cx, cy - 1), (cx, cy), (cx - 1, cy)]:
            out.putpixel((px, py), EYE_BLUE)
    return out, (left_c, right_c)


def body_color_near(img, x, y):
    for dx in (1, -1, 2, -2, 3, -3):
        nx = x + dx
        if 0 <= nx < 16:
            c = img.getpixel((nx, y))
            if not is_background(c) and not is_eye(c):
                return c
    return PALETTE[7]


def make_grumpy(frames):
    out = []
    last = eye_centers(frames[0])
    for f in frames:
        g, last = make_grumpy_frame(f, last)
        out.append(g)
    return out


def make_grey(frames):
    out = []
    for f in frames:
        g = Image.new("RGB", (16, 16), (0, 0, 0))
        for y in range(16):
            for x in range(16):
                r, gr, b = f.getpixel((x, y))
                if is_background(f.getpixel((x, y))):
                    continue
                lum = int(0.3 * r + 0.59 * gr + 0.11 * b)
                lum = 40 + lum * 90 // 255
                g.putpixel((x, y), (lum, lum, lum))
        out.append(g)
    return out


def on_charcoal(img):
    """16x16 -> big image with the charcoal background filled in."""
    flat = Image.new("RGB", (16, 16), CHARCOAL)
    for y in range(16):
        for x in range(16):
            c = img.getpixel((x, y))
            if not is_background(c):
                flat.putpixel((x, y), c)
    return flat.resize((16 * SCALE, 16 * SCALE), Image.NEAREST)


def menu_icon(img):
    """40x40 transparent png: 16 cells at 2 px each (crisp at 20 pt on a retina screen), 4 px margin."""
    icon = Image.new("RGBA", (40, 40), (0, 0, 0, 0))
    for y in range(16):
        for x in range(16):
            c = img.getpixel((x, y))
            if is_background(c):
                continue
            for dy in range(2):
                for dx in range(2):
                    icon.putpixel((4 + x * 2 + dx, 4 + y * 2 + dy), c + (255,))
    return icon


def app_icon(img):
    """1024x1024 png for the .app icon."""
    big = Image.new("RGB", (1024, 1024), CHARCOAL)
    for y in range(16):
        for x in range(16):
            c = img.getpixel((x, y))
            if is_background(c):
                continue
            for dy in range(48):
                for dx in range(48):
                    big.putpixel((128 + x * 48 + dx, 128 + y * 48 + dy), c)
    return big


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    content = load_frames("content")
    sprites = {
        "focused": content,
        "locked_in": load_frames("happy"),
        "drifting": load_frames("sleepy"),
        "check_in": load_frames("curious"),
        "paused": make_grey(load_frames("sleepy")),
        "grumpy": make_grumpy(content),
    }
    for name, frames in sprites.items():
        big = [on_charcoal(f).quantize(colors=256, method=Image.Quantize.MEDIANCUT,
                                       dither=Image.Dither.NONE) for f in frames]
        big[0].save(OUT / (name + ".gif"), save_all=True, append_images=big[1:],
                    duration=FRAME_MS, loop=0)
        menu_icon(frames[0]).save(OUT / (name + "_icon.png"))
        print("wrote", name, len(frames), "frames")
    app_icon(sprites["locked_in"][0]).save(OUT / "app_icon.png")


if __name__ == "__main__":
    main()
