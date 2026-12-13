# Sableworks — free offline e-reader dictionaries

- **Site:** https://sableworks.github.io/ebook-dictionaries/
- **Repository:** https://github.com/Sableworks/ebook-dictionaries
- **Support:** https://ko-fi.com/sableworks

Created by **Mateusz Blumensztajn** / **Sableworks**.

Free bilingual dictionaries for ebook / e-ink readers — **English, German, French, and Spanish ↔ Polish** — offline long-press lookup while reading.

- **PocketBook** — native `.dic` (SDIC). Regular inflected forms rely on the reader’s stemming; irregular and special forms stay as explicit entries with meanings.
- **Kindle** — `.mobi` dictionary packs. Word forms are included as headwords so long-press lookup works without a second search.

**Lexical content is [CC BY-SA](https://creativecommons.org/licenses/by-sa/4.0/)** (Wiktionary / FreeDict and related open sources). See [`ATTRIBUTION.md`](ATTRIBUTION.md).

## Downloads

### PocketBook (`.dic`)

| File | Direction |
|------|-----------|
| [`dictionaries/pocketbook/Angielsko-Polski.dic`](dictionaries/pocketbook/Angielsko-Polski.dic) | English → Polish |
| [`dictionaries/pocketbook/Polsko-Angielski.dic`](dictionaries/pocketbook/Polsko-Angielski.dic) | Polish → English |
| [`dictionaries/pocketbook/Niemiecko-Polski.dic`](dictionaries/pocketbook/Niemiecko-Polski.dic) | German → Polish |
| [`dictionaries/pocketbook/Polsko-Niemiecki.dic`](dictionaries/pocketbook/Polsko-Niemiecki.dic) | Polish → German |
| [`dictionaries/pocketbook/Francusko-Polski.dic`](dictionaries/pocketbook/Francusko-Polski.dic) | French → Polish |
| [`dictionaries/pocketbook/Polsko-Francuski.dic`](dictionaries/pocketbook/Polsko-Francuski.dic) | Polish → French |
| [`dictionaries/pocketbook/Hiszpansko-Polski.dic`](dictionaries/pocketbook/Hiszpansko-Polski.dic) | Spanish → Polish |
| [`dictionaries/pocketbook/Polsko-Hiszpanski.dic`](dictionaries/pocketbook/Polsko-Hiszpanski.dic) | Polish → Spanish |

Checksums: [`dictionaries/pocketbook/SHA256SUMS`](dictionaries/pocketbook/SHA256SUMS).

### Kindle (`.mobi`)

| File | Direction |
|------|-----------|
| [`dictionaries/kindle/Angielsko-Polski.mobi`](dictionaries/kindle/Angielsko-Polski.mobi) | English → Polish |
| [`dictionaries/kindle/Polsko-Angielski.mobi`](dictionaries/kindle/Polsko-Angielski.mobi) | Polish → English |
| [`dictionaries/kindle/Niemiecko-Polski.mobi`](dictionaries/kindle/Niemiecko-Polski.mobi) | German → Polish |
| [`dictionaries/kindle/Polsko-Niemiecki.mobi`](dictionaries/kindle/Polsko-Niemiecki.mobi) | Polish → German |
| [`dictionaries/kindle/Francusko-Polski.mobi`](dictionaries/kindle/Francusko-Polski.mobi) | French → Polish |
| [`dictionaries/kindle/Polsko-Francuski.mobi`](dictionaries/kindle/Polsko-Francuski.mobi) | Polish → French |
| [`dictionaries/kindle/Hiszpansko-Polski.mobi`](dictionaries/kindle/Hiszpansko-Polski.mobi) | Spanish → Polish |
| [`dictionaries/kindle/Polsko-Hiszpanski.mobi`](dictionaries/kindle/Polsko-Hiszpanski.mobi) | Polish → Spanish |

Checksums: [`dictionaries/kindle/SHA256SUMS`](dictionaries/kindle/SHA256SUMS).

### Install

**PocketBook:** copy `.dic` files into `system/dictionaries` (hidden folder), disconnect USB, select the dictionary in the reader.

**Kindle:** copy `.mobi` files into `documents/dictionaries/` over USB (not Send-to-Kindle), then long-press a word and pick the dictionary.

Search `13`, `credits`, or `license` inside a pack for the signature.

## Data sources

**Lexical content (CC BY-SA):**

- [Wiktionary](https://www.wiktionary.org/) via [Kaikki.org](https://kaikki.org/) / [wiktextract](https://github.com/tatuylonen/wiktextract)
- [Polish Wiktionary](https://pl.wiktionary.org/) via Kaikki
- [FreeDict](https://freedict.org/) + WikDict (`deu-pol`, `pol-deu`, `eng-pol`, `pol-eng`, `fra-pol`, `pol-fra`, `spa-pol`, `pol-spa`)

**Compilation & e-reader packaging** — Sableworks (Mateusz Blumensztajn).

## License

- Dictionary content (`.dic` / `.mobi`): **CC BY-SA** — [`ATTRIBUTION.md`](ATTRIBUTION.md)
- Site & packaging code: [`LICENSE`](LICENSE) (MIT + CC data notice)

## Support

[ko-fi.com/sableworks](https://ko-fi.com/sableworks)
