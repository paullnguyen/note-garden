---
type: system
format: 1
---

# Filing Rules (what `/file` does)

> [!tip] The short version
> Drop things in. Say `/file`. Skim one table. Reply **"approve all"** or fix by number, like **"3 to Money"** or **"skip 7"**.
> Nothing moves before you reply.

## The three layers

| Layer | Holds | Who edits it |
|---|---|---|
| **Sources** | One note per thing that came in | Cleaned once, then its full content is frozen. Brief, Pulled out and Connections can improve |
| **Knowledge** | One note per idea, built from many sources | You and Claude, freely |
| **Work** | Projects and outputs | You and Claude, freely |

Your expressions (journaling, rambles) count as sources, but their text is never touched.

## Where things land

| What it is | Folder |
|---|---|
| Your own journaling | `01 Expressions/<year>/` |
| Voice memo, stream, recording | `02 Sources/Recordings/` |
| Saved post, video, article, photo | `02 Sources/Saved/` |
| PDF, document, imported note | `02 Sources/Documents/` |
| Book, course | `02 Sources/Learning/` |
| An idea | `03 Knowledge/` |
| A project | `04 Work/<project>/` |
| What a command makes | `04 Work/Outputs/` |
| No clear Space | stays in the Inbox, flagged `unsure-space` |

## The note format

**Source** (template: `Source`)
1. **Header:** the properties
2. **Brief:** what it is, and why it matters to you
3. **Pulled out:** Learned, Ideas, Actions, Questions, People & references. Each line points to its exact spot
4. **Full content:** the whole thing, lightly cleaned, in chapters
5. **Connections:** Knowledge it fed, and 1 to 3 related sources
6. **Log:** every change, and where the original is

**Knowledge** (template: `Knowledge`): Idea, Why it matters to me, Evidence, Tensions, Used in, Log.

**Project** (template: `Project`): Brief, Next steps, Knowledge it draws on, Working notes, Connections, Log.

**Photo, reel or other visual** (template: `Visual`): see [[Photo reading]].

Leave out empty lists. The capture tool writes a simpler raw note (`status: raw`), and `/file` turns it into a Source.

## Titles

Written from what's **in** the item, never from the old filename. The old name goes in `original_name`.

| Layer | Pattern | Example |
|---|---|---|
| Source | `YYYY-MM-DD Type - What it is (who)` | `2026-03-04 Video - Sharpening a chisel by hand (Oak Lane Tools)` |
| Expression | unchanged | `2026-03-04 1546 expression` |
| Knowledge | the idea itself, no date | `Small steps beat big plans` |
| Work | project or output name | `Garden shed` |

- **Types:** Voice, Stream, Video, Reel, TikTok, Post, Article, Photo, Doc, Note, Chat, Book, Course.
- The date is when it was said or made. If that's unknown, use the saved date and say so in the Log.
- If the name is taken, add ` (2)`.

## Light cleaning

- **Does:** fix punctuation, remove fillers and repeats, put a best guess in [brackets] where it's unclear, group into chapters.
- **Doesn't:** reword, reorder, or drop meaning.

## "Why it matters to me"

1. Read [[Me]], [[Goals]], [[Now]] and [[Brand]] first.
2. Name the exact goal, project or question it serves, with a link.
3. If nothing matches, say "No match yet". A pile of those may mean a new interest for [[Now]].
4. `my_note` is the owner's own reason for saving it. It outranks any guess.

## One source, several topics

It stays one note, split into chapters. Each chapter names its own topic and Space. `space` is the main one, and the others go in `spaces_also`.

## Knowledge notes

- Written in first person, because they're yours. They stay `status: draft` until you approve them, so Claude's wording never passes as yours.
- Search existing notes first. Adding evidence beats making a new note.
- A new one needs a real idea, not a single fact.
- `kind`: concept, framework, person, idea, question.

## Connections

They come only from inside this vault: shared Knowledge notes first, then shared topics or projects, then similar wording. Each link says why it's there.

## Rules that never bend

- **Your own writing is never edited.** Handmade notes only ever get properties.
- Nothing is deleted. Empty recordings are flagged, not removed.
- A merge makes one new note that links the originals. The originals are kept.
- Skip any handmade note you edited in the last 6 hours. Captured notes (`status: raw`) are ready right away.
- No invented times, places or names. Guesses say "(guess)".
- A note with a password, key or card number isn't filed until you decide.
- Every move goes in [[Filing Log]], old path and new path, so it can be undone.

## Properties

| Property | Values |
|---|---|
| `format` | 1 |
| `layer` | source, knowledge, work |
| `type` | voice, stream, video, reel, tiktok, post, article, photo, doc, note, chat, book, course, expression |
| `source` | ig, tiktok, youtube, web, voice-memos, iphone, pdf, ebook, paper |
| `created` / `captured` / `saved` | made / entered the vault / saved by you |
| `creator`, `people`, `url`, `cover`, `location` | when known |
| `my_note` | your own words on why you saved it. Never edited |
| `space`, `spaces_also` | from [[Spaces]] |
| `topics` | 2 to 5 |
| `status` | sources: raw, proposed, filed, archived. Knowledge: draft, approved |
| `idea_status` | seed, developing, drafted, published, parked |
| `learning_status` | queued, in-progress, done, applied |
| `confidence` | high, medium, low |
| `flags` | `low-confidence` · `unsure-space` · `link-only` · `empty` · `continuation` · `duplicate` · `personal-info` |

Add your own any time. A photographer might add `lens`, a cook `cuisine`.

## Audit triggers (checked by `/audit` and `/weekly`)

- 5+ notes in 30 days on a topic with no Space → propose a new Space
- A Space with fewer than 3 notes after 90 days → propose a merge
- Inbox over 25 items → offer to file the newest 10, nothing more
- Two Knowledge notes about the same idea → propose a merge
- More than 80% the same text → flag the duplicate
- A to-do repeated in 3+ notes → `/stale`
