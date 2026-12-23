"""One-time YouTube sign-in. Opens the browser, then saves a read-only token on this Mac.

Run:  ~/.note-garden/venv/bin/python ~/.note-garden/youtube_auth.py
"""
import subprocess
import sys
import warnings
import webbrowser

warnings.filterwarnings("ignore")

import youtube_watch as yw


class MacOpen(webbrowser.BaseBrowser):
    """Python's own browser launcher can fail silently on macOS; `open` is reliable."""

    def open(self, url, new=0, autoraise=True):
        return subprocess.call(["/usr/bin/open", url]) == 0


def main():
    if not yw.SECRET.exists():
        print("Missing file: %s\nFollow part C of docs/youtube-streams.md first." % yw.SECRET)
        return 1
    yw.SECRET.chmod(0o600)
    from google_auth_oauthlib.flow import InstalledAppFlow
    flow = InstalledAppFlow.from_client_secrets_file(str(yw.SECRET), yw.SCOPES)
    webbrowser.register("macopen", None, MacOpen("macopen"))
    creds = flow.run_local_server(port=0, browser="macopen",
                                  authorization_prompt_message=(
                                      "If no page opened, paste this into a browser ON THIS MAC:\n{url}"), access_type="offline", prompt="consent",
                                  success_message="Done. You can close this tab.")
    if not creds.refresh_token:
        print("Google sent no long-term token. Please run this again.")
        return 1
    items = yw.client(creds).channels().list(part="snippet", mine=True).execute().get("items", [])
    if not items:
        print("That account has no YouTube channel. Run this again and pick the channel you stream to.")
        return 1
    yw.write_private(yw.TOKEN, creds.to_json())
    print("Connected to YouTube channel: %s" % items[0]["snippet"]["title"])
    print("New unlisted streams will show up in your Inbox. The Mac checks every 15 minutes.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
