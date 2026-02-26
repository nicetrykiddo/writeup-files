#!/usr/bin/env python3
"""
Convert Obsidian markdown to Chirpy Jekyll format
Handles: YAML front matter, image syntax, tags, and copies images
"""

import os
import re
import shutil
import argparse
from datetime import datetime
from pathlib import Path

# Optional YAML parsing for strict detection/formatting
try:
    import yaml
except Exception:
    yaml = None

# Configuration
SOURCE_DIR = Path(".")  # Root of writeups repo
OUTPUT_DIR = Path("converted")
IMAGES_SOURCE = Path("images")
IMAGES_DEST = OUTPUT_DIR / "assets" / "img" / "posts"

# Files/folders to process (add your writeup folders here)
INCLUDE_PATTERNS = [
    "Advent Of Cyber 2025/*.md",
    "Love at First Breach/*.md",
]

# Files to exclude
EXCLUDE_FILES = ["README.md", "TODO.md", ".gitignore"]
# Top-level directories to ignore when scanning for markdown files
EXCLUDE_DIRS = {'.github', '.obsidian', 'images', 'scripts', '.git', 'converted'}

def extract_obsidian_tags(content):
    """Extract Obsidian tags from #tag format at top of file"""
    tags = []
    lines = content.split('\n')
    
    # Look for tags in first few lines
    for line in lines[:5]:
        line = line.strip()
        if line.startswith('#') and ' ' not in line:
            # It's a tag like #insane #aoc25
            tags.extend([tag.strip('#') for tag in line.split() if tag.startswith('#')])
    
    return tags


def detect_yaml_frontmatter(content):
    """Detect YAML frontmatter at the start of a file.

    Returns (has_frontmatter: bool, frontmatter_text: str or None, parsed: dict or None)
    Detection rules:
    - Must start with a line containing only '---' (allowing leading BOM)
    - A closing '---' or '...' must appear on its own line later
    - If PyYAML is available, the block must parse as YAML (mapping or null)
    """
    if not content:
        return False, None, None

    # Handle optional UTF-8 BOM
    if content.startswith('\ufeff'):
        content = content[1:]

    # Must begin with '---' on the very first non-empty line
    lines = content.splitlines()
    if not lines:
        return False, None, None
    if not re.match(r'^---\s*$', lines[0]):
        return False, None, None

    # Find closing delimiter
    for idx in range(1, len(lines)):
        if re.match(r'^(---|\.{3})\s*$', lines[idx]):
            fm_text = '\n'.join(lines[1:idx])
            # If yaml available, try parsing to avoid false positives
            if yaml:
                try:
                    parsed = yaml.safe_load(fm_text)
                    # Parsed YAML mapping (or None) is acceptable
                    if isinstance(parsed, (dict, type(None))):
                        return True, fm_text, parsed
                    else:
                        return False, None, None
                except Exception:
                    return False, None, None
            else:
                # Fallback heuristic: require at least one key:value pattern
                if re.search(r'^[\w"\']+\s*:\s*', fm_text, re.M):
                    return True, fm_text, None
                return False, None, None

    return False, None, None


def split_frontmatter(content):
    """Return (frontmatter_block, body). frontmatter_block includes the opening/closing delimiters if present."""
    if not content:
        return None, ''
    if content.startswith('\ufeff'):
        content = content[1:]
    lines = content.splitlines(True)  # keep line endings
    if not lines or not re.match(r'^---\s*\n$', lines[0]):
        return None, content

    # find closing delimiter line
    for idx in range(1, len(lines)):
        if re.match(r'^(---|\.{3})\s*\n$', lines[idx]):
            fm_block = ''.join(lines[: idx + 1])
            body = ''.join(lines[idx + 1 :])
            return fm_block, body

    return None, content


