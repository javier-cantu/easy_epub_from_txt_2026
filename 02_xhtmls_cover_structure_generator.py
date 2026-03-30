import os
import html
import re
import json
from PIL import Image, ImageDraw, ImageFont
from math import ceil
from typing import Dict, List, Tuple

# =============================================================
# === SCRIPT 02 — XHTML Generator
# === Input:  epub_parts/input01.txt
# === Output: epub_parts/*.xhtml, Images/cover.jpg, epub_parts/toc_data.json
# =============================================================
# Reads FRAGMENT_MODE from the book header and routes to the
# correct fragmentation strategy:
#
#   sentence_per_xhtml  — one XHTML file per sentence (cinematic style)
#   chapter_per_xhtml   — one XHTML file per Level 1/2 section (traditional style)
#
# Both modes share the same cover, metrics page, TOC, and index.
# =============================================================


# =============================================================
# === CONFIGURATION
# =============================================================

INPUT_FILE    = os.path.join("epub_parts", "input01.txt")
OUTPUT_FOLDER = "epub_parts"
IMAGES_FOLDER = "Images"
FONT_PATH     = "fonts/roboto-bold-condensed.ttf"
START_INDEX   = 1

HEADER_DELIMITER = "=== START OF CONTENT ==="

# Valid fragment mode values
MODE_SENTENCE = "sentence_per_xhtml"
MODE_CHAPTER  = "chapter_per_xhtml"

# Cover image settings
IMG_WIDTH, IMG_HEIGHT        = 1600, 2560
JPEG_QUALITY                 = 85
BACKGROUND_COLOR             = "black"
TEXT_COLOR                   = "white"
BORDER_COLOR                 = "white"
BORDER_THICKNESS             = 10
COVER_ART_HEIGHT_PERCENTAGE  = 0.45
TITLE_FONT_SIZE              = 250
SUBTITLE_FONT_SIZE           = 120
AUTHOR_FONT_SIZE             = 80
MIN_FONT_SIZE                = 50
TITLE_MAX_LINES              = 2
SUBTITLE_MAX_LINES           = 2
HORIZONTAL_TEXT_PADDING      = 50
LINE_SPACING_FACTOR          = 1.3
VERTICAL_SPACING             = 70
TOP_MARGIN                   = 100

# Reading speed estimate for metrics page
WORDS_PER_PAGE_ESTIMATE = 275


# =============================================================
# === METADATA EXTRACTION
# =============================================================

def extract_metadata_and_content(file_path: str) -> Tuple[Dict[str, str], List[str]]:
    """
    Reads input01.txt and separates the metadata header from content lines.

    Returns:
        metadata:      Dict of KEY -> value pairs from the header block.
        content_lines: List of non-empty, stripped content lines.
    """
    if not os.path.exists(file_path):
        raise FileNotFoundError(
            f"Input file '{file_path}' not found. Did Script 01 run?"
        )

    with open(file_path, "r", encoding="utf-8") as f:
        full_content = f.read()

    if HEADER_DELIMITER not in full_content:
        raise ValueError(
            f"Header delimiter '{HEADER_DELIMITER}' not found in input file."
        )

    header_block, content_block = full_content.split(HEADER_DELIMITER, 1)

    # Parse KEY: value pairs from the header
    metadata = {}
    for line in header_block.split('\n'):
        match = re.match(r"([A-Z_]+):\s*(.+)", line)
        if match:
            metadata[match.group(1).strip()] = match.group(2).strip()

    content_lines = [l.strip() for l in content_block.split('\n') if l.strip() and not l.strip().startswith('#')]

    return metadata, content_lines


# =============================================================
# === HTML HELPERS
# =============================================================

# Whitelisted inline HTML tags that are allowed to pass through
# html.escape() unescaped. Extend this list as needed.
ALLOWED_TAGS = ["b", "i"]

def escape_and_allow_html_tags(text: str) -> str:
    """
    Escapes all HTML special characters, then selectively restores
    the whitelisted inline tags (e.g. <b>, <i>).
    """
    escaped = html.escape(text, quote=False)
    for tag in ALLOWED_TAGS:
        escaped = escaped.replace(f"&lt;{tag}&gt;", f"<{tag}>")
        escaped = escaped.replace(f"&lt;/{tag}&gt;", f"</{tag}>")
    return escaped


# =============================================================
# === COVER IMAGE GENERATION (PIL)
# =============================================================

