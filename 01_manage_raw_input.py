import re
import os
from typing import Tuple, List

# =============================================================
# === SCRIPT 01 — Raw Input Preprocessor
# === Input:  raw_content.txt
# === Output: epub_parts/input01.txt
# =============================================================
# Cleans and normalizes raw text into a structured line-by-line
# format ready for Script 02. Each sentence gets its own line,
# separated by === markers. Hierarchy, images, and separators
# are passed through as special tokens.
# =============================================================


# =============================================================
# === CONFIGURATION
# =============================================================

INPUT_FILE  = "raw_content.txt"   # Raw source file
OUTPUT_DIR  = "epub_parts"        # Output directory
OUTPUT_FILE = os.path.join(OUTPUT_DIR, "input01.txt")

HEADER_DELIMITER = "=== START OF CONTENT ==="


# =============================================================
# === PROTECTION DICTIONARIES
# These map known tokens (abbreviations, titles, acronyms) to
# placeholder strings so their internal periods don't trigger
# sentence splitting. Restored after splitting is done.
# =============================================================

# Common abbreviations
ABBREVIATIONS = {
    "c.":    "c__DOT__",
    "e.g.":  "e__DOT__g__DOT__",
    "i.e.":  "i__DOT__e__DOT__",
    "etc.":  "etc__DOT__",
    "a. C.": "a__DOT__C__DOT__",
    "d. C.": "d__DOT__C__DOT__",
    "P.M.":  "P__DOT__M__DOT__",
    "A.M.":  "A__DOT__M__DOT__",
    "P.S.":  "P__DOT__S__DOT__",
    "U.S.":  "U__DOT__S__DOT__",
    "vs.":   "vs__DOT__",
}

# Professional titles
TITLES = {
    "Mr.":   "Mr__DOT__",
    "Mrs.":  "Mrs__DOT__",
    "Ms.":   "Ms__DOT__",
    "Dr.":   "Dr__DOT__",
    "Prof.": "Prof__DOT__",
    "Sr.":   "Sr__DOT__",
    "Jr.":   "Jr__DOT__",
    "St.":   "St__DOT__",
}

# Acronyms with internal periods (e.g. U.S.A., O.W.L.)
# Sorted by length descending to prevent partial matches
ACRONYMS = {
    "O.W.L.":  "O__DOT__W__DOT__L__DOT__",
    "D.A.":    "D__DOT__A__DOT__",
    "N.E.W.T.":"N__DOT__E__DOT__W__DOT__T__DOT__",
    "S.P.E.W.":"S__DOT__P__DOT__E__DOT__W__DOT__",
    "R.A.B.":  "R__DOT__A__DOT__B__DOT__",
    "L.A.":    "L__DOT__A__DOT__",
    "U.S.A.":  "U__DOT__S__DOT__A__DOT__",
}
SORTED_ACRONYMS = sorted(ACRONYMS.items(), key=lambda item: len(item[0]), reverse=True)


# =============================================================
# === ELLIPSIS PROTECTION HELPERS
# Defined once here at module level — NOT inside the loop.
# Uses a safe token format that avoids accidental collisions
# during restoration (no D or S characters in the marker itself).
# =============================================================

# Token format: __ELL|<encoded>|__
# Dots replaced with 0, spaces replaced with 1
# Using | as delimiter avoids conflicts with D/S in content

def protect_ellipsis(match: re.Match) -> str:
    """Replaces an ellipsis sequence with a safe placeholder token."""
    original = match.group(0)
    encoded = original.replace('.', '0').replace(' ', '1')
    return f"__ELL|{encoded}|__"

def restore_ellipsis(match: re.Match) -> str:
    """Restores an ellipsis placeholder token back to its original form."""
    token = match.group(0)
    # Extract only the encoded content between the pipes
    encoded = token[6:-3]  # strips "__ELL|" (6 chars) and "|__" (3 chars)
    return encoded.replace('0', '.').replace('1', ' ')

# Regex that matches 3 or more dots with optional spaces between them
# Handles: "...", "....", ". . .", ". . . .", ".....". etc.
ELLIPSIS_PATTERN = re.compile(r'\.\s*\.\s*\.[\s\.]*')
ELLIPSIS_TOKEN_PATTERN = re.compile(r'__ELL\|[01]+\|__')


# =============================================================
# === HELPER FUNCTIONS
# =============================================================

def split_header_and_content(file_path: str) -> Tuple[str, List[str]]:
    """
    Reads the raw input file and separates the metadata header
    from the main text content.

    Returns:
        header_block: The full header string (including delimiter),
                      to be written as-is to the output file.
        raw_lines:    A list of non-empty, stripped content lines.
    """
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            full_content = f.read()
    except FileNotFoundError:
        print(f"❌ Error: Input file '{file_path}' not found.")
        exit(1)

    if HEADER_DELIMITER not in full_content:
        print("⚠️  Warning: Header delimiter not found. Processing entire file as content.")
        header_block = ""
        content_block = full_content
    else:
        header_block, content_block = full_content.split(HEADER_DELIMITER, 1)
        # Re-attach the delimiter so the output file stays self-contained
        header_block += HEADER_DELIMITER + "\n"

    # Strip empty lines — each non-empty line is processed individually
    raw_lines = [line.strip() for line in content_block.split('\n') if line.strip()]

    return header_block, raw_lines


