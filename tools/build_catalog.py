import html
import json
import os
import re
import sys
import urllib.parse

WIKI_PAGE = 'https://oldschool.runescape.wiki/w/'
READABLE_CATEGORIES = {'Item transcript', 'Scenery transcript'}
DIALOGUE_TEMPLATE = re.compile(r'\{\{\s*(tact|tbox|tcond|topt|mes|tselect|qact|overhead|trandom|tinput|tmissing|external)\b', re.I)
PAGE_CHARACTERS = 600
MINIMUM_CHARACTERS = 20
PAGE_BREAK = '\f'

INNER_LINK = re.compile(r'\[\[([^\[\]]*)\]\]')
INNER_TEMPLATE = re.compile(r'\{\{([^{}]*)\}\}')
EXTERNAL_LINK = re.compile(r'\[(?:https?:)?//[^\s\]]+(?:\s+([^\]]*))?\]')
HEADING = re.compile(r'^(=+)\s*(.*?)\s*\1\s*$')
PAGE_MARKER = re.compile(r'^~?\s*page\s*\d+\.?\s*~?$', re.I)
INFOBOX_ITEM = re.compile(r'\{\{\s*Infobox Item\b(.*?)\n\}\}', re.S | re.I)
ID_FIELD = re.compile(r'^\|\s*id\d*\s*=\s*(.+)$', re.M)
WIKI_NOTE_HEADING = re.compile(r'^(using|after|when|upon|on completing|inspecting|reading|searching|attempting|first|subsequent)\b', re.I)


def replace_until_stable(pattern, replacement, text):
    while True:
        changed = pattern.sub(replacement, text)
        if changed == text:
            return text
        text = changed


def link_text(match):
    target, _, label = match.group(1).partition('|')
    if re.match(r'\s*(file|image|category|media)\s*:', target, re.I):
        return ''
    return (label or target).strip()


def template_text(match):
    parts = match.group(1).split('|')
    name = parts[0].strip().lower()
    values = [part for part in parts[1:] if not re.match(r'^\s*\w+\s*=', part)]
    if name in ('colour', 'color', 'rsl'):
        return values[-1] if values else ''
    if name in ('cquote2', 'letter'):
        return values[0] if values else ''
    return ''


def table_text(text):
    lines = []
    row = []
    in_table = False
    for line in text.split('\n'):
        stripped = line.strip()
        if stripped.lstrip(':').startswith('{|'):
            in_table = True
            lines.append('')
            continue
        if not in_table:
            lines.append(line)
            continue
        if stripped.startswith('|}'):
            if row:
                lines.append(' '.join(row))
                row = []
            lines.append('')
            in_table = False
        elif stripped.startswith('|-'):
            if row:
                lines.append(' '.join(row))
                row = []
        elif stripped.startswith('|+'):
            lines.append(stripped[2:].strip())
        elif stripped.startswith('|') or stripped.startswith('!'):
            for cell in re.split(r'\|\||!!', stripped[1:]):
                cell = cell.split('|')[-1].strip()
                if cell:
                    row.append(cell)
        elif stripped and row:
            row[-1] += '\n' + stripped
    if row:
        lines.append(' '.join(row))
    return '\n'.join(lines)


def heading_text(line):
    match = HEADING.match(line.strip())
    if not match:
        return None
    title = match.group(2).strip(' ~:')
    if PAGE_MARKER.match(match.group(2).strip()) or WIKI_NOTE_HEADING.match(title):
        return PAGE_BREAK
    return PAGE_BREAK + title


def clean(text):
    text = re.sub(r'<!--.*?-->', '', text, flags=re.S)
    text = re.sub(r'<ref[^>/]*>.*?</ref>|<ref[^>]*/>|<references\s*/?>', '', text, flags=re.S | re.I)
    text = replace_until_stable(INNER_LINK, link_text, text)
    text = replace_until_stable(INNER_TEMPLATE, template_text, text)
    text = EXTERNAL_LINK.sub(lambda match: match.group(1) or '', text)
    text = re.sub(r'</?(poem|p|div|center)\b[^>]*>', '\n', text, flags=re.I)
    text = table_text(text)
    text = re.sub(r'<br\s*/?>', '\n', text, flags=re.I)
    text = re.sub(r'</?[a-zA-Z][^>]*>', '', text)
    text = text.replace("'''", '').replace("''", '')
    lines = []
    for line in text.split('\n'):
        heading = heading_text(line)
        if heading is not None:
            lines.append('')
            lines.append(heading)
            continue
        if re.match(r'^\s*-{4,}\s*$', line):
            lines.append('')
            continue
        line = re.sub(r'^[*#:;]+\s*', '', line)
        lines.append(re.sub(r'[ \t]+', ' ', html.unescape(line)).strip())
    return '\n'.join(lines)


def pages_of(text):
    pages = []
    for section in text.split(PAGE_BREAK):
        paragraphs = [paragraph.strip() for paragraph in re.split(r'\n\s*\n', section) if paragraph.strip()]
        page = ''
        for paragraph in paragraphs:
            if page and len(page) + 2 + len(paragraph) > PAGE_CHARACTERS:
                pages.append(page)
                page = ''
            page = page + '\n\n' + paragraph if page else paragraph
        if page:
            pages.append(page)
    return pages


def item_ids(wikitext):
    ids = []
    for infobox in INFOBOX_ITEM.findall(wikitext or ''):
        for value in ID_FIELD.findall(infobox):
            for part in value.split(','):
                part = part.strip()
                if part.isdigit() and int(part) not in ids:
                    ids.append(int(part))
    return ids


def is_readable(entry):
    return bool(READABLE_CATEGORIES & set(entry['categories'])) and not DIALOGUE_TEMPLATE.search(entry['text'])


def main():
    directory, output = sys.argv[1], sys.argv[2]
    with open(os.path.join(directory, 'transcripts.json'), encoding='utf-8') as file:
        transcripts = json.load(file)
    with open(os.path.join(directory, 'items.json'), encoding='utf-8') as file:
        item_pages = json.load(file)

    books = []
    for name, entry in sorted(transcripts.items()):
        if not is_readable(entry):
            continue
        pages = pages_of(clean(entry['text']))
        if sum(len(page) for page in pages) < MINIMUM_CHARACTERS:
            continue
        title = name.split(':', 1)[1]
        book = {
            'title': title,
            'url': WIKI_PAGE + urllib.parse.quote(name.replace(' ', '_'), safe=':/()\',!'),
            'pages': pages,
        }
        ids = item_ids(item_pages.get(title))
        if ids:
            book['items'] = ids
        books.append(book)

    header = {
        'version': 1,
        'source': 'Old School RuneScape Wiki, https://oldschool.runescape.wiki',
        'license': 'CC BY-NC-SA 3.0, https://creativecommons.org/licenses/by-nc-sa/3.0/',
    }
    with open(output, 'w', encoding='utf-8', newline='\n') as file:
        file.write(json.dumps(header, ensure_ascii=False)[:-1] + ',"books":[\n')
        file.write(',\n'.join(json.dumps(book, ensure_ascii=False) for book in books))
        file.write('\n]}\n')
    print(f'{len(books)} books written to {output}', file=sys.stderr)


if __name__ == '__main__':
    main()
