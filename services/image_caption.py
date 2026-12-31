"""Shared in-memory renderer for the Telegram «добавь» command."""

from io import BytesIO

from PIL import Image, ImageDraw, ImageFont, ImageOps

from core.paths import PROJECT_ROOT


SYSTEM_FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BUNDLED_FONT = PROJECT_ROOT / "assets" / "fonts" / "BerlinSansFBCyrillic-Regular.ttf"


def _font(size):
    try:
        return ImageFont.truetype(SYSTEM_FONT, size)
    except OSError:
        return ImageFont.truetype(str(BUNDLED_FONT), size)


def _wrap(text, font, width):
    """Fit actual glyph bounds, including words longer than a line."""

    def fits(value):
        left, _, right, _ = font.getbbox(value)
        return right - left <= width

    for paragraph in text.splitlines():
        line = ""
        for word in paragraph.split():
            extended = f"{line} {word}" if line else word
            if fits(extended):
                line = extended
                continue
            if line:
                yield line
            while not fits(word):
                low, high = 1, len(word)
                while low + 1 < high:
                    mid = (low + high) // 2
                    if fits(word[:mid]):
                        low = mid
                    else:
                        high = mid
                yield word[:low]
                word = word[low:]
            line = word
        if line:
            yield line


def overlay_text_on_image(image_bytes: bytes, text: str) -> bytes:
    text = (text or "").strip()
    if not text:
        raise ValueError("Empty caption")
    with Image.open(BytesIO(image_bytes)) as original:
        original.thumbnail((2560, 2560))
        image = ImageOps.exif_transpose(original).convert("RGB")
    if image.width < 160 or image.height < 100:
        image = ImageOps.pad(image, (max(160, image.width), max(100, image.height)))

    width, height = image.size
    margin = max(6, width // 40)
    max_size = min(48, max(12, width // 10), max(12, height // 7))
    draw = ImageDraw.Draw(image, "RGBA")
    for size in range(max_size, 10, -2):
        font = _font(size)
        lines = "\n".join(_wrap(text, font, width - 2 * margin))
        spacing = max(2, size // 5)
        options = dict(font=font, spacing=spacing, align="center")
        left, top, right, bottom = draw.multiline_textbbox((0, 0), lines, **options)
        block = bottom - top + 2 * spacing
        if block <= height * 0.45:
            break

    if block > height * 0.65:
        if block + height > 9000 or block + height > width * 19:
            raise CaptionTooLong("Caption exceeds Telegram photo dimensions")
        extended = Image.new("RGB", (width, height + block))
        extended.paste(image)
        image = extended
        draw = ImageDraw.Draw(image, "RGBA")
    y = image.height - block
    draw.rectangle((0, y, width, image.height), fill=(0, 0, 0, 155))
    draw.multiline_text(
        ((width - right - left) / 2, y + spacing - top), lines, fill="white", **options
    )
    output = BytesIO()
    image.save(output, format="JPEG", quality=92)
    return output.getvalue()


class CaptionTooLong(ValueError):
    pass
