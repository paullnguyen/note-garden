# Send things from your iPhone

You need the [automatic capture](../README.md#the-automatic-way-mac) install, and iCloud Drive on both your phone and Mac.

## Voice memos, photos, videos, PDFs

**Share → Save to Files → iCloud Drive → Capture Drop.**

For a photo or video, you can rename the file to say why you're saving it, like `love these pockets` (two words or more). It lands in the note as `my_note`.

## Links: a one-tap button

Build this once. It takes about 5 minutes. Button names differ a little between iOS versions.

1. Open **Shortcuts**, tap **+**, and name it **Send to Capture Drop**.
2. Tap the **ⓘ**, turn on **Show in Share Sheet**, then tap Done.
3. In the "Receive … from Share Sheet" block, turn off everything except **URLs** and **Text**.
4. Add **Get URLs from Input**. Set its input to **Shortcut Input**.
5. Add **Ask for Input** (type: **Text**, question: `Why'd you save it?`).
6. Add **Text**. Put the **URLs** variable on the first line and **Ask for Input** on the second.
7. Add **Format Date** (date: **Current Date**, format: **Custom**, `yyyy-MM-dd HHmmss`).
8. Add **Set Name**. Input: the **Text** from step 6. Name: `link `, then the **Formatted Date**, then `.txt`.
9. Add **Save File**. Turn **Ask Where to Save** off and choose iCloud Drive → **Capture Drop**.

**Test it:** open a YouTube video → Share → **Send to Capture Drop**. A note shows up on your Mac within a few minutes.

## Know when something's wrong (optional)

Your Mac writes one line to `Capture Drop/_health/status.txt` twice an hour while it's awake. It says `OK` and the date, or `PROBLEM` and why. The same report is in your vault at `00 Inbox/_Health.md`.
