#!/usr/bin/env python3
import re
import sys
from pathlib import Path

SRC = Path('.')
OUT = Path('converted') / '_posts'
PATTERNS = ['Advent Of Cyber 2025/*.md','Love at First Breach/*.md']

def slugify(s):
    s = s.lower()
    s = re.sub(r"[^a-z0-9\s-]","",s)
    s = re.sub(r"[\s-]+","-",s)
    return s.strip('-')

OUT.mkdir(parents=True, exist_ok=True)

files = []
for p in PATTERNS:
    files += list(SRC.glob(p))
if not files:
    files = list(SRC.rglob('*.md'))

for fp in files:
    txt = fp.read_text(encoding='utf-8')
    m = re.search(r"^---\s*\n(.*?)\n---\s*\n", txt, re.S)
    if not m:
        print(f"skip (no frontmatter): {fp}")
        continue
    fm = m.group(1)
    t = re.search(r"(?mi)^\s*title\s*:\s*(.+)$", fm)
    if not t:
        print(f"skip (no title in frontmatter): {fp}")
        continue
    title = t.group(1).strip()
    if (title[0] == title[-1]) and title[0] in ('"', "'"):
        title = title[1:-1]
    name = slugify(title) + '.md'
    outp = OUT / name
    outp.write_text(txt, encoding='utf-8')
    print(f"wrote: {outp}")

print('done')
#!/usr/bin/env python3
import os, re, shutil, argparse
from datetime import datetime
from pathlib import Path
try:
    import yaml
except Exception:
    yaml = None

SOURCE_DIR = Path('.')
OUTPUT_DIR = Path('converted')
IMAGES_SOURCE = Path('images')
IMAGES_DEST = OUTPUT_DIR / 'assets' / 'img' / 'posts'
INCLUDE_PATTERNS = [
    'Advent Of Cyber 2025/*.md',
    'Love at First Breach/*.md',
]
EXCLUDE_FILES = ['README.md', 'TODO.md', '.gitignore']
EXCLUDE_DIRS = {'.github', '.obsidian', 'images', 'scripts', '.git', 'converted'}

def extract_obsidian_tags(content):
    tags = []
    for line in content.split('\n')[:5]:
        s = line.strip()
        if s.startswith('#') and ' ' not in s:
            tags.extend([t.strip('#') for t in s.split() if t.startswith('#')])
    return tags


def detect_yaml_frontmatter(content):
    if not content:
        return False, None, None
    if content.startswith('\ufeff'):
        content = content[1:]
    lines = content.splitlines()
    if not lines or not re.match(r'^---\s*$', lines[0]):
        return False, None, None
    for idx in range(1, len(lines)):
        if re.match(r'^(---|\.{3})\s*$', lines[idx]):
            fm_text = '\n'.join(lines[1:idx])
            if yaml:
                try:
                    parsed = yaml.safe_load(fm_text)
                    if isinstance(parsed, (dict, type(None))):
                        return True, fm_text, parsed
                    return False, None, None
                except Exception:
                    return False, None, None
            if re.search(r'^[\w"\']+\s*:\s*', fm_text, re.M):
                return True, fm_text, None
            return False, None, None
    return False, None, None


def split_frontmatter(content):
    if not content:
        return None, ''
    if content.startswith('\ufeff'):
        content = content[1:]
    lines = content.splitlines(True)
    if not lines or not re.match(r'^---\s*\n$', lines[0]):
        return None, content
    for idx in range(1, len(lines)):
        if re.match(r'^(---|\.{3})\s*\n$', lines[idx]):
            return ''.join(lines[: idx + 1]), ''.join(lines[idx + 1 :])
    return None, content


