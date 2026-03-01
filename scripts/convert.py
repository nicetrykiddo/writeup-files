#!/usr/bin/env python3
import os
import re
import shutil
from datetime import datetime
from pathlib import Path

SOURCE_DIR = Path(".")
OUTPUT_DIR = Path("converted")
OUTPUT_POSTS = OUTPUT_DIR / "_posts"
OUTPUT_IMAGES = OUTPUT_DIR / "assets" / "img" / "posts"
OUTPUT_FILES = OUTPUT_DIR / "assets" / "files" / "posts"
IMAGES_SOURCE = Path("images")
INCLUDE_PATTERNS = [
    "Advent Of Cyber 2025/*.md",
    "Love at First Breach/*.md",
    "CREST CTF/*.md",
]
EXCLUDE_FILES = {"README.md", "TODO.md", ".gitignore"}
EXCLUDE_DIRS = {".github", ".obsidian", "images", "scripts", ".git", "converted"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".avif"}
MEDIA_EXTENSIONS = IMAGE_EXTENSIONS | {".mp4", ".webm", ".mp3", ".wav", ".ogg", ".pdf", ".zip"}
CODE_FENCE_PATTERN = re.compile(r"```[\s\S]*?```", re.M)


def slugify(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^a-z0-9\s-]", "", text)
    text = re.sub(r"[\s-]+", "-", text)
    return text.strip("-")


def anchor_slugify(text: str) -> str:
    return slugify(text.replace("_", " "))


def collect_files() -> list[Path]:
    files: list[Path] = []
    seen: set[Path] = set()
    for pattern in INCLUDE_PATTERNS:
        for path in SOURCE_DIR.glob(pattern):
            if not path.is_file():
                continue
            if path.name in EXCLUDE_FILES:
                continue
            if any(part in EXCLUDE_DIRS for part in path.parts):
                continue
            resolved = path.resolve()
            if resolved in seen:
                continue
            seen.add(resolved)
            files.append(path)
    return files


def split_frontmatter(content: str) -> tuple[str | None, str]:
    match = re.match(r"^---\s*\n(.*?)\n---\s*\n?", content, re.S)
    if not match:
        return None, content
    return match.group(0), content[match.end() :]


def extract_fm_field(frontmatter: str | None, key: str) -> str | None:
    if not frontmatter:
        return None
    match = re.search(rf"(?mi)^\s*{re.escape(key)}\s*:\s*(.+)$", frontmatter)
    if not match:
        return None
    value = match.group(1).strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
        value = value[1:-1]
    return value


def parse_post_date(frontmatter: str | None, src: Path) -> str:
    raw = extract_fm_field(frontmatter, "date")
    if raw:
        m = re.match(r"^(\d{4}-\d{2}-\d{2})", raw)
        if m:
            return m.group(1)
        for fmt in ("%Y/%m/%d", "%d-%m-%Y", "%d/%m/%Y"):
            try:
                return datetime.strptime(raw, fmt).strftime("%Y-%m-%d")
            except ValueError:
                pass
    return datetime.fromtimestamp(src.stat().st_mtime).strftime("%Y-%m-%d")


def build_asset_index() -> dict[str, Path]:
    index: dict[str, Path] = {}
    if IMAGES_SOURCE.exists():
        for root, _, files in os.walk(IMAGES_SOURCE):
            for filename in files:
                lower = filename.lower()
                if lower not in index:
                    index[lower] = Path(root) / filename

    for base in ("Advent Of Cyber 2025", "Love at First Breach"):
        base_path = SOURCE_DIR / base
        if not base_path.exists():
            continue
        for root, _, files in os.walk(base_path):
            for filename in files:
                lower = filename.lower()
                if lower not in index:
                    index[lower] = Path(root) / filename
    return index


def split_code_fences(text: str) -> list[tuple[bool, str]]:
    parts: list[tuple[bool, str]] = []
    last = 0
    for m in CODE_FENCE_PATTERN.finditer(text):
        if m.start() > last:
            parts.append((False, text[last : m.start()]))
        parts.append((True, m.group(0)))
        last = m.end()
    if last < len(text):
        parts.append((False, text[last:]))
    return parts


def copy_asset(post_slug: str, source_path: Path, is_image: bool) -> str:
    if is_image:
        dest_dir = OUTPUT_IMAGES / post_slug
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / source_path.name
        shutil.copy2(source_path, dest)
        return f"/assets/img/posts/{post_slug}/{source_path.name}"

    dest_dir = OUTPUT_FILES / post_slug
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / source_path.name
    shutil.copy2(source_path, dest)
    return f"/assets/files/posts/{post_slug}/{source_path.name}"