def protect_tokens(line: str) -> str:
    """
    Replaces all known dot-containing tokens with safe placeholders
    so their periods don't interfere with sentence splitting.
    Order: ellipsis first, then acronyms (longest first), then
    abbreviations and titles.
    """
    # Ellipsis must go first — before any other dot replacement
    line = ELLIPSIS_PATTERN.sub(protect_ellipsis, line)

    # Acronyms sorted longest-first to avoid partial matches (e.g. U.S. inside U.S.A.)
    for token, placeholder in SORTED_ACRONYMS:
        line = line.replace(token, placeholder)

    for token, placeholder in ABBREVIATIONS.items():
        line = line.replace(token, placeholder)

    for token, placeholder in TITLES.items():
        line = line.replace(token, placeholder)

    return line


def restore_tokens(sentence: str) -> str:
    """
    Restores all placeholders back to their original text after
    sentence splitting is complete.
    """
    # Restore ellipsis tokens
    sentence = ELLIPSIS_TOKEN_PATTERN.sub(restore_ellipsis, sentence)

    # Restore acronyms
    for token, placeholder in SORTED_ACRONYMS:
        sentence = sentence.replace(placeholder, token)

    # Restore abbreviations
    for token, placeholder in ABBREVIATIONS.items():
        sentence = sentence.replace(placeholder, token)

    # Restore titles
    for token, placeholder in TITLES.items():
        sentence = sentence.replace(placeholder, token)

    # Restore numbered list dots (e.g. "1__NUMDOT__" -> "1.")
    sentence = re.sub(r'(\d+)__NUMDOT__\s*', r'\1. ', sentence)

    return sentence.strip()


def split_into_sentences(line: str) -> List[str]:
    """
    Splits a line of text into individual sentences.
    Assumes protect_tokens() has already been applied.

    Split triggers:
      - Period, exclamation, or question mark followed by a space
        and an uppercase letter or opening quote.
      - Period, exclamation, or question mark at the end of the line
        (optionally followed by closing quotes/brackets).
    """
    # Split on punctuation followed by space + uppercase or quote
    line = re.sub(r'([.!?])\s+(?=[A-ZÁÉÍÓÚÑ""\'\s])', r'\1__SPLIT__', line)
    # Split on punctuation at end of line
    line = re.sub(r'([.!?])([""\'\]]?)$', r'\1\2__SPLIT__', line)

    return [s.strip() for s in line.split('__SPLIT__') if s.strip()]


def process_text_line(line: str, output_lines: List[str]) -> None:
    """
    Processes a single raw text line through the full pipeline:
      1. Clean invisible characters and citation markers
      2. Protect numbered list dots
      3. Protect ellipsis and known abbreviation tokens
      4. Split into sentences
      5. Restore all tokens
      6. Append to output, joining orphan closing quotes to previous line
    Always appends a === marker at the end of the line's output block.
    """
    # 1. Remove invisible characters and Wikipedia-style citation markers
    line = re.sub(r"\[\d+\]|\[citation needed\]", "", line, flags=re.IGNORECASE)
    line = line.replace('\u200b', '').replace('\u200c', '')

    # 2. Protect numbered list dots so "1. Item" doesn't split
    line = re.sub(r'^\s*(\d+)\.\s*', r'\1__NUMDOT__ ', line)

    # 3. Protect ellipsis and known tokens
    line = protect_tokens(line)

    # 4. Split into sentences
    sentences = split_into_sentences(line)

    # 5. Restore tokens and collect results
    restored = [restore_tokens(s) for s in sentences]

    # 6. Append to output
    for sentence in restored:
        if not sentence:
            continue
        # Join orphan closing punctuation to the previous sentence
        # e.g. a closing quote that ended up alone after splitting
        if sentence[0] in ["'", '"', "\u201d", "\u2019", "]", ")"] \
                and output_lines \
                and output_lines[-1] != "===":
            prev = output_lines.pop()
            output_lines.append(prev + " " + sentence)
        else:
            output_lines.append(sentence)

    output_lines.append("===")


# =============================================================
# === MAIN
# =============================================================

def main() -> None:
    full_header, raw_lines = split_header_and_content(INPUT_FILE)
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    output_lines: List[str] = []
    current_levels: dict = {}

    for line in raw_lines:

        # --- Section hierarchy markers: #level1, #level2, etc. ---
        if line.lower().startswith("#level"):
            match = re.match(r"#level(\d+):\s*(.+)", line, re.IGNORECASE)
            if match:
                level = int(match.group(1))
                title = match.group(2).strip()
                current_levels[level] = title

                # Remove any deeper levels that are now out of scope
                for key in list(current_levels.keys()):
                    if key > level:
                        del current_levels[key]

                # Build breadcrumb hierarchy string: "Level1 > Level2"
                hierarchy = " > ".join(current_levels[i] for i in sorted(current_levels))
                output_lines.append(f"[{hierarchy}]")
                output_lines.append("===")

        # --- Section separator: • • • ---
        elif line.strip() == "• • •":
            output_lines.append("• • •")
            output_lines.append("===")

        # --- Inline image reference: @img: filename | alt text ---
        elif line.lower().startswith("@img:"):
            output_lines.append(line)
            output_lines.append("===")

        # --- Skip metadata keys that may appear in content block ---
        # (title:/subtitle: are already in the header, not repeated)
        elif line.lower().startswith("title:") or line.lower().startswith("subtitle:"):
            continue

        # --- Regular text line: clean, split, restore ---
        else:
            process_text_line(line, output_lines)

    # Write output file
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.write(full_header)
        f.write("\n".join(output_lines))
        f.write("\n")

    print(f"✅ Preprocessing complete. Output saved to: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()