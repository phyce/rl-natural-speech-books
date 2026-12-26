import json
import os
import sys
import time
import urllib.parse
import urllib.request

API = 'https://oldschool.runescape.wiki/api.php'
USER_AGENT = 'book-transcript-fetcher/1.0'
CATEGORIES = ['Category:Item transcript', 'Category:Scenery transcript']
ITEMS_WITHOUT_TRANSCRIPT = ['Old notes (Karuulm Slayer Dungeon)']
BATCH_SIZE = 50
PAUSE_SECONDS = 1


def call(parameters):
    query = urllib.parse.urlencode({**parameters, 'format': 'json', 'formatversion': '2'})
    request = urllib.request.Request(API + '?' + query, headers={'User-Agent': USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        result = json.load(response)
    time.sleep(PAUSE_SECONDS)
    return result


def category_titles(category):
    titles = []
    parameters = {'action': 'query', 'list': 'categorymembers', 'cmtitle': category, 'cmlimit': '500'}
    while True:
        result = call(parameters)
        titles += [member['title'] for member in result['query']['categorymembers']]
        if 'continue' not in result:
            return titles
        parameters = {**parameters, **result['continue']}


def fetch_pages(titles):
    pages = {}
    for start in range(0, len(titles), BATCH_SIZE):
        batch = titles[start:start + BATCH_SIZE]
        parameters = {
            'action': 'query',
            'prop': 'revisions|categories',
            'rvprop': 'content|timestamp',
            'rvslots': 'main',
            'cllimit': 'max',
            'titles': '|'.join(batch),
        }
        while True:
            result = call(parameters)
            for page in result['query']['pages']:
                entry = pages.setdefault(page['title'], {'text': '', 'timestamp': '', 'categories': []})
                for revision in page.get('revisions', []):
                    entry['text'] = revision['slots']['main']['content']
                    entry['timestamp'] = revision['timestamp']
                for category in page.get('categories', []):
                    name = category['title'].split(':', 1)[1]
                    if name not in entry['categories']:
                        entry['categories'].append(name)
            if 'continue' not in result:
                break
            parameters = {**parameters, **result['continue']}
        print(f'{min(start + BATCH_SIZE, len(titles))}/{len(titles)}', file=sys.stderr)
    return pages


def fetch_item_pages(names):
    pages = {}
    for start in range(0, len(names), BATCH_SIZE):
        batch = names[start:start + BATCH_SIZE]
        parameters = {
            'action': 'query',
            'prop': 'revisions',
            'rvprop': 'content',
            'rvslots': 'main',
            'redirects': '1',
            'titles': '|'.join(batch),
        }
        moved = {}
        content = {}
        while True:
            result = call(parameters)
            for change in result['query'].get('normalized', []) + result['query'].get('redirects', []):
                moved[change['from']] = change['to']
            for page in result['query']['pages']:
                for revision in page.get('revisions', []):
                    content[page['title']] = revision['slots']['main']['content']
            if 'continue' not in result:
                break
            parameters = {**parameters, **result['continue']}
        for name in batch:
            title = name
            while title in moved:
                title = moved[title]
            if title in content:
                pages[name] = content[title]
        print(f'items {min(start + BATCH_SIZE, len(names))}/{len(names)}', file=sys.stderr)
    return pages


def write(path, data):
    with open(path, 'w', encoding='utf-8') as file:
        json.dump(data, file, ensure_ascii=False, indent=1, sort_keys=True)


def main():
    directory = sys.argv[1]
    titles = []
    for category in CATEGORIES:
        for title in category_titles(category):
            if title.startswith('Transcript:') and title not in titles:
                titles.append(title)
    pages = fetch_pages(titles)
    item_names = [title.split(':', 1)[1] for title, page in pages.items() if 'Item transcript' in page['categories']]
    items = fetch_item_pages(item_names + ITEMS_WITHOUT_TRANSCRIPT)
    os.makedirs(directory, exist_ok=True)
    write(os.path.join(directory, 'transcripts.json'), pages)
    write(os.path.join(directory, 'items.json'), items)
    print(f'{len(pages)} transcripts and {len(items)} item pages written to {directory}', file=sys.stderr)


if __name__ == '__main__':
    main()
