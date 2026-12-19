"""Turns an app name or a web address into ONE category word.

This is how the app knows "scrolling on a social site" without storing which site.
The address is only looked at inside site_category() and is never returned or saved.

Categories: work, chat, social, video, email, meeting, web (a website we do not know), other.
On Windows the site comes from the browser's window title instead (category_from_title).
The lists are plain and short on purpose. Add your own apps and sites to them.
"""

from __future__ import annotations

WORK = "work"
CHAT = "chat"
SOCIAL = "social"
VIDEO = "video"
EMAIL = "email"
MEETING = "meeting"
WEB = "web"
OTHER = "other"

BROWSERS = [
    "Safari", "Firefox", "Google Chrome", "Brave Browser", "Microsoft Edge", "Arc", "Opera", "Vivaldi",
    # Windows program names (lower case, see sources_windows.py)
    "chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe",
    "arc.exe",
]

APPS = {
    # work
    "Code": WORK, "Visual Studio Code": WORK, "Xcode": WORK, "Terminal": WORK, "iTerm2": WORK,
    "PyCharm": WORK, "Cursor": WORK, "Microsoft Word": WORK, "Microsoft Excel": WORK,
    "Microsoft PowerPoint": WORK, "Pages": WORK, "Numbers": WORK, "Keynote": WORK,
    "Notion": WORK, "Obsidian": WORK, "Figma": WORK, "Preview": WORK, "Notes": WORK,
    # chat
    "Messages": CHAT, "WhatsApp": CHAT, "Telegram": CHAT, "Discord": CHAT, "Slack": CHAT,
    "Signal": CHAT,
    # social and video apps
    "Instagram": SOCIAL, "TikTok": SOCIAL, "X": SOCIAL, "Twitter": SOCIAL,
    "Netflix": VIDEO, "YouTube": VIDEO, "Spotify": OTHER, "VLC": VIDEO, "TV": VIDEO,
    # email
    "Mail": EMAIL, "Microsoft Outlook": EMAIL, "Spark": EMAIL,
    # calls
    "Microsoft Teams": MEETING, "zoom.us": MEETING, "FaceTime": MEETING, "Webex": MEETING, "Google Meet": MEETING,
}

# Windows program names. The lookup lower-cases the name first.
WINDOWS_APPS = {
    # work
    "code.exe": WORK, "devenv.exe": WORK, "pycharm64.exe": WORK, "cursor.exe": WORK,
    "windowsterminal.exe": WORK, "cmd.exe": WORK, "powershell.exe": WORK, "pwsh.exe": WORK,
    "winword.exe": WORK, "excel.exe": WORK, "powerpnt.exe": WORK, "onenote.exe": WORK,
    "notion.exe": WORK, "obsidian.exe": WORK, "figma.exe": WORK, "acrobat.exe": WORK,
    "notepad.exe": WORK,
    # chat
    "whatsapp.exe": CHAT, "telegram.exe": CHAT, "discord.exe": CHAT, "slack.exe": CHAT,
    "signal.exe": CHAT,
    # video
    "vlc.exe": VIDEO, "netflix.exe": VIDEO,
    # email
    "outlook.exe": EMAIL, "olk.exe": EMAIL, "thunderbird.exe": EMAIL,
    # calls
    "ms-teams.exe": MEETING, "teams.exe": MEETING, "zoom.exe": MEETING, "webex.exe": MEETING, "ciscocollabhost.exe": MEETING,
}

