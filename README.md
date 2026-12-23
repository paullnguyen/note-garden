<p align="center">
  <img src="assets/hero.svg" width="100%" alt="Note Garden: a voice memo, a photo, a link and a PDF drop into one folder and come out as organized, linked notes." />
</p>

<h1 align="center">Note Garden</h1>

<p align="center">
  <b>Drop anything in. Say <code>/file</code>. Your notes sort themselves.</b><br />
  A low-friction second brain for <a href="https://obsidian.md">Obsidian</a> and <a href="https://claude.com/product/claude-code">Claude Code</a>.
</p>

<p align="center">
  <a href="#install">Install</a> ·
  <a href="#what-people-use-it-for">Use cases</a> ·
  <a href="#commands">Commands</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#your-notes-stay-yours">Privacy</a> ·
  <a href="#faq">FAQ</a>
</p>

<p align="center">
  <a href="https://github.com/paullnguyen/note-garden/actions/workflows/test.yml"><img src="https://github.com/paullnguyen/note-garden/actions/workflows/test.yml/badge.svg" alt="Tests" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-2b7a4b" alt="License: MIT" /></a>
  <img src="https://img.shields.io/badge/vault-Mac%20%C2%B7%20Windows%20%C2%B7%20Linux-555" alt="The vault works on Mac, Windows and Linux" />
  <img src="https://img.shields.io/badge/auto--capture-Mac-555" alt="Automatic capture works on Mac" />
</p>

You already take the notes. Voice memos, screenshots, saved videos, half a thought at 1 AM. The part that breaks is **sorting them later**.

Note Garden does that part. Everything goes in one place, in any state. Claude reads it, gives it a real title, says why it matters *to you*, and shows you one table. You say "approve all".

- **One place to put things.** No folders to choose, no tags to remember.
- **One table to approve.** Nothing moves until you say so.
- **Your words stay yours.** Your own writing is never edited, and nothing is ever deleted.
- **No streaks, no guilt.** Vanish for a month, come back, say `/file`.

## See it work

You mumble this into your phone:

> *"okay so i keep thinking about the reading corner… the real problem is i never start because i picture the whole room finished so maybe the first step is just moving the chair on saturday morning…"*

You also snap a poster by the library door. Later you type `/file`, and you get something like this:

| # | New title | Goes to | Why it matters to you |
|---|---|---|---|
| 1 | 2026-12-20 Voice - Start the reading corner by moving one chair | Home & Lifestyle | Your goal of "finish one room". You also spotted why you stall |
| 2 | 2026-12-20 Photo - Free bookshelf workshop, Saturday 10 AM | Home & Lifestyle | You need a shelf for #1, and it's the same morning |

> **New idea to keep?** *Small steps beat big plans*
>
> Reply **approve all**, or fix by number, like **2 to Creative Projects** or **skip 1**.

Both of those example notes come with it, so you can try this in your first five minutes.

## Install

