"""Generate the Windows application icon from the same orange/book motif as the UI."""
from pathlib import Path

from PIL import Image, ImageDraw


def main() -> None:
    size = 1024
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    # Warm orange app tile with a soft top highlight.
    draw.rounded_rectangle((40, 40, size - 40, size - 40), radius=230,
                           fill=(255, 122, 26, 255))
    draw.rounded_rectangle((85, 85, size - 85, size // 2), radius=190,
                           fill=(255, 150, 64, 150))

    # Open book: two white pages with a dark spine.
    left = [(245, 330), (480, 390), (480, 760), (245, 700)]
    right = [(540, 390), (780, 330), (780, 700), (540, 760)]
    draw.polygon(left, fill=(255, 250, 240, 255))
    draw.polygon(right, fill=(255, 250, 240, 255))
    draw.line([(510, 390), (510, 760)], fill=(63, 34, 18, 255), width=24)
    draw.line([(280, 455), (430, 495)], fill=(255, 122, 26, 255), width=20)
    draw.line([(280, 530), (430, 570)], fill=(255, 122, 26, 255), width=20)
    draw.line([(280, 605), (400, 640)], fill=(255, 122, 26, 255), width=20)
    draw.line([(590, 495), (740, 455)], fill=(255, 122, 26, 255), width=20)
    draw.line([(590, 570), (740, 530)], fill=(255, 122, 26, 255), width=20)
    draw.line([(620, 640), (740, 605)], fill=(255, 122, 26, 255), width=20)

    out = Path(__file__).resolve().parent.parent / "assets" / "icon.ico"
    out.parent.mkdir(parents=True, exist_ok=True)
    image.save(out, format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48),
                                         (64, 64), (128, 128), (256, 256)])
    print(out)


if __name__ == "__main__":
    main()