def convert_obsidian_images(content, source_file, post_slug):
    """
    Convert Obsidian image syntax to Jekyll
    ![[image.png]] -> ![image](/assets/img/posts/post-slug/image.png)
    Also copies images to correct location
    """
    # Find all Obsidian image references
    pattern = r'!\[\[([^\]]+\.(png|jpg|jpeg|gif|webp))\]\]'
    
    def replace_image(match):
        image_name = match.group(1)
        
        # Search for image in images directory
        source_image = None
        for root, dirs, files in os.walk(IMAGES_SOURCE):
            if image_name.lower() in [f.lower() for f in files]:
                # Find exact match (case-insensitive)
                for f in files:
                    if f.lower() == image_name.lower():
                        source_image = Path(root) / f
                        break
                break
        
        if source_image and source_image.exists():
            # Create destination directory for this post's images
            dest_dir = IMAGES_DEST / post_slug
            dest_dir.mkdir(parents=True, exist_ok=True)
            
            # Copy image
            dest_image = dest_dir / source_image.name
            shutil.copy2(source_image, dest_image)
            print(f"  ✓ Copied image: {source_image.name}")
            
            # Return Jekyll-formatted image
            return f"![{source_image.stem}](/assets/img/posts/{post_slug}/{source_image.name})"
        else:
            print(f"  ⚠ Image not found: {image_name}")
            return f"![{image_name}](IMAGE_NOT_FOUND)"
    
    return re.sub(pattern, replace_image, content)


def create_yaml_frontmatter(title, tags, date=None):
    """Generate Chirpy Jekyll YAML front matter"""
    if date is None:
        date = datetime.now().strftime("%Y-%m-%d %H:%M:%S +0000")
    
    # Determine categories based on tags/title
    categories = ["CTF"]
    if "tryhackme" in title.lower() or "thm" in tags:
        categories.append("TryHackMe")
    elif "hackthebox" in title.lower() or "htb" in tags:
        categories.append("HackTheBox")
    # Ensure tags and categories are lists of strings
    tags = [str(t) for t in tags]
    categories = [str(c) for c in categories]

    # Prefer using PyYAML if available to create valid YAML. Fall back to inline lists.
    fm_dict = {
        'title': title,
        'date': date,
        'categories': categories,
        'tags': tags,
    }

    if yaml:
        # Use flow style for lists to match desired `[a, b]` formatting
        try:
            dumped = yaml.safe_dump(fm_dict, default_flow_style=True, sort_keys=False)
            frontmatter = f"---\n{dumped}---\n\n"
            return frontmatter
        except Exception:
            pass

    # Fallback formatting (inline lists)
    def _q(s):
        return '"' + s.replace('"', '\\"') + '"'

    categories_str = '[' + ', '.join([_q(c) for c in categories]) + ']'
    tags_str = '[' + ', '.join([_q(t) for t in tags]) + ']'

    frontmatter = (
        '---\n'
        f'title: "{title}"\n'
        f'date: {date}\n'
        f'categories: {categories_str}\n'
        f'tags: {tags_str}\n'
        '---\n\n'
    )
    return frontmatter


def slugify(text):
    """Convert title to URL-friendly slug"""
    text = text.lower()
    text = re.sub(r'[^\w\s-]', '', text)
    text = re.sub(r'[-\s]+', '-', text)
    return text.strip('-')


