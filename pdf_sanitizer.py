"""
pdf_sanitizer.py — Hidden-Text Sanitizer

Uses pdfplumber to open a PDF, inspect every character on every page,
and replace characters that are white-colored (RGB 255, 255, 255) or
have a font size smaller than 5 points with a space. Saves the cleaned
text to sanitized_document.txt and prints a removal summary.
"""

import sys
import pdfplumber


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
WHITE_RGB = (255, 255, 255)
MIN_FONT_SIZE = 5


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _is_hidden(char: dict) -> bool:
    """
    Return True if the character dict indicates a hidden character:
    - white fill color (RGB 255, 255, 255), OR
    - font size < MIN_FONT_SIZE.
    """
    non_stroking_color = char.get("non_stroking_color")
    # fontsize of None or 0 means the character uses the default size
    font_size = char.get("fontsize")
    if font_size is None:
        font_size = float("inf")  # no explicit size → keep it

    # Check if the fill color is white (RGB tuple or name string)
    color_is_hidden = False
    if non_stroking_color is not None:
        # pdfplumber may return a tuple (R, G, B) or a string like "DeviceGray"
        if isinstance(non_stroking_color, (tuple, list)):
            # Normalize floats in [0,1] or ints in [0,255] to ints 0-255
            if len(non_stroking_color) == 3:
                normalized = tuple(
                    int(round(c * 255)) if isinstance(c, float) and c <= 1.0 else int(c)
                    for c in non_stroking_color
                )
                if normalized == WHITE_RGB:
                    color_is_hidden = True
        elif isinstance(non_stroking_color, str):
            # Some PDFs report "white" as a name
            if non_stroking_color.lower() in ("white", "devicegray"):
                color_is_hidden = True

    size_is_hidden = font_size < MIN_FONT_SIZE

    return color_is_hidden or size_is_hidden


def sanitize_pdf(input_path: str, output_path: str) -> int:
    """
    Open a PDF, sanitize hidden characters, write cleaned text, and
    return the count of removed (hidden) characters.
    """
    hidden_count = 0
    total_count = 0
    cleaned_lines: list[str] = []

    with pdfplumber.open(input_path) as pdf:
        for page_num, page in enumerate(pdf.pages, 1):
            print(f"  Processing page {page_num}/{len(pdf.pages)} ...")

            # Get the full page text as a series of character dicts.
            # pdfplumber's .chars gives us per-character metadata.
            chars = page.chars

            # Build the page text character-by-character
            page_chars: list[str] = []
            for char in chars:
                total_count += 1
                if _is_hidden(char):
                    page_chars.append(" ")  # replace with space
                    hidden_count += 1
                else:
                    page_chars.append(char.get("text", " "))

            # Reconstruct line-based text from cleaned characters.
            # We use the bounding-box approach: collect chars by their
            # approximate line (same top coordinate within tolerance).
            if chars:
                lines = _reconstruct_lines(chars, page_chars)
                cleaned_lines.extend(lines)
            else:
                # No parseable chars on this page — grab the raw text as fallback
                raw = page.extract_text() or ""
                cleaned_lines.append(raw)

    with open(output_path, "w") as f:
        f.write("\n".join(cleaned_lines))

    return hidden_count, total_count


def _reconstruct_lines(chars: list[dict], cleaned_texts: list[str]) -> list[str]:
    """
    Rebuild lines of text from character data, using the cleaned (sanitized)
    characters. Chars on the same vertical band (top) are grouped into a line.
    """
    if not chars:
        return []

    # Group characters by their y-coordinate (rounded to 1 decimal to
    # tolerate minor float drift).
    lines_dict: dict[str, list[tuple[float, str]]] = {}
    for char, cleaned in zip(chars, cleaned_texts):
        top_key = f"{char.get('top', 0):.1f}"
        lines_dict.setdefault(top_key, []).append((char.get("x0", 0), cleaned))

    # Sort by y-position (top), then by x-position (left-to-right)
    sorted_lines = []
    for top_key in sorted(lines_dict, key=float):
        line_chars = sorted(lines_dict[top_key], key=lambda item: item[0])
        line_text = "".join(ch for _, ch in line_chars)
        # Strip trailing spaces but preserve leading structure
        sorted_lines.append(line_text.rstrip())

    return sorted_lines


def extract_clean_text(input_path: str) -> str:
    """
    Return the sanitized text as a single string without writing to a file.
    Hidden characters (white-colored or < 5pt) are replaced with spaces.
    """
    cleaned_lines: list[str] = []
    with pdfplumber.open(input_path) as pdf:
        for page in pdf.pages:
            chars = page.chars
            page_chars: list[str] = []
            for char in chars:
                if _is_hidden(char):
                    page_chars.append(" ")
                else:
                    page_chars.append(char.get("text", " "))
            if chars:
                lines = _reconstruct_lines(chars, page_chars)
                cleaned_lines.extend(lines)
            else:
                raw = page.extract_text() or ""
                cleaned_lines.append(raw)
    return "\n".join(cleaned_lines)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python pdf_sanitizer.py <input.pdf>")
        sys.exit(1)

    input_path = sys.argv[1]
    output_path = "sanitized_document.txt"

    print(f"📄 Opening {input_path} ...")
    try:
        hidden, total = sanitize_pdf(input_path, output_path)
    except FileNotFoundError:
        print(f"❌ File not found: {input_path}")
        sys.exit(1)
    except Exception as e:
        print(f"❌ Error processing PDF: {e}")
        sys.exit(1)

    print(f"\n{'='*50}")
    print(f"✅ Cleaned text saved to {output_path}")
    print(f"   Total characters scanned:  {total}")
    print(f"   Hidden characters removed: {hidden}")
    if total > 0:
        pct = (hidden / total) * 100
        print(f"   Percentage hidden:         {pct:.2f}%")
    print(f"{'='*50}")


if __name__ == "__main__":
    main()