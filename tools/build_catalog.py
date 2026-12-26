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
VERSION_FIELD = re.compile(r'^\|\s*version\d+\s*=\s*(.+?)\s*$', re.M)
DIALOGUE_LINE = re.compile(r"^\s*[*:#]+\s*'''")
TITLE_SUFFIX = re.compile(r'\s*\((?!book\)|poem\))[^)]*\)$')
TEXTS_WITH_DIALOGUE = {
    'All Potions Are Gazpacho Vol. 2: The Cabbage Years',
    "Bethan's poetry scroll",
    'Chimney Sweeping on a Budget',
    'Commorb v2',
    "Gregory's poetry scroll",
    'Jumbled script',
    'Lost bag',
    'Moonclan manual',
    "Quinton's poetry scroll",
    'Recipe for easter buns',
    'Royal Accord of Twill',
    'Skeleton (A Porcine of Interest)',
    'Strange book',
    "Tabbitha's poetry scroll",
    'Tarnished locket',
    'Tomb (Dragon Slayer II)',
    'Wish-list',
}
SEPARATE_TEXTS = {
    'Bervirius notes',
    'Boat schematics',
    'Book of Light and Day',
    'Clue scroll (Song of the Elves)',
    'Commorb v2',
    'Damp tablet',
    'Dirty note',
    'Display (The Red Reef)',
    'Gooey note',
    'League accomplishments scroll',
    'Mahjarrat notes',
    'Message (Theatre of Blood)',
    "Old man's message",
    'Old notes (Dragon Slayer II)',
    "Rose's note",
    'Scorched note',
    'Slimy tablet',
    'Stone tablet (The Final Dawn)',
    'Stone tablet (The Garden of Death)',
    'Stone tablet (Underground Pass)',
    'Strange book',
    'Tatty page',
    'Tomb (Dragon Slayer II)',
    'Warning note (Fallen From Grace)',
}
NOTES_COLLECTED_IN = {'Mount karuulm diary': ('Old notes (Karuulm Slayer Dungeon)', 'Karuulm')}
DIFFERENT_PER_PLAYER = {
    'Alliance log',
    'Barbarian skills',
    'Burnt diary',
    'Demonic tome',
    'Fossil island note book',
    'Jumbled script',
    "Kharedst's memoirs",
    'Mahjarrat notes',
    "Melzar's notes",
    'My notes',
    'Notes (2021 Christmas event)',
    'Sacraments of Ent Folk',
    'Strange hallowed tome',
}
SECTIONS_NOT_IN_GAME = {'Venom-riddled note': {'Decoded'}}
PLAYER_NAME = '[player name]'
PLAYER_NAME_BLANK = re.compile(r'\[player name\]', re.I)
BLANK = re.compile(r'\[(?!player name\])(?:[^\[\]]*/[^\[\]]*|[a-z][^\[\]]*|[^\[\]]{1,3})\]')
KIND_BY_TITLE = {'Lost bag': 'NOTE', 'Signed portrait': 'NOTE', 'Tarnished locket': 'NOTE'}
KINDS = [
    ('RECIPE', r'recipes?|cocktails?|brewin'),
    ('POEM', r'poems?|poetry|ballad|anthem|songs?|hymn'),
    ('BOOK', r'books?|notebooks?|tomes?|manual|guide|primer'),
    ('JOURNAL', r'journals?|diary|diaries|logs?|logbook|memoirs|my life'),
    ('LETTER', r'letters?|messages?|invitations?|communiqué'),
    ('DOCUMENT', r'reports?|contracts?|certificates?|census|newspapers?|schematics?|blueprints?|plans|orders?|directions|'
                 r'deed|declaration|dossier|folder|flyer|accord|agreement|instructions|speech|script'),
    ('SCROLL', r'scrolls?|parchments?'),
    ('TABLET', r'tablets?'),
    ('NOTE', r'notes?|scribbles?|writings?|translations?|iou|lists?|chores|rota|pages?|papers?|paragraph'),
]
WIKI_NOTE_HEADING = re.compile(r'^(using|after|when|upon|on completing|inspect|inspecting|investigating|reading|searching|attempting|first|subsequent|'
                               r'in-game text|locket note|read$|text$|left side$|right side$|[ivx]+$|\d+$)\b', re.I)
VERSION_HEADING = re.compile(r'^(if|before|after|prior to|during|inspecting (?:before|right after|with)|incomplete|complete)\b', re.I)
VERSION_LABEL = re.compile(r"^'''((?:if|before|after|prior to|during)\b.*):'''\s*(?:<br\s*/?>)?\s*$", re.I | re.M)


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
    text = re.sub(r'(?<=[A-Za-z,;])[ \t]*<br\s*/?>[ \t]*\n', '\n', text, flags=re.I)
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


def item_versions(wikitext):
    versions = []
    for infobox in INFOBOX_ITEM.findall(wikitext or ''):
        versions += VERSION_FIELD.findall(infobox)
    return versions


def sections_of(text):
    sections = []
    for line in text.split('\n'):
        match = HEADING.match(line.strip())
        if match:
            sections.append({'level': len(match.group(1)), 'heading': clean(match.group(2)).strip(" '\n"), 'lines': []})
        elif sections:
            sections[-1]['lines'].append(line)
    return sections


def has_text(lines):
    return any(line.strip() and not HEADING.match(line.strip()) for line in clean('\n'.join(lines)).split('\n'))


def without_sections(text, dropped_headings):
    lines = text.split('\n')
    headings = [(index, HEADING.match(line.strip())) for index, line in enumerate(lines)]
    headings = [(index, len(match.group(1)), match.group(2)) for index, match in headings if match]
    dropped = set()
    for position, (start, level, heading) in enumerate(headings):
        following = [index for index, next_level, _ in headings[position + 1:] if next_level <= level]
        end = following[0] if following else len(lines)
        written = [line for line in lines[start + 1:end] if not HEADING.match(line.strip())]
        if heading in dropped_headings or not has_text(written):
            dropped.update(range(start, end))
    return '\n'.join(line for index, line in enumerate(lines) if index not in dropped)


def versions_of(text):
    text = VERSION_LABEL.sub(lambda match: f'==={match.group(1)}===', text)
    if not any(VERSION_HEADING.match(section['heading']) for section in sections_of(text)):
        return []
    return ['\n'.join(section['lines']) for section in sections_of(text) if has_text(section['lines'])]


def section_name(section):
    label = re.search(r"^'''(.+?)'''\s*$", '\n'.join(section['lines']), re.M)
    if section['heading'].startswith('Inspecting') and label:
        return label.group(1)
    name = TITLE_SUFFIX.sub('', section['heading'])
    return re.sub(r'^(?:Reading the|Dossier on) ', '', name).replace('interface', 'inscription')


def main_sections(sections):
    highest = min(section['level'] for section in sections)
    merged = []
    for section in sections:
        if section['level'] == highest:
            merged.append({**section, 'lines': list(section['lines'])})
        else:
            equals_signs = '=' * section['level']
            merged[-1]['lines'] += [f"{equals_signs}{section['heading']}{equals_signs}", *section['lines']]
    return merged


def separate_texts(title, text, item_page):
    ids = item_ids(item_page)
    versions = item_versions(item_page)
    sections = sections_of(text)
    written = [section for section in sections if ''.join(section['lines']).strip()]
    if len(ids) > 1 and len(written) != len(ids):
        written = main_sections(sections)
    one_item_each = len(ids) == len(versions) == len(written)

    texts = []
    for index, section in enumerate(written):
        name = section_name(section)
        if one_item_each and not versions[index].isdigit():
            name = versions[index]
        texts.append({
            'title': f"{TITLE_SUFFIX.sub('', title)} ({name})",
            'text': '\n'.join(section['lines']),
            'items': [ids[index]] if one_item_each else [],
        })
    return texts


def collected_notes(text, note_page, place):
    ids = item_ids(note_page)
    sections = [section for section in sections_of(text) if has_text(section['lines'])]
    return [{
        'title': f'Old notes ({place} {number})',
        'text': '\n'.join(section['lines']),
        'items': [ids[number - 1]] if len(ids) == len(sections) else [],
    } for number, section in enumerate(sections, 1)]


def is_readable(title, entry):
    if not READABLE_CATEGORIES & set(entry['categories']):
        return False
    return title in TEXTS_WITH_DIALOGUE or not DIALOGUE_TEMPLATE.search(entry['text'])


def without_dialogue(text):
    lines = text.split('\n')
    return '\n'.join(line for line in lines if not DIALOGUE_TEMPLATE.search(line) and not DIALOGUE_LINE.match(line))


def kind_in(text):
    for kind, words in KINDS:
        if re.search(r'\b(?:' + words + r')\b', text, re.I):
            return kind
    return None


def item_description(wikitext):
    text = replace_until_stable(INNER_LINK, link_text, wikitext or '')
    text = replace_until_stable(INNER_TEMPLATE, lambda match: '', text)
    for line in text.split('\n'):
        match = re.match(r"^.*?'''.+?'''\s+(?:is|are|was|were)\s+([^.,]{0,80})", line)
        if match:
            return match.group(1)
    return ''


def kind_of(title, entry, item_page):
    kind = KIND_BY_TITLE.get(title) or kind_in(TITLE_SUFFIX.sub('', title))
    if kind:
        return kind
    if 'Item transcript' not in entry['categories']:
        return 'SIGN'
    return kind_in(item_description(item_page)) or 'BOOK'


def main():
    directory, output = sys.argv[1], sys.argv[2]
    with open(os.path.join(directory, 'transcripts.json'), encoding='utf-8') as file:
        transcripts = json.load(file)
    with open(os.path.join(directory, 'items.json'), encoding='utf-8') as file:
        item_pages = json.load(file)

    books = []
    for name, entry in sorted(transcripts.items()):
        title = name.split(':', 1)[1]
        if not is_readable(title, entry):
            continue
        text = without_dialogue(entry['text']) if title in TEXTS_WITH_DIALOGUE else entry['text']
        item_page = item_pages.get(title)
        different_per_player = title in DIFFERENT_PER_PLAYER or BLANK.search(clean(text)) is not None
        versions = [] if different_per_player else versions_of(text)
        written = without_sections(text, SECTIONS_NOT_IN_GAME.get(title, set()))
        texts = [{'title': title, 'text': written, 'items': item_ids(item_page)}]
        if title in SEPARATE_TEXTS:
            texts = separate_texts(title, text, item_page)
        elif title in NOTES_COLLECTED_IN:
            note_title, place = NOTES_COLLECTED_IN[title]
            texts += collected_notes(text, item_pages.get(note_title), place)
        elif len(versions) > 1:
            texts = [{'title': title, 'text': version, 'items': []} for version in versions]
        for part in texts:
            pages = [PLAYER_NAME_BLANK.sub(PLAYER_NAME, page) for page in pages_of(clean(part['text']))]
            if sum(len(page) for page in pages) < MINIMUM_CHARACTERS:
                continue
            book = {
                'title': part['title'],
                'kind': kind_of(part['title'], entry, item_page),
                'url': WIKI_PAGE + urllib.parse.quote(name.replace(' ', '_'), safe=':/()\',!'),
                'pages': pages,
            }
            if different_per_player:
                book['differentPerPlayer'] = True
            elif part['items'] and not any(PLAYER_NAME in page for page in pages):
                book['items'] = part['items']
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