def wrap_text(text: str, font: ImageFont.FreeTypeFont, max_width: int) -> List[str]:
    """Wraps text to fit within max_width pixels using the given font."""
    if not text:
        return [""]
    lines = []
    words = text.split(' ')
    current_words = []
    for word in words:
        test = " ".join(current_words + [word])
        if font.getlength(test) <= max_width:
            current_words.append(word)
        else:
            if not current_words:
                # Word is wider than the line — break character by character
                temp = ""
                for char in word:
                    if font.getlength(temp + char) <= max_width:
                        temp += char
                    else:
                        if temp:
                            lines.append(temp)
                        temp = char
                if temp:
                    lines.append(temp)
            else:
                lines.append(" ".join(current_words))
                current_words = [word]
    if current_words:
        lines.append(" ".join(current_words))
    return lines


def fit_text_and_wrap(
    draw_obj, text: str, font_path: str,
    total_img_width: int, initial_font_size: int,
    min_font_size: int, max_lines: int, horizontal_padding: int
) -> Tuple[ImageFont.FreeTypeFont, List[str]]:
    """
    Finds the largest font size that fits the text within max_lines lines.
    Falls back to min_font_size and truncates with ellipsis if necessary.
    """
    available_width = total_img_width - (2 * horizontal_padding)
    current_size = initial_font_size

    while current_size >= min_font_size:
        try:
            font = ImageFont.truetype(font_path, current_size)
        except IOError:
            return ImageFont.load_default(), [text.upper()]

        wrapped = wrap_text(text.upper(), font, available_width)
        if len(wrapped) <= max_lines and all(
            font.getlength(line) <= available_width for line in wrapped
        ):
            return font, wrapped
        current_size -= 1

    # Minimum size reached — truncate last line with "..."
    try:
        final_font = ImageFont.truetype(font_path, min_font_size)
    except IOError:
        final_font = ImageFont.load_default()

    wrapped = wrap_text(text.upper(), final_font, available_width)
    if len(wrapped) > max_lines:
        lines = wrapped[:max_lines]
        last = lines[-1]
        suffix = "..."
        while final_font.getlength(last + suffix) > available_width and last:
            last = last[:-1]
        lines[-1] = last + suffix
        return final_font, lines

    return final_font, wrapped


def draw_centered_text_block(
    lines: List[str], y_start: float,
    font: ImageFont.FreeTypeFont,
    draw_obj: ImageDraw.ImageDraw,
    line_spacing_factor: float
) -> float:
    """Draws centered multiline text starting at y_start. Returns the new y position."""
    y = y_start
    for line in lines:
        bbox = draw_obj.textbbox((0, 0), line, font=font)
        w = bbox[2] - bbox[0]
        h = bbox[3] - bbox[1]
        x = (IMG_WIDTH - w) // 2
        draw_obj.text((x, y), line, font=font, fill=TEXT_COLOR)
        y += h * line_spacing_factor
    return y + VERTICAL_SPACING