def process_markdown_file(file_path, force=False):
    """Convert a single markdown file from Obsidian to Jekyll format"""
    print(f"\nProcessing: {file_path}")
    
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()
    # Detect existing YAML frontmatter (on original content)
    has_fm, fm_text, parsed_fm = detect_yaml_frontmatter(content)
    if has_fm:
        fm_block, body = split_frontmatter(content)
    else:
        fm_block, body = None, content

    # Extract Obsidian tags from the body (not from frontmatter)
    obsidian_tags = extract_obsidian_tags(body)

    # Remove Obsidian tag lines from body
    lines = body.split('\n')
    cleaned_lines = []
    skip_next_hr = False

    for i, line in enumerate(lines):
        stripped = line.strip()
        # Skip tag lines at the top
        if i < 5 and stripped.startswith('#') and ' ' not in stripped:
            skip_next_hr = True
            continue
        # Skip horizontal rule after tags
        if skip_next_hr and stripped == '---':
            skip_next_hr = False
            continue
        cleaned_lines.append(line)

    body = '\n'.join(cleaned_lines).strip()

    # Determine title: prefer frontmatter title if present, else first heading or filename
    if has_fm and parsed_fm and isinstance(parsed_fm, dict) and 'title' in parsed_fm:
        title = str(parsed_fm['title'])
    else:
        title_match = re.search(r'^#\s+(.+)$', body, re.MULTILINE)
        if title_match:
            title = title_match.group(1).strip()
        else:
            title = file_path.stem.replace('-', ' ').title()
    
    # Determine slug for output (prefer frontmatter `slug`, then title,
    # then filename with any leading YYYY-MM-DD- stripped). This produces
    # filenames without a date prefix and keeps image folders stable.
    stem_stripped = re.sub(r'^\d{4}-\d{2}-\d{2}[-_]?','', file_path.stem)
    if has_fm and parsed_fm and isinstance(parsed_fm, dict) and 'slug' in parsed_fm:
        post_slug = slugify(str(parsed_fm['slug']))
    elif title:
        post_slug = slugify(title)
    else:
        post_slug = slugify(stem_stripped)

    # Convert images in the body using the computed slug
    converted_body = convert_obsidian_images(body, file_path, post_slug)

    # Decide frontmatter handling
    if fm_block and not force:
        # Keep user's frontmatter, don't overwrite
        final_content = fm_block + converted_body
    else:
        # Generate frontmatter (either because none existed or force=True)
        frontmatter = create_yaml_frontmatter(title, obsidian_tags)
        final_content = frontmatter + converted_body
    
    # Create output filename (slug-only, no date prefix)
    output_filename = f"{post_slug}.md"
    output_path = OUTPUT_DIR / "_posts" / output_filename
    
    # Ensure output directory exists
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    # Write converted file
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(final_content)
    
    print(f"  ✓ Converted to: {output_path}")
    return output_path


def main():
    """Main conversion process"""
    print("=" * 60)
    print("Obsidian → Chirpy Jekyll Converter")
    print("=" * 60)
    
    # Clean output directory
    if OUTPUT_DIR.exists():
        shutil.rmtree(OUTPUT_DIR)
    OUTPUT_DIR.mkdir(parents=True)
    
    # Find all markdown files to process
    files_to_process = []
    
    for pattern in INCLUDE_PATTERNS:
        for file_path in SOURCE_DIR.glob(pattern):
            if file_path.name not in EXCLUDE_FILES:
                files_to_process.append(file_path)
    # If patterns are provided, use them. Patterns may include '**' for recursion.
    for pattern in INCLUDE_PATTERNS:
        for file_path in SOURCE_DIR.glob(pattern):
            if not file_path.is_file():
                continue
            # Skip excluded filenames and files inside excluded dirs
            if file_path.name in EXCLUDE_FILES:
                continue
            if any(part in EXCLUDE_DIRS for part in file_path.parts):
                continue
            files_to_process.append(file_path)

    # If no files found and user likely wants all markdowns, fall back to recursive scan
    if not files_to_process:
        for file_path in SOURCE_DIR.rglob('*.md'):
            if not file_path.is_file():
                continue
            if file_path.name in EXCLUDE_FILES:
                continue
            if any(part in EXCLUDE_DIRS for part in file_path.parts):
                continue
            files_to_process.append(file_path)
    
    if not files_to_process:
        print("⚠ No markdown files found to process!")
        return
    
    print(f"\nFound {len(files_to_process)} file(s) to convert\n")
    
    # Process each file
    converted_count = 0
    parser = argparse.ArgumentParser(description='Convert Obsidian markdown to Chirpy Jekyll')
    parser.add_argument('--force', action='store_true', help='Overwrite existing frontmatter')
    args = parser.parse_args()

    for file_path in files_to_process:
        try:
            process_markdown_file(file_path, force=args.force)
            converted_count += 1
        except Exception as e:
            print(f"  ✗ Error processing {file_path}: {e}")
    
    print("\n" + "=" * 60)
    print(f"Conversion complete! {converted_count}/{len(files_to_process)} files processed")
    print(f"Output directory: {OUTPUT_DIR.absolute()}")
    print("=" * 60)


if __name__ == "__main__":
    main()