def convert_obsidian_images(content, source_file, post_slug):
    pattern = r'!\[\[([^\]]+\.(png|jpg|jpeg|gif|webp))\]\]'
    def replace_image(m):
        image_name = m.group(1)
        source_image = None
        for root, dirs, files in os.walk(IMAGES_SOURCE):
            if image_name.lower() in [f.lower() for f in files]:
                for f in files:
                    if f.lower() == image_name.lower():
                        source_image = Path(root) / f
                        break
                break
        if source_image and source_image.exists():
            dest_dir = IMAGES_DEST / post_slug
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest_image = dest_dir / source_image.name
            shutil.copy2(source_image, dest_image)
            print(f"  ✓ Copied image: {source_image.name}")
            return f"![{source_image.stem}](/assets/img/posts/{post_slug}/{source_image.name})"
        print(f"  ⚠ Image not found: {image_name}")
        return f"![{image_name}](IMAGE_NOT_FOUND)"
    return re.sub(pattern, replace_image, content)


def create_yaml_frontmatter(title, tags, date=None):
    if date is None:
        date = datetime.now().strftime('%Y-%m-%d %H:%M:%S +0000')
    categories = ['CTF']
    if 'tryhackme' in title.lower() or 'thm' in tags:
        categories.append('TryHackMe')
    elif 'hackthebox' in title.lower() or 'htb' in tags:
        categories.append('HackTheBox')
    tags = [str(t) for t in tags]
    fm = {'title': title, 'date': date, 'categories': categories, 'tags': tags}
    if yaml:
        try:
            dumped = yaml.safe_dump(fm, default_flow_style=False, sort_keys=False)
            return '---\n' + dumped + '---\n\n'
        except Exception:
            pass
    def _q(s):
        return '"' + s.replace('"', '\\"') + '"'
    return ('---\n' + f'title: "{title}"\n' + f'date: {date}\n' + f'categories: [{", ".join([_q(c) for c in categories])}]\n' + f'tags: [{", ".join([_q(t) for t in tags])}]\n' + '---\n\n')


def slugify(text):
    t = text.lower()
    t = re.sub(r'[^\w\s-]', '', t)
    t = re.sub(r'[-\s]+', '-', t)
    return t.strip('-')


def process_markdown_file(file_path, force=False):
    print(f"\nProcessing: {file_path}")
    
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()
    # Prefer split_frontmatter which extracts a leading YAML block reliably
    fm_block, body = split_frontmatter(content)
    parsed_fm = None
    fm_text = None
    if fm_block:
        lines = fm_block.splitlines()
        if len(lines) >= 3:
            fm_text = '\n'.join(lines[1:-1])
            if yaml:
                try:
                    parsed = yaml.safe_load(fm_text)
                    if isinstance(parsed, dict):
                        parsed_fm = parsed
                except Exception:
                    parsed_fm = None
            else:
                # Fallback simple extractor when PyYAML isn't installed on the runner.
                # Extract only `title` and `slug` if present using regex.
                simple = {}
                m = re.search(r'(?mi)^\s*title\s*:\s*(.+)$', fm_text)
                if m:
                    val = m.group(1).strip()
                    if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
                        val = val[1:-1]
                    simple['title'] = val
                m = re.search(r'(?mi)^\s*slug\s*:\s*(.+)$', fm_text)
                if m:
                    val = m.group(1).strip()
                    if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
                        val = val[1:-1]
                    simple['slug'] = val
                parsed_fm = simple if simple else None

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
    if parsed_fm and isinstance(parsed_fm, dict) and 'title' in parsed_fm:
        title = str(parsed_fm['title'])
    else:
        title_match = re.search(r'^#\s+(.+)$', body, re.MULTILINE)
        if title_match:
            title = title_match.group(1).strip()
        else:
            title = file_path.stem.replace('-', ' ').title()
    
    stem_stripped = re.sub(r'^\d{4}-\d{2}-\d{2}[-_]?','', file_path.stem)
    if parsed_fm and isinstance(parsed_fm, dict) and 'slug' in parsed_fm:
        post_slug = slugify(str(parsed_fm['slug']))
    elif title:
        post_slug = slugify(title)
    else:
        post_slug = slugify(stem_stripped)

    # Convert images in the body using the computed slug
    converted_body = convert_obsidian_images(body, file_path, post_slug)

    # Decide frontmatter handling
    if fm_block:
        # Preserve the user's original frontmatter (do not overwrite)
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
    parser = argparse.ArgumentParser()
    parser.add_argument('--force', action='store_true')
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
