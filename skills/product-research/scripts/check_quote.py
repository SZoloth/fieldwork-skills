"""Find a contiguous excerpt in a public plain-text source supplied by the caller."""

import argparse
from pathlib import Path
import re


def normalize(text):
    punctuation = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"'})
    return " ".join(text.translate(punctuation).casefold().split())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="UTF-8 plain-text source")
    parser.add_argument("excerpt")
    args = parser.parse_args()
    excerpt = normalize(args.excerpt)
    if not excerpt:
        parser.error("provide a nonempty excerpt")
    try:
        source = normalize(args.source.read_text(encoding="utf-8"))
    except (OSError, UnicodeError) as error:
        parser.exit(2, f"Cannot read source: {error}\n")
    if not re.search(r"(?<!\w)" + re.escape(excerpt) + r"(?!\w)", source):
        parser.exit(1, "Excerpt missing. Open the source and check the wording.\n")
    print("Excerpt found. Read the surrounding passage to check its meaning.")


if __name__ == "__main__":
    main()