def convert_obsidian_embeds(text: str, post_slug: str, asset_index: dict[str, Path]) -> str:
    def replace_embed(match: re.Match) -> str:
        target = match.group(1).strip()
        label = (match.group(2) or "").strip()
        core = target.split("#", 1)[0].strip()
        file_name = Path(core).name
        ext = Path(file_name).suffix.lower()

        if not ext:
            link_text = label if label else core
            return f"[{link_text}](/posts/{slugify(core)}/)"

        source = asset_index.get(file_name.lower())
        if not source or not source.exists():
            return f"![{label or file_name}](ASSET_NOT_FOUND)"

        if ext in IMAGE_EXTENSIONS:
            url = copy_asset(post_slug, source, is_image=True)
            alt = label if label else Path(file_name).stem
            return f"![{alt}]({url})"

        if ext in MEDIA_EXTENSIONS:
            url = copy_asset(post_slug, source, is_image=False)
            return f"[{label or file_name}]({url})"

        return f"[{label or file_name}](/posts/{slugify(core)}/)"

    converted = re.sub(r"!\[\[([^\]|]+)(?:\|([^\]]+))?\]\]", replace_embed, text)
    return re.sub(r"(\!\[[^\]]*\]\([^)]+\))(?=\S)", r"\1\n", converted)


def convert_obsidian_wikilinks(text: str) -> str:
    def replace_link(match: re.Match) -> str:
        target = match.group(1).strip()
        label = (match.group(2) or "").strip()

        page = target
        anchor = ""
        if "#" in target:
            page, head = target.split("#", 1)
            head = head.strip()
            if head.startswith("^"):
                anchor = f"#{head[1:]}"
            elif head:
                anchor = f"#{anchor_slugify(head)}"

        page = page.strip()
        text_label = label if label else (head if "#" in target else page)
        return f"[{text_label}](/posts/{slugify(page)}/{anchor})"

    return re.sub(r"(?<!!)\[\[([^\]|]+)(?:\|([^\]]+))?\]\]", replace_link, text)


def convert_callouts(text: str) -> str:
    # > [!note]- Title  -> > **Note:** Title
    def replace_header(match: re.Match) -> str:
        ctype = match.group(1).strip().capitalize()
        title = (match.group(2) or "").strip()
        if title:
            return f"> **{ctype}:** {title}"
        return f"> **{ctype}:**"

    return re.sub(r"(?m)^>\s*\[!([A-Za-z0-9_-]+)\][+-]?\s*(.*)$", replace_header, text)


def convert_highlights(text: str) -> str:
    return re.sub(r"==(.+?)==", r"<mark>\1</mark>", text)


def strip_obsidian_comments(text: str) -> str:
    return re.sub(r"%%[\s\S]*?%%", "", text)


def strip_block_refs(text: str) -> str:
    return re.sub(r"(?m)\s+\^[A-Za-z0-9_-]+\s*$", "", text)


def normalize_body(body: str) -> str:
    body = body.lstrip("\ufeff")
    # Remove a horizontal rule immediately after frontmatter if present.
    body = re.sub(r"^\s*---\s*\n", "", body, count=1)
    return body


def transform_body(body: str, post_slug: str, asset_index: dict[str, Path]) -> str:
    parts = split_code_fences(body)
    out: list[str] = []

    for is_code, chunk in parts:
        if is_code:
            out.append(chunk)
            continue

        t = chunk
        t = strip_obsidian_comments(t)
        t = strip_block_refs(t)
        t = convert_callouts(t)
        t = convert_highlights(t)
        t = convert_obsidian_embeds(t, post_slug, asset_index)
        t = convert_obsidian_wikilinks(t)
        out.append(t)

    return "".join(out)


def main() -> None:
    if OUTPUT_DIR.exists():
        shutil.rmtree(OUTPUT_DIR, ignore_errors=True)
    OUTPUT_POSTS.mkdir(parents=True, exist_ok=True)

    files = collect_files()
    if not files:
        print("no files found")
        return

    asset_index = build_asset_index()

    for src in files:
        content = src.read_text(encoding="utf-8")
        frontmatter, body = split_frontmatter(content)

        title = extract_fm_field(frontmatter, "title")
        if not title:
            print(f"skip (missing frontmatter title): {src}")
            continue

        post_slug = slugify(title)
        post_date = parse_post_date(frontmatter, src)
        body = normalize_body(body)
        body = transform_body(body, post_slug, asset_index)

        final_content = (frontmatter or "") + body
        out = OUTPUT_POSTS / f"{post_date}-{post_slug}.md"
        out.write_text(final_content, encoding="utf-8")
        print(f"wrote: {out}")

    print("done")


if __name__ == "__main__":
    main()