**You need:** [Obsidian](https://obsidian.md/download) (free) and [Claude Code](https://claude.com/product/claude-code) (needs a paid Claude plan or API credit). You do **not** need to know Git or how to code.

### The easy way: no Terminal

Works on Mac, Windows and Linux.

1. **[Download the ZIP](https://github.com/paullnguyen/note-garden/archive/refs/heads/main.zip)** and double-click it to unzip.
2. Inside is a folder called **`vault`**. Move it to your Documents and rename it to anything you like.
3. In **Obsidian**, choose **Open folder as vault** and pick that folder.
4. In the **Claude desktop app**, open the **Code** tab and pick the same folder.
5. Type **`/setup`**, then **`/file`**.

That's the whole system, with you dropping notes in by hand.

### The automatic way: Mac

This adds **Capture Drop**, a folder that turns voice memos, photos, videos, PDFs and links into notes by itself. Open the **Terminal** app, paste this line, and press Return:

```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/paullnguyen/note-garden/main/install.sh)"
```

It explains each step and asks before it starts. Allow about 3 GB and 10 to 20 minutes, mostly for downloading the speech model. You need [Homebrew](https://brew.sh), and it tells you if that's missing.

<details>
<summary><b>I already have an Obsidian vault</b></summary>
<br />

Download the ZIP, open Terminal, type `cd ` (with a space), drag the unzipped folder onto the window, press Return, then:

```bash
./install.sh --vault "/path/to/your/vault"
```

It only adds files that are missing. Notes and settings you already have are left alone.

</details>

<details>
<summary><b>I've never used GitHub</b></summary>
<br />

GitHub is a website where people share projects. This page is one project. You don't need an account to download it. [GitHub in 2 minutes](docs/github-basics.md) covers the few words worth knowing.

</details>

<details>
<summary><b>Remove it</b></summary>
<br />

The vault is only a folder. To remove automatic capture, run this. Your notes and original files stay.

```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/paullnguyen/note-garden/main/uninstall.sh)"
```

</details>

## What people use it for

| If you… | Drop in | Then say |
|---|---|---|
| **Think out loud** | Voice memos from a walk or the car | `/file`, then `/weekly` to see what you keep coming back to |
| **Save hundreds of posts and never look again** | TikTok, Instagram and YouTube links, or a whole data export | `/pull lighting + small rooms` |
| **Can't start** | Whatever's in your head | `/unstuck` or `/today` |
| **Study** | PDFs, ebooks, lecture recordings, photos of your handwriting | `/pull exam topic + lecture 4` |
| **Make things** | Reference photos, rough ideas, videos of your talks | `/ideas`, `/video-review`, `/brand-drill` |
| **Want to know yourself better** | Your journal | `/profile-me`, `/quarter` |

More, with step-by-step examples: [docs/use-cases.md](docs/use-cases.md)

## Commands

Start with four. The rest can wait.

| Command | What it does |
|---|---|
| **`/setup`** | Asks a few questions, so filing fits your life |
| **`/file`** | Sorts your inbox. One table, you approve, done |
| **`/today`** | 3 priorities, each with a first step under 10 minutes |
| **`/unstuck`** | What's really stopping you, and what worked last time |

<details>
<summary><b>All 15 commands</b></summary>
<br />

| Command | What it does |
|---|---|
| `/debrief` | End-of-day review, drafted from what you wrote |
| `/weekly` | Themes, mood, wins, and one thing to adjust |
| `/stale` | To-dos you keep writing down and never doing |
| `/ideas` | Pulls ideas out of your recent writing |
| `/pull X + Y` | Everything you know about X and Y, and a plan |
| `/research X` | Your notes first, then the web |
| `/profile-me` | An honest outside look at your patterns |
| `/quarter` | 3 or 4 big things for the next 90 days |
| `/brand-drill` | One brand question at a time |
| `/video-review` | Filler words, energy, and what dragged |
| `/audit` | Finds duplicates, broken links and crowded topics |

Each one is a short text file in `vault/.claude/skills`. Change the words and you've changed the command.

</details>

## How it works

```mermaid
flowchart LR
  A["🎙️ Voice memo<br/>📷 Photo<br/>🎬 Video<br/>🔗 Link<br/>📄 PDF"] --> B["Capture Drop<br/>(your Mac reads it)"]
  B --> C["00 Inbox<br/>raw note"]
  C -->|"/file"| D{"One table.<br/>You approve"}
  D --> E["Sources<br/>what came in"]
  D --> F["Knowledge<br/>what you learned"]
  E --> F
  F --> G["Work<br/>what you make"]
```

**Three layers.** *Sources* are the things you saved. *Knowledge* is one note per idea, with links back to the sources that prove it. *Work* is what you do with it.

**Plain files.** Every note is Markdown in a normal folder. If you stop using this, you keep everything.

**What Capture Drop can read**

| Drop in | You get |
|---|---|
| Voice memo or audio (`.m4a .mp3 .wav .aac`) | Full transcript |
| Video (`.mov .mp4 .m4v .mkv`) | Transcript, text on screen, key frames |
| Photo or screenshot (`.heic .jpg .png`) | The picture and the words in it, minus the phone clutter |
| PDF or ebook (`.pdf .epub`) | The full text. Scanned pages are read too |
| YouTube, TikTok or Instagram link | Caption, cover, creator, and the transcript when the site allows it |

Also possible: [send things from your iPhone](docs/iphone.md) · [import all your saved posts](docs/import-saves.md) · [turn YouTube streams into notes](docs/youtube-streams.md) · [old voice memos, backups and settings](docs/advanced.md)

## Your notes stay yours

- **Reading happens on your Mac.** Speech and text in pictures are read on your computer with [whisper.cpp](https://github.com/ggml-org/whisper.cpp) and Apple's built-in text reader. The capture tool has no server, no account and no tracking.
- **Claude sees what it works on.** When you type a command, Claude Code sends the notes it reads to Anthropic, like any Claude chat. Keep anything you don't want read out of the vault.
- **Nothing is deleted.** Originals go to `Capture Archive`, and `/file` logs each move so it can be undone.

The full list of what connects to the internet, and when: [docs/privacy.md](docs/privacy.md)

## FAQ

<details>
<summary><b>Do I have to be organized for this to work?</b></summary>
<br />
No. That's the point. Put things in the inbox in any state.
</details>

<details>
<summary><b>My inbox has 400 things in it.</b></summary>
<br />
<code>/file</code> takes the newest 10 and leaves the rest. Do another 10 when you feel like it, or never.
</details>

<details>
<summary><b>Is it free?</b></summary>
<br />
Note Garden and Obsidian are free. Claude Code needs a paid Claude plan or API credit. Automatic capture runs on your Mac and costs nothing to use.
</details>

<details>
<summary><b>Does it work on Windows?</b></summary>
<br />
The vault and all 15 commands are plain files, so they work anywhere Claude Code does. Automatic capture needs a Mac.
</details>

<details>
<summary><b>Can I use my own topics and folders?</b></summary>
<br />
Yes. Topics are a simple list in <code>System/Spaces.md</code>, and <code>/setup</code> writes it with you. The rules are plain English in <code>System/Filing Rules.md</code>. Keep the folders <code>00 Inbox</code> and <code>Attachments</code> if you use automatic capture.
</details>

<details>
<summary><b>Something isn't working.</b></summary>
<br />
Try <a href="docs/troubleshooting.md">troubleshooting</a>. Still stuck? <a href="https://github.com/paullnguyen/note-garden/issues/new/choose">Ask here</a>. No question is too basic.
</details>

## Help it grow

If this helped, a ⭐ at the top of the page helps other people find it. Ideas and fixes are welcome: [CONTRIBUTING.md](CONTRIBUTING.md).

[MIT license](LICENSE). Use it, change it, share it.
