# Natural Speech books

The text of every Old School RuneScape book, letter, note, sign and plaque that the game lets you read, for the [Natural Speech](https://github.com/phyce/rl-natural-speech) RuneLite plugin. With it, the plugin knows a whole book as soon as you open it and can read it aloud from start to finish, without you turning every page first.

## Where the text comes from

The [Old School RuneScape Wiki](https://oldschool.runescape.wiki) transcripts in the categories Item transcript and Scenery transcript. Transcripts of dialogue are left out, except the few that also hold a readable text, listed in `tools/build_catalog.py`. Each book in `books.json` links to the wiki page it came from in `url`.

The texts are written by Jagex and transcribed by the wiki's editors. Old School RuneScape and RuneScape are trademarks of Jagex Ltd.

## Format

`books.json` holds one book per line:

```json
{"title": "Goblin symbol book", "kind": "BOOK", "url": "https://oldschool.runescape.wiki/w/Transcript:Goblin_symbol_book", "pages": ["A History of the Goblin Race\n\nGoblin tradition holds…", "…"]}
```

`kind` is one of BOOK, JOURNAL, LETTER, NOTE, SCROLL, RECIPE, POEM, DOCUMENT, TABLET or SIGN (signs, plaques, statues and displays), worked out from the title and the item's description on the wiki.

`differentPerPlayer` marks texts that aren't the same for everyone. The plugin reads those from the screen.

When the game has several versions of a text, its title is there once for each version.

The wiki does not record where the game's pages break, so a page is a group of paragraphs of up to about 600 characters, or a section where the transcript marks one.

## Updating

A GitHub Action rebuilds `books.json` from the wiki every Monday and commits it when anything changed. It can also be run by hand from the Actions tab. To build it locally:

```
python tools/fetch_transcripts.py raw
python tools/build_catalog.py raw books.json
```

## License

`books.json` is licensed under [CC BY-NC-SA 3.0](https://creativecommons.org/licenses/by-nc-sa/3.0/), the license of the Old School RuneScape Wiki's text. The scripts in `tools` are under the BSD 2-Clause License, like Natural Speech. See `LICENSE`.