def generate_cover_image(
    book_title: str, book_subtitle: str, book_author: str,
    cover_art_source: str, cover_output_path: str
) -> None:
    """
    Generates the cover JPG using PIL. Composites a cover art image
    (if found) with title, subtitle, and author text, plus a border.
    """
    img = Image.new("RGB", (IMG_WIDTH, IMG_HEIGHT), BACKGROUND_COLOR)
    draw = ImageDraw.Draw(img)
    y = TOP_MARGIN

    # Place cover art image if it exists
    if os.path.exists(cover_art_source):
        art = Image.open(cover_art_source).convert("RGB")
        ow, oh = art.size
        max_h = int(IMG_HEIGHT * COVER_ART_HEIGHT_PERCENTAGE)
        max_w = IMG_WIDTH - BORDER_THICKNESS * 2

        # Scale by height first, then constrain by width if needed
        scale = max_h / oh
        new_w, new_h = int(ow * scale), max_h
        if new_w > max_w:
            scale = max_w / ow
            new_w, new_h = max_w, int(oh * scale)

        art = art.resize((new_w, new_h), Image.Resampling.LANCZOS)
        img.paste(art, ((IMG_WIDTH - new_w) // 2, y))
        y += new_h + VERTICAL_SPACING
    else:
        print(f"⚠️  Cover art not found at '{cover_art_source}'. Generating text-only cover.")

    # Draw title, subtitle, author
    font_title,  title_lines  = fit_text_and_wrap(draw, book_title,    FONT_PATH, IMG_WIDTH, TITLE_FONT_SIZE,    MIN_FONT_SIZE, TITLE_MAX_LINES,    HORIZONTAL_TEXT_PADDING)
    font_sub,    sub_lines    = fit_text_and_wrap(draw, book_subtitle,  FONT_PATH, IMG_WIDTH, SUBTITLE_FONT_SIZE, MIN_FONT_SIZE, SUBTITLE_MAX_LINES, HORIZONTAL_TEXT_PADDING)
    font_author, author_lines = fit_text_and_wrap(draw, book_author,    FONT_PATH, IMG_WIDTH, AUTHOR_FONT_SIZE,   MIN_FONT_SIZE, 1,                  HORIZONTAL_TEXT_PADDING)

    y = draw_centered_text_block(title_lines,  y, font_title,  draw, LINE_SPACING_FACTOR)
    y = draw_centered_text_block(sub_lines,    y, font_sub,    draw, LINE_SPACING_FACTOR)
    y = draw_centered_text_block(author_lines, y, font_author, draw, LINE_SPACING_FACTOR)

    # Draw border
    for i in range(BORDER_THICKNESS):
        draw.rectangle([i, i, IMG_WIDTH - 1 - i, IMG_HEIGHT - 1 - i], outline=BORDER_COLOR)

    img.save(cover_output_path, quality=JPEG_QUALITY)
    print(f"✅ Cover image saved to: {cover_output_path}")


# =============================================================
# === SHARED XHTML PAGE WRITERS
# =============================================================

def write_cover_xhtml(
    filename: str, book_title: str, cover_image_ref: str,
    book_language: str, output_folder: str, images_folder: str
) -> None:
    """Writes the cover.xhtml page that displays the generated cover image."""
    filepath = os.path.join(output_folder, filename)
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(f'''<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="{book_language}" xmlns:epub="http://www.idpf.org/2007/ops">
  <head>
    <meta charset="UTF-8"/>
    <title>{html.escape(book_title)}</title>
    <link rel="stylesheet" href="../Styles/Style001.css" type="text/css"/>
  </head>
  <body epub:type="cover">
    <div class="centered">
      <img src="../{images_folder}/{cover_image_ref}" alt="{html.escape(book_title)} Cover" style="max-width:100%; height:auto;"/>
      <p style="text-indent: 0; text-align: center;"><a href="index.xhtml">Go to Index</a></p>
    </div>
  </body>
</html>''')


def write_metrics_xhtml(
    metrics: Dict, index: int, file_prefix: str,
    book_language: str, output_folder: str
) -> int:
    """Writes the Text Stats page. Returns the next available file index."""
    filename = f"{file_prefix}_{str(index).zfill(4)}.xhtml"
    filepath = os.path.join(output_folder, filename)
    wpp = WORDS_PER_PAGE_ESTIMATE

    with open(filepath, "w", encoding="utf-8") as f:
        f.write(f'''<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="{book_language}">
  <head>
    <meta charset="UTF-8"/>
    <title>Text Stats</title>
    <link rel="stylesheet" href="../Styles/Style001.css" type="text/css"/>
  </head>
  <body>
    <div class="centered" style="text-align: center; margin-top: 50px;">
      <h1 style="text-align: center;">Text Stats</h1>
      <p style="text-align: center;">Est. Pages: <b>{metrics["estimated_pages"]}</b> ({wpp} WPP)</p>
      <p style="text-align: center;">Avg. W/Sentence: <b>{metrics["avg_words_per_sentence"]:.1f}</b></p>
      <p style="text-align: center;">Total Sentences: <b>{metrics["total_sentences"]:,}</b></p>
      <p style="text-align: center;">Total Words: <b>{metrics["total_words"]:,}</b></p>
      <p style="text-align: center;">Chars (Clean): <b>{metrics["total_characters_clean"]:,}</b></p>
      <p style="margin-top: 40px; text-align: center;"><a href="index.xhtml">Go to Index</a></p>
    </div>
  </body>
</html>''')
    return index + 1


def write_index_xhtml(
    toc_entries: List[Dict], file_prefix: str,
    start_index: int, book_language: str, output_folder: str
) -> None:
    """Writes the visual index.xhtml page with a nested TOC."""

    def write_toc_recursive(f, entries: List[Dict], depth: int = 0) -> None:
        """Recursively writes nested <ul> TOC lists."""
        groups: Dict[str, List] = {}
        for entry in entries:
            if len(entry["levels"]) > depth:
                key = entry["levels"][depth]
                groups.setdefault(key, []).append(entry)

        if not groups:
            return

        indent = " " * (12 + depth * 4)
        f.write(indent + "<ul>\n")
        for key, subentries in groups.items():
            item = subentries[0]
            is_terminal = len(item["levels"]) == depth + 1
            link = item["file"] if is_terminal else next(
                (e.get("file") for e in subentries if e.get("file")), None
            )
            style = f"style='margin-left: {depth * 1.5}em; margin-top: 0.2em; text-align: left;'"
            f.write(" " * (12 + (depth + 1) * 4) + f"<li {style}>")
            if link:
                f.write(f'<a href="{link}">{html.escape(key)}</a>')
            else:
                f.write(html.escape(key))
            deeper = [e for e in subentries if len(e["levels"]) > depth + 1]
            if deeper:
                f.write("\n")
                write_toc_recursive(f, deeper, depth + 1)
                f.write(" " * (12 + (depth + 1) * 4))
            f.write("</li>\n")
        f.write(indent + "</ul>\n")

    index_file = os.path.join(output_folder, "index.xhtml")
    metrics_link = f"{file_prefix}_{str(start_index + 1).zfill(4)}.xhtml"

    with open(index_file, "w", encoding="utf-8") as f:
        f.write(f'''<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="{book_language}">
    <head>
        <meta charset="UTF-8"/>
        <title>Index</title>
        <link rel="stylesheet" href="../Styles/Style001.css" type="text/css"/>
    </head>
    <body>
        <div class="centered toc-visual" style="margin-top: 3em; text-align: center;">
            <h2 style="margin-bottom: 1em;">Index</h2>
            <p style="margin: 0.5em 0;"><a href="{metrics_link}">Text Stats</a></p>
''')
        write_toc_recursive(f, toc_entries)
        f.write('''        </div>
    </body>
</html>
''')


def calculate_metrics(content_lines: List[str]) -> Dict:
    """Counts sentences, words, and characters from the content lines."""
    total_sentences = 0
    total_words = 0
    total_chars = 0

    for line in content_lines:
        # Skip structural markers and special lines
        if line in ("===", "• • •"):
            continue
        if line.startswith("[") and line.endswith("]"):
            continue
        if line.startswith("@img:"):
            continue
        if line.startswith("#"):
            continue

        total_sentences += 1
        words = line.split()
        total_words += len(words)
        total_chars += len(line.replace(' ', ''))

    estimated_pages = ceil(total_words / WORDS_PER_PAGE_ESTIMATE) if total_words > 0 else 0
    avg_wps = (total_words / total_sentences) if total_sentences > 0 else 0.0

    return {
        "total_sentences": total_sentences,
        "total_words": total_words,
        "total_characters_clean": total_chars,
        "estimated_pages": estimated_pages,
        "avg_words_per_sentence": avg_wps,
    }


# =============================================================
# === MODE A: SENTENCE PER XHTML
# =============================================================

def write_sentence_xhtml(
    sentence_text: str, index: int, file_prefix: str,
    book_language: str, output_folder: str
) -> int:
    """Writes a single sentence as its own XHTML file. Returns the next index."""
    filename = f"{file_prefix}_{str(index).zfill(4)}.xhtml"
    filepath = os.path.join(output_folder, filename)
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(f'''<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="{book_language}">
  <head>
    <meta charset="UTF-8"/>
    <title>Page {index}</title>
    <link rel="stylesheet" href="../Styles/Style001.css" type="text/css"/>
  </head>
  <body>
    <div class="centered">{escape_and_allow_html_tags(sentence_text)}</div>
  </body>
</html>''')
    return index + 1


def write_heading_xhtml(
    level_titles: List[str], index: int, file_prefix: str,
    book_language: str, output_folder: str
) -> int:
    """Writes a heading (level marker) as its own XHTML file. Returns the next index."""
    current_title = level_titles[-1]
    current_level = len(level_titles)
    tag = min(current_level + 1, 6)  # L1 -> h2, L2 -> h3, etc.

    filename = f"{file_prefix}_{str(index).zfill(4)}.xhtml"
    filepath = os.path.join(output_folder, filename)
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(f'''<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="{book_language}">
  <head>
    <meta charset="UTF-8"/>
    <title>{html.escape(current_title)}</title>
    <link rel="stylesheet" href="../Styles/Style001.css" type="text/css"/>
  </head>
  <body>
    <div class="context">
      <h{tag}>{html.escape(current_title)}</h{tag}>
    </div>
  </body>
</html>''')
    return index + 1


def write_image_xhtml(
    img_file: str, alt_text: str, index: int, file_prefix: str,
    book_language: str, output_folder: str, images_folder: str
) -> int:
    """Writes an image reference as its own XHTML file. Returns the next index."""
    filename = f"{file_prefix}_{str(index).zfill(4)}.xhtml"
    filepath = os.path.join(output_folder, filename)
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(f'''<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="{book_language}">
  <head>
    <meta charset="UTF-8"/>
    <title>Image: {html.escape(img_file)}</title>
    <link rel="stylesheet" href="../Styles/Style001.css" type="text/css"/>
  </head>
  <body>
    <div class="image-page">
      <figure>
        <img src="../{images_folder}/{html.escape(img_file)}" alt="{html.escape(alt_text)}" />
        <figcaption>{html.escape(alt_text)}</figcaption>
      </figure>
    </div>
  </body>
</html>''')
    return index + 1


def flush_sentence_buffer(
    buffer: List[str], counter: int, file_prefix: str,
    book_language: str, output_folder: str
) -> int:
    """
    Writes each sentence in the buffer as its own XHTML file.
    The last sentence in each paragraph gets a ❖ end-of-paragraph marker.
    Returns the updated counter.
    """
    if not buffer:
        return counter
    for i, sentence in enumerate(buffer):
        text = sentence + " ❖" if i == len(buffer) - 1 else sentence
        counter = write_sentence_xhtml(text, counter, file_prefix, book_language, output_folder)
    return counter


def run_sentence_per_xhtml(
    content_lines: List[str], metadata: Dict, counter: int
) -> Tuple[List[Dict], List[str]]:
    """
    Fragmentation strategy: one XHTML per sentence.
    Headings, images, and separators each get their own XHTML too.
    Returns (toc_entries, missing_images).
    """
    file_prefix   = metadata.get("PREFIX", "book")
    book_language = metadata.get("LANGUAGE", "en")

    toc_entries    = []
    missing_images = []
    sentence_buffer = []

    for line in content_lines:

        if line.startswith("[") and line.endswith("]"):
            # Flush any pending sentences before writing the heading
            counter = flush_sentence_buffer(
                sentence_buffer, counter, file_prefix, book_language, OUTPUT_FOLDER
            )
            sentence_buffer = []

            level_titles = line[1:-1].split(" > ")
            filename = f"{file_prefix}_{str(counter).zfill(4)}.xhtml"
            counter = write_heading_xhtml(
                level_titles, counter, file_prefix, book_language, OUTPUT_FOLDER
            )
            toc_entries.append({"levels": level_titles, "file": filename})

        elif line.startswith("@img:"):
            counter = flush_sentence_buffer(
                sentence_buffer, counter, file_prefix, book_language, OUTPUT_FOLDER
            )
            sentence_buffer = []

            parts    = line[5:].split("|", 1)
            img_file = parts[0].strip()
            alt_text = parts[1].strip() if len(parts) > 1 else ""

            # Warn if the image file does not exist on disk
            if not os.path.isfile(os.path.join(IMAGES_FOLDER, img_file)):
                missing_images.append(img_file)

            counter = write_image_xhtml(
                img_file, alt_text, counter, file_prefix,
                book_language, OUTPUT_FOLDER, IMAGES_FOLDER
            )

        elif line == "• • •":
            # Section separator — flush buffer, write separator as its own page
            counter = flush_sentence_buffer(
                sentence_buffer, counter, file_prefix, book_language, OUTPUT_FOLDER
            )
            sentence_buffer = []
            counter = write_sentence_xhtml(
                "• • •", counter, file_prefix, book_language, OUTPUT_FOLDER
            )

        elif line == "===":
            # Paragraph end — flush the sentence buffer
            counter = flush_sentence_buffer(
                sentence_buffer, counter, file_prefix, book_language, OUTPUT_FOLDER
            )
            sentence_buffer = []

        else:
            # Regular sentence — accumulate in buffer
            sentence_buffer.append(line)

    # Flush any remaining sentences at end of file
    counter = flush_sentence_buffer(
        sentence_buffer, counter, file_prefix, book_language, OUTPUT_FOLDER
    )

    return toc_entries, missing_images


# =============================================================
# === MODE B: CHAPTER PER XHTML
# =============================================================

def render_chapter_buffer_to_html(
    section_buffer: List[str], images_folder: str
) -> str:
    """
    Converts a list of buffered content lines into a block of HTML.
    Sentences are joined into <p> tags at each === boundary.
    Headings (L3+), images, and separators are rendered inline.
    """
    html_blocks: List[str] = []
    paragraph_lines: List[str] = []

    def flush_paragraph() -> None:
        nonlocal paragraph_lines
        if paragraph_lines:
            text = " ".join(paragraph_lines).strip()
            if text:
                html_blocks.append(f"<p>{escape_and_allow_html_tags(text)}</p>")
            paragraph_lines = []

    for line in section_buffer:
        if not line.strip():
            continue

        if line.startswith("[") and line.endswith("]"):
            # L3+ heading — flush paragraph, render as heading tag
            flush_paragraph()
            parts = line[1:-1].split(" > ")
            title = parts[-1]
            level = len(parts)
            tag = min(level + 1, 6)  # L3 -> h4, L4 -> h5, etc.
            html_blocks.append(f"<h{tag}>{html.escape(title)}</h{tag}>")

        elif line.startswith("@img:"):
            flush_paragraph()
            parts    = line[5:].split("|", 1)
            img_file = parts[0].strip()
            alt_text = html.escape(parts[1].strip() if len(parts) > 1 else "")
            html_blocks.append(f'''
    <div class="image-page">
      <figure>
        <img src="../{images_folder}/{html.escape(img_file)}" alt="{alt_text}" />
        <figcaption>{alt_text}</figcaption>
      </figure>
    </div>''')

        elif line == "• • •":
            # Visual section separator
            flush_paragraph()
            html_blocks.append('<p class="separator">• • •</p>')

        elif line == "===":
            # Paragraph boundary
            flush_paragraph()

        else:
            # Sentence line — accumulate into current paragraph
            paragraph_lines.append(line)

    flush_paragraph()
    return "\n".join(html_blocks)


def write_chapter_xhtml(
    title: str, content_html: str, filename: str,
    base_level: int, book_language: str, output_folder: str
) -> None:
    """Writes a full chapter (L1 or L2 section) as a single XHTML file."""
    primary_tag = f"h{min(base_level, 2)}"
    filepath = os.path.join(output_folder, filename)
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(f'''<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="{book_language}">
    <head>
        <meta charset="UTF-8"/>
        <title>{html.escape(title)}</title>
        <link rel="stylesheet" href="../Styles/Style001.css" type="text/css"/>
    </head>
    <body>
        <div class="section-container">
            <{primary_tag}>{html.escape(title)}</{primary_tag}>
            {content_html}
        </div>
    </body>
</html>''')
    print(f"   > Chapter written: {filename}")


def run_chapter_per_xhtml(
    content_lines: List[str], metadata: Dict, counter: int
) -> Tuple[List[Dict], List[str]]:
    """
    Fragmentation strategy: one XHTML per Level 1 or Level 2 section.
    L3+ headings, images, and text are rendered inline within the chapter file.
    Returns (toc_entries, missing_images).
    """
    file_prefix   = metadata.get("PREFIX", "book")
    book_language = metadata.get("LANGUAGE", "en")

    toc_entries    = []
    missing_images = []

    section_buffer: List[str] = []
    section_title: str        = None
    section_file: str         = None
    section_base_level: int   = 0

    def flush_current_section() -> None:
        """Renders and writes the buffered section to disk."""
        nonlocal section_buffer
        if section_file and section_buffer:
            print(f"   > Rendering section: {section_title}")
            content_html = render_chapter_buffer_to_html(section_buffer, IMAGES_FOLDER)
            write_chapter_xhtml(
                section_title, content_html, section_file,
                section_base_level, book_language, OUTPUT_FOLDER
            )
        section_buffer = []

    for line in content_lines:

        if line.startswith("[") and line.endswith("]"):
            parts = line[1:-1].split(" > ")
            level = len(parts)

            if level <= 2:
                # L1 or L2 — this starts a new chapter file
                flush_current_section()

                section_title      = parts[-1]
                section_file       = f"{file_prefix}_{str(counter).zfill(4)}.xhtml"
                section_base_level = level

                toc_entries.append({"levels": parts, "file": section_file})
                counter += 1
                section_buffer = []

            else:
                # L3+ — accumulate as inline heading within the current chapter
                if section_file:
                    section_buffer.append(line)

        elif section_file:
            # Check image existence before buffering
            if line.startswith("@img:"):
                img_file = line[5:].split("|", 1)[0].strip()
                if not os.path.isfile(os.path.join(IMAGES_FOLDER, img_file)):
                    missing_images.append(img_file)
            section_buffer.append(line)

    # Write the final section
    flush_current_section()

    return toc_entries, missing_images


# =============================================================
# === MAIN
# =============================================================

def main() -> None:

    # --- 1. Read metadata and content ---
    try:
        metadata, content_lines = extract_metadata_and_content(INPUT_FILE)
    except (FileNotFoundError, ValueError) as e:
        print(f"❌ {e}")
        exit(1)

    # --- 2. Read book-level variables ---
    book_title    = metadata.get("TITLE",           "Untitled Book")
    book_subtitle = metadata.get("SUBTITLE",         "")
    book_author   = metadata.get("AUTHOR",           "")
    book_language = metadata.get("LANGUAGE",         "en")
    file_prefix   = metadata.get("PREFIX",           "book")
    cover_art     = metadata.get("COVER_IMAGE_ART",  "cover_art.jpg")
    fragment_mode = metadata.get("FRAGMENT_MODE",    MODE_SENTENCE)

    # Validate fragment mode
    if fragment_mode not in (MODE_SENTENCE, MODE_CHAPTER):
        print(f"⚠️  Unknown FRAGMENT_MODE '{fragment_mode}'. Defaulting to '{MODE_SENTENCE}'.")
        fragment_mode = MODE_SENTENCE

    cover_art_source  = os.path.join(IMAGES_FOLDER, cover_art)
    cover_output_path = os.path.join(IMAGES_FOLDER, "cover.jpg")
    cover_image_ref   = "cover.jpg"

    os.makedirs(OUTPUT_FOLDER, exist_ok=True)
    os.makedirs(IMAGES_FOLDER, exist_ok=True)

    print(f"\n📖 Book:   {book_title}")
    print(f"👤 Author: {book_author}")
    print(f"🗂  Mode:   {fragment_mode}\n")

    # --- 3. Calculate text metrics ---
    metrics = calculate_metrics(content_lines)
    print(f"✨ Metrics: {metrics['total_sentences']} sentences, "
          f"{metrics['total_words']} words, "
          f"~{metrics['estimated_pages']} pages")

    # --- 4. Generate cover image ---
    generate_cover_image(book_title, book_subtitle, book_author, cover_art_source, cover_output_path)

    # --- 5. Write cover XHTML (always index 1) ---
    cover_filename = f"{file_prefix}_{str(START_INDEX).zfill(4)}.xhtml"
    write_cover_xhtml(cover_filename, book_title, cover_image_ref, book_language, OUTPUT_FOLDER, IMAGES_FOLDER)

    # --- 6. Write metrics XHTML (always index 2) ---
    counter = START_INDEX + 1
    counter = write_metrics_xhtml(metrics, counter, file_prefix, book_language, OUTPUT_FOLDER)

    # --- 7. Run the selected fragmentation mode ---
    print(f"\n⚙️  Running fragmentation mode: {fragment_mode}")

    if fragment_mode == MODE_SENTENCE:
        toc_entries, missing_images = run_sentence_per_xhtml(content_lines, metadata, counter)
    else:
        toc_entries, missing_images = run_chapter_per_xhtml(content_lines, metadata, counter)

    # --- 8. Write index.xhtml ---
    write_index_xhtml(toc_entries, file_prefix, START_INDEX, book_language, OUTPUT_FOLDER)

    # --- 9. Save toc_data.json for Script 03 ---
    toc_path = os.path.join(OUTPUT_FOLDER, "toc_data.json")
    with open(toc_path, "w", encoding="utf-8") as f:
        json.dump(toc_entries, f, indent=4)
    print(f"\n✅ TOC data saved to: {toc_path}")

    # --- 10. Report missing images ---
    if missing_images:
        print("\n❌ Missing image files referenced in content:")
        for img in missing_images:
            print(f"   - {img}")
    else:
        print("✅ All image references verified.")

    print(f"\n✅ XHTML generation complete. Ready for Script 03.")


if __name__ == "__main__":
    main()