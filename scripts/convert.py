#!/usr/bin/env python3
"""
Convert Obsidian markdown to Chirpy Jekyll format
Handles: YAML front matter, image syntax, tags, and copies images
"""

import os
import re
import shutil
from datetime import datetime
from pathlib import Path

# Configuration
SOURCE_DIR = Path(".")  # Root of writeups repo
OUTPUT_DIR = Path("converted")
IMAGES_SOURCE = Path("images")
IMAGES_DEST = OUTPUT_DIR / "assets" / "img" / "posts"

# Files/folders to process (add your writeup folders here)
INCLUDE_PATTERNS = [
    "Advent Of Cyber 2025/*.md",
    # "Jr. Pentester/*.md",
]

# Files to exclude
EXCLUDE_FILES = ["README.md", "TODO.md"]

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
    
    frontmatter = f"""---
title: "{title}"
date: {date}
categories: {categories}
tags: {tags}
---

"""
    return frontmatter


def slugify(text):
    """Convert title to URL-friendly slug"""
    text = text.lower()
    text = re.sub(r'[^\w\s-]', '', text)
    text = re.sub(r'[-\s]+', '-', text)
    return text.strip('-')


def process_markdown_file(file_path):
    """Convert a single markdown file from Obsidian to Jekyll format"""
    print(f"\nProcessing: {file_path}")
    
    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    # Extract Obsidian tags
    obsidian_tags = extract_obsidian_tags(content)
    
    # Remove Obsidian tag lines from content
    lines = content.split('\n')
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
    
    content = '\n'.join(cleaned_lines).strip()
    
    # Extract title (first heading or filename)
    title_match = re.search(r'^#\s+(.+)$', content, re.MULTILINE)
    if title_match:
        title = title_match.group(1).strip()
    else:
        title = file_path.stem.replace('-', ' ').title()
    
    # Create slug from the actual filename (not title)
    # This ensures image folder matches the markdown filename
    post_slug = slugify(file_path.stem)
    
    # Convert images
    content = convert_obsidian_images(content, file_path, post_slug)
    
    # Generate front matter
    frontmatter = create_yaml_frontmatter(title, obsidian_tags)
    
    # Combine front matter + content
    final_content = frontmatter + content
    
    # Create output filename (Jekyll naming: YYYY-MM-DD-title.md)
    date_prefix = datetime.now().strftime("%Y-%m-%d")
    output_filename = f"{date_prefix}-{post_slug}.md"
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
    
    if not files_to_process:
        print("⚠ No markdown files found to process!")
        return
    
    print(f"\nFound {len(files_to_process)} file(s) to convert\n")
    
    # Process each file
    converted_count = 0
    for file_path in files_to_process:
        try:
            process_markdown_file(file_path)
            converted_count += 1
        except Exception as e:
            print(f"  ✗ Error processing {file_path}: {e}")
    
    print("\n" + "=" * 60)
    print(f"Conversion complete! {converted_count}/{len(files_to_process)} files processed")
    print(f"Output directory: {OUTPUT_DIR.absolute()}")
    print("=" * 60)


if __name__ == "__main__":
    main()