# Words in a browser window title that give the site away. The title is only looked at
# inside category_from_title() and is never returned or stored. First match wins, so the
# more specific words come first.
TITLE_WORDS = [
    ("whatsapp", CHAT), ("telegram", CHAT), ("messenger", CHAT), ("discord", CHAT),
    ("slack", CHAT),
    ("google meet", MEETING), ("meet -", MEETING), ("zoom meeting", MEETING),
    ("microsoft teams", MEETING),
    ("gmail", EMAIL), ("outlook", EMAIL), ("inbox (", EMAIL),
    ("youtube", VIDEO), ("netflix", VIDEO), ("twitch", VIDEO), ("prime video", VIDEO),
    ("hotstar", VIDEO), ("disney+", VIDEO), ("vimeo", VIDEO),
    ("instagram", SOCIAL), ("facebook", SOCIAL), ("reddit", SOCIAL), ("tiktok", SOCIAL),
    ("snapchat", SOCIAL), ("linkedin", SOCIAL), ("pinterest", SOCIAL), ("threads", SOCIAL),
    ("twitter", SOCIAL), ("/ x", SOCIAL),
    ("github", WORK), ("stack overflow", WORK), ("google docs", WORK),
    ("google sheets", WORK), ("google slides", WORK), ("google drive", WORK),
    ("google calendar", WORK), ("notion", WORK), ("figma", WORK), ("overleaf", WORK),
]

# A site matches if its host is the domain or ends with ".domain".
SITES = {
    "instagram.com": SOCIAL, "facebook.com": SOCIAL, "x.com": SOCIAL, "twitter.com": SOCIAL,
    "reddit.com": SOCIAL, "tiktok.com": SOCIAL, "snapchat.com": SOCIAL, "linkedin.com": SOCIAL,
    "pinterest.com": SOCIAL, "threads.net": SOCIAL,
    "youtube.com": VIDEO, "netflix.com": VIDEO, "twitch.tv": VIDEO, "primevideo.com": VIDEO,
    "hotstar.com": VIDEO, "disneyplus.com": VIDEO, "vimeo.com": VIDEO,
    "web.whatsapp.com": CHAT, "web.telegram.org": CHAT, "messenger.com": CHAT,
    "discord.com": CHAT, "slack.com": CHAT,
    "mail.google.com": EMAIL, "outlook.live.com": EMAIL, "outlook.office.com": EMAIL,
    "meet.google.com": MEETING, "teams.microsoft.com": MEETING, "teams.live.com": MEETING,
    "zoom.us": MEETING, "whereby.com": MEETING,
    "github.com": WORK, "docs.google.com": WORK, "drive.google.com": WORK,
    "notion.so": WORK, "stackoverflow.com": WORK, "overleaf.com": WORK, "figma.com": WORK,
    "canvas.instructure.com": WORK, "calendar.google.com": WORK,
}


def is_browser(app_name: str | None) -> bool:
    return app_name in BROWSERS


def app_category(app_name: str | None) -> str | None:
    """Category of an app name. Browsers return WEB (the site decides the real answer)."""
    if app_name is None:
        return None
    if app_name in BROWSERS:
        return WEB
    if app_name in APPS:
        return APPS[app_name]
    return WINDOWS_APPS.get(app_name.lower(), OTHER)


def site_category(url: str | None) -> str | None:
    """Category of a web address, or None if there is no address.

    Only the host name is looked at. Nothing from the address is kept.
    """
    if not url:
        return None
    text = url.strip().lower()
    if "://" in text:
        text = text.split("://", 1)[1]
    host = text.split("/", 1)[0].split("?", 1)[0].split(":", 1)[0]
    if host.startswith("www."):
        host = host[4:]
    for domain, category in SITES.items():
        if host == domain or host.endswith("." + domain):
            return category
    return WEB


def category_from_title(title: str | None) -> str | None:
    """Category of a browser window title (Windows), or None if there is no title.

    Looks for well known site names in the title, for example "YouTube" or "Instagram".
    It is a guess: a document called "Instagram plan" counts as social. Only the category
    word is returned. Nothing from the title is kept.
    """
    if not title:
        return None
    text = title.lower()
    for word, category in TITLE_WORDS:
        if word in text:
            return category
    return WEB


def category_of_window(app_cat: str | None, site_cat: str | None) -> str | None:
    """The category that counts for a window: the site if we know it, else the app."""
    if site_cat is not None and site_cat != WEB:
        return site_cat
    return app_cat
