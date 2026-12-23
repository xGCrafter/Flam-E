"""Turns an app name or a web address into ONE category word.

This is how the app knows "scrolling on a social site" without storing which site.
The address is only looked at inside site_category() and is never returned or saved.

Categories:
  work       coding, docs, notes, design, project tools
  chat       messaging
  social     feeds and communities
  video      streaming and short video
  music      music and podcasts
  email      mail
  meeting    calls
  learning   courses, practice sites, study tools
  reference  encyclopedias, documentation, dictionaries, Q&A, papers
  ai         chat assistants
  news       news, sports and blog reading
  shopping   stores, food delivery, travel booking
  finance    trading, crypto, banks
  games      games and game stores
  web        a website we do not know
  other      an app we do not know

The lists are plain on purpose: add your own apps and sites to them.
Sites are written in blocks of words. A site matches by its host name and by every
parent of it, so "docs.google.com" is looked up first and then "google.com".
On Windows the site comes from the browser's window title instead (category_from_title).
"""

from __future__ import annotations

WORK = "work"
CHAT = "chat"
SOCIAL = "social"
VIDEO = "video"
MUSIC = "music"
EMAIL = "email"
MEETING = "meeting"
LEARNING = "learning"
REFERENCE = "reference"
AI = "ai"
NEWS = "news"
SHOPPING = "shopping"
FINANCE = "finance"
GAMES = "games"
WEB = "web"
OTHER = "other"

BROWSERS = [
    "Safari", "Safari Technology Preview", "Firefox", "Google Chrome", "Google Chrome Canary",
    "Chromium", "Brave Browser", "Microsoft Edge", "Arc", "Opera", "Opera GX", "Vivaldi", "Orion",
    "Zen", "DuckDuckGo", "SigmaOS", "Sidekick",
    # Windows program names (lower case, see sources_windows.py)
    "chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe",
    "arc.exe", "opera_gui.exe", "chromium.exe", "librewolf.exe", "waterfox.exe", "zen.exe",
]

# macOS app names, exactly as the system shows them.
APPS = {
    # work: editors, terminals, notes, office, design
    "Code": WORK, "Visual Studio Code": WORK, "Code - Insiders": WORK, "VSCodium": WORK,
    "Xcode": WORK, "Terminal": WORK, "iTerm2": WORK, "iTerm": WORK, "Warp": WORK,
    "Alacritty": WORK, "kitty": WORK, "Hyper": WORK, "Ghostty": WORK, "WezTerm": WORK,
    "PyCharm": WORK, "PyCharm CE": WORK, "IntelliJ IDEA": WORK, "IntelliJ IDEA CE": WORK,
    "WebStorm": WORK, "CLion": WORK, "GoLand": WORK, "Rider": WORK, "RubyMine": WORK,
    "PhpStorm": WORK, "DataGrip": WORK, "Android Studio": WORK, "Cursor": WORK, "Zed": WORK,
    "Windsurf": WORK, "Sublime Text": WORK, "Atom": WORK, "Nova": WORK, "BBEdit": WORK,
    "TextMate": WORK, "TextEdit": WORK, "MacVim": WORK, "Emacs": WORK, "Arduino IDE": WORK,
    "Arduino": WORK, "CoolTerm": WORK, "Postman": WORK, "Insomnia": WORK, "Docker Desktop": WORK,
    "GitHub Desktop": WORK, "Sourcetree": WORK, "Fork": WORK, "Tower": WORK, "GitKraken": WORK,
    "TablePlus": WORK, "DBeaver": WORK, "Sequel Ace": WORK, "MongoDB Compass": WORK,
    "Jupyter": WORK, "Anaconda-Navigator": WORK, "RStudio": WORK, "MATLAB": WORK,
    "Microsoft Word": WORK, "Microsoft Excel": WORK, "Microsoft PowerPoint": WORK,
    "Microsoft OneNote": WORK, "Pages": WORK, "Numbers": WORK, "Keynote": WORK,
    "Notion": WORK, "Obsidian": WORK, "Logseq": WORK, "Bear": WORK, "Craft": WORK,
    "Things": WORK, "Things3": WORK, "OmniFocus": WORK, "Todoist": WORK, "Reminders": WORK,
    "Calendar": WORK, "Fantastical": WORK, "Notes": WORK, "Evernote": WORK, "Typora": WORK,
    "Zotero": WORK, "Preview": WORK, "Adobe Acrobat": WORK, "PDF Expert": WORK, "Skim": WORK,
    "Figma": WORK, "Sketch": WORK, "Affinity Designer": WORK, "Affinity Photo": WORK,
    "Blender": WORK, "Final Cut Pro": WORK, "DaVinci Resolve": WORK, "Logic Pro": WORK,
    "GarageBand": WORK, "Linear": WORK, "Slack Huddle": CHAT, "Raycast": OTHER,
    # chat
    "Messages": CHAT, "WhatsApp": CHAT, "WhatsApp Beta": CHAT, "Telegram": CHAT, "Discord": CHAT,
    "Slack": CHAT, "Signal": CHAT, "Skype": CHAT, "Viber": CHAT, "WeChat": CHAT, "LINE": CHAT,
    "Element": CHAT, "Messenger": CHAT, "Beeper": CHAT, "Zalo": CHAT, "KakaoTalk": CHAT,
    # social and video apps
    "Instagram": SOCIAL, "TikTok": SOCIAL, "X": SOCIAL, "Twitter": SOCIAL, "Facebook": SOCIAL,
    "Threads": SOCIAL, "Bluesky": SOCIAL, "Ivory": SOCIAL, "Tweetbot": SOCIAL, "Reddit": SOCIAL,
    "Netflix": VIDEO, "YouTube": VIDEO, "VLC": VIDEO, "TV": VIDEO, "IINA": VIDEO, "mpv": VIDEO,
    "QuickTime Player": VIDEO, "Plex": VIDEO, "Infuse": VIDEO, "Disney+": VIDEO,
    "Prime Video": VIDEO, "Kodi": VIDEO, "Stremio": VIDEO, "Twitch": VIDEO, "Crunchyroll": VIDEO,
    # music
    "Spotify": MUSIC, "Music": MUSIC, "Podcasts": MUSIC, "Amazon Music": MUSIC, "Tidal": MUSIC,
    "Deezer": MUSIC, "YouTube Music": MUSIC, "SoundCloud": MUSIC, "Audible": MUSIC, "Pandora": MUSIC,
    # email
    "Mail": EMAIL, "Microsoft Outlook": EMAIL, "Spark": EMAIL, "Airmail": EMAIL, "Mimestream": EMAIL,
    "Thunderbird": EMAIL, "Superhuman": EMAIL, "Canary Mail": EMAIL, "Proton Mail": EMAIL,
    # calls
    "Microsoft Teams": MEETING, "Microsoft Teams (work or school)": MEETING, "zoom.us": MEETING,
    "FaceTime": MEETING, "Webex": MEETING, "Cisco Webex Meetings": MEETING, "Google Meet": MEETING,
    "GoToMeeting": MEETING, "BlueJeans": MEETING, "Around": MEETING,
    # reference and study
    "Dictionary": REFERENCE, "Books": REFERENCE, "Anki": LEARNING, "Duolingo": LEARNING,
    "Quizlet": LEARNING, "Brilliant": LEARNING, "Khan Academy": LEARNING,
    # ai
    "ChatGPT": AI, "Claude": AI, "Perplexity": AI, "Copilot": AI, "Ollama": AI, "LM Studio": AI,
    # finance
    "Stocks": FINANCE, "TradingView": FINANCE, "Robinhood": FINANCE, "Coinbase": FINANCE,
    # games
    "Steam": GAMES, "Epic Games Launcher": GAMES, "Battle.net": GAMES, "Minecraft": GAMES,
    "Minecraft Launcher": GAMES, "League of Legends": GAMES, "Riot Client": GAMES,
    "Roblox": GAMES, "RobloxPlayer": GAMES, "Fortnite": GAMES, "Chess": GAMES, "GeForceNOW": GAMES,
    "GOG Galaxy": GAMES, "Origin": GAMES, "EA app": GAMES, "Heroic": GAMES, "OpenEmu": GAMES,
    "Dolphin": GAMES, "PCSX2": GAMES, "RetroArch": GAMES, "Genshin Impact": GAMES,
    "Valorant": GAMES, "Counter-Strike 2": GAMES, "Dota 2": GAMES, "Among Us": GAMES,
}

# Start of an app name that stands for a whole family of apps (versions change the rest).
APP_PREFIXES = [
    ("Adobe ", WORK), ("JetBrains ", WORK), ("Microsoft Visual Studio", WORK),
]

# Windows program names. The lookup lower-cases the name first.
WINDOWS_APPS = {
    # work
    "code.exe": WORK, "code - insiders.exe": WORK, "devenv.exe": WORK, "pycharm64.exe": WORK,
    "idea64.exe": WORK, "webstorm64.exe": WORK, "clion64.exe": WORK, "goland64.exe": WORK,
    "rider64.exe": WORK, "rubymine64.exe": WORK, "phpstorm64.exe": WORK, "datagrip64.exe": WORK,
    "studio64.exe": WORK, "cursor.exe": WORK, "windsurf.exe": WORK, "zed.exe": WORK,
    "sublime_text.exe": WORK, "notepad++.exe": WORK, "notepad.exe": WORK, "atom.exe": WORK,
    "arduino ide.exe": WORK, "arduino.exe": WORK, "putty.exe": WORK, "postman.exe": WORK,
    "insomnia.exe": WORK, "docker desktop.exe": WORK, "githubdesktop.exe": WORK,
    "sourcetree.exe": WORK, "gitkraken.exe": WORK, "dbeaver.exe": WORK, "tableplus.exe": WORK,
    "matlab.exe": WORK, "rstudio.exe": WORK, "jupyter-notebook.exe": WORK,
    "windowsterminal.exe": WORK, "wt.exe": WORK, "cmd.exe": WORK, "powershell.exe": WORK,
    "pwsh.exe": WORK, "mintty.exe": WORK, "wsl.exe": WORK, "bash.exe": WORK, "conhost.exe": WORK,
    "winword.exe": WORK, "excel.exe": WORK, "powerpnt.exe": WORK, "onenote.exe": WORK,
    "msaccess.exe": WORK, "mspub.exe": WORK, "visio.exe": WORK, "winproj.exe": WORK,
    "notion.exe": WORK, "obsidian.exe": WORK, "logseq.exe": WORK, "typora.exe": WORK,
    "evernote.exe": WORK, "todoist.exe": WORK, "figma.exe": WORK, "zotero.exe": WORK,
    "acrobat.exe": WORK, "acrord32.exe": WORK, "sumatrapdf.exe": WORK, "foxitreader.exe": WORK,
    "photoshop.exe": WORK, "illustrator.exe": WORK, "indesign.exe": WORK, "afterfx.exe": WORK,
    "premiere pro.exe": WORK, "blender.exe": WORK, "davinciresolve.exe": WORK,
    "resolve.exe": WORK, "obs64.exe": WORK, "gimp-2.10.exe": WORK, "inkscape.exe": WORK,
    "linear.exe": WORK, "mspaint.exe": OTHER,
    # chat
    "whatsapp.exe": CHAT, "telegram.exe": CHAT, "discord.exe": CHAT, "slack.exe": CHAT,
    "signal.exe": CHAT, "skype.exe": CHAT, "viber.exe": CHAT, "wechat.exe": CHAT,
    "line.exe": CHAT, "element.exe": CHAT, "messenger.exe": CHAT, "beeper.exe": CHAT,
    # video
    "vlc.exe": VIDEO, "netflix.exe": VIDEO, "mpc-hc64.exe": VIDEO, "mpc-hc.exe": VIDEO,
    "potplayermini64.exe": VIDEO, "potplayermini.exe": VIDEO, "mpv.exe": VIDEO,
    "plex.exe": VIDEO, "kodi.exe": VIDEO, "stremio.exe": VIDEO, "disneyplus.exe": VIDEO,
    "primevideo.exe": VIDEO, "twitch.exe": VIDEO, "crunchyroll.exe": VIDEO,
    "wmplayer.exe": VIDEO, "video.ui.exe": VIDEO, "tiktok.exe": SOCIAL,
    # music
    "spotify.exe": MUSIC, "applemusic.exe": MUSIC, "itunes.exe": MUSIC, "music.ui.exe": MUSIC,
    "musicbee.exe": MUSIC, "foobar2000.exe": MUSIC, "tidal.exe": MUSIC, "deezer.exe": MUSIC,
    "amazon music.exe": MUSIC, "soundcloud.exe": MUSIC, "audible.exe": MUSIC,
    # email
    "outlook.exe": EMAIL, "olk.exe": EMAIL, "thunderbird.exe": EMAIL, "hxoutlook.exe": EMAIL,
    "mailspring.exe": EMAIL, "protonmail.exe": EMAIL, "em client.exe": EMAIL,
    # calls
    "ms-teams.exe": MEETING, "teams.exe": MEETING, "zoom.exe": MEETING, "webex.exe": MEETING,
    "ciscocollabhost.exe": MEETING, "atmgr.exe": MEETING, "gotomeeting.exe": MEETING,
    # study, ai, finance
    "anki.exe": LEARNING, "duolingo.exe": LEARNING, "chatgpt.exe": AI, "claude.exe": AI,
    "perplexity.exe": AI, "ollama.exe": AI, "lm studio.exe": AI, "tradingview.exe": FINANCE,
    # games
    "steam.exe": GAMES, "steamwebhelper.exe": GAMES, "epicgameslauncher.exe": GAMES,
    "battle.net.exe": GAMES, "riotclientservices.exe": GAMES, "riotclientux.exe": GAMES,
    "valorant.exe": GAMES, "valorant-win64-shipping.exe": GAMES, "leagueclient.exe": GAMES,
    "league of legends.exe": GAMES, "robloxplayerbeta.exe": GAMES, "robloxstudiobeta.exe": WORK,
    "minecraft.exe": GAMES, "minecraftlauncher.exe": GAMES, "fortniteclient-win64-shipping.exe": GAMES,
    "gta5.exe": GAMES, "cs2.exe": GAMES, "dota2.exe": GAMES, "eadesktop.exe": GAMES,
    "origin.exe": GAMES, "galaxyclient.exe": GAMES, "geforcenow.exe": GAMES, "ubisoftconnect.exe": GAMES,
    "upc.exe": GAMES, "xboxpcapp.exe": GAMES, "gamebar.exe": GAMES, "bgmi.exe": GAMES,
    "genshinimpact.exe": GAMES, "yuanshen.exe": GAMES, "aow_exe.exe": GAMES, "hd-player.exe": GAMES,
    "bluestacks.exe": GAMES, "dolphin.exe": GAMES, "retroarch.exe": GAMES, "pcsx2.exe": GAMES,
    "chess.exe": GAMES,
}

# Words in a browser window title that give the site away. The title is only looked at
# inside category_from_title() and is never returned or stored. First match wins, so the
# more specific words come first. Only names that are unlikely in other titles are used.
TITLE_WORDS = [
    # most specific first
    ("youtube music", MUSIC), ("amazon music", MUSIC), ("apple music", MUSIC),
    ("genius lyrics", MUSIC), ("lyrics", MUSIC),
    ("prime video", VIDEO), ("linkedin learning", LEARNING), ("google classroom", LEARNING),
    ("google scholar", REFERENCE), ("google translate", REFERENCE), ("google keep", WORK),
    ("google gemini", AI), ("microsoft copilot", AI), ("stack overflow", WORK),
    ("stack exchange", REFERENCE), ("google meet", MEETING), ("meet -", MEETING),
    ("zoom meeting", MEETING), ("microsoft teams", MEETING),
    ("google docs", WORK), ("google sheets", WORK), ("google slides", WORK),
    ("google drive", WORK), ("google calendar", WORK), ("google colab", WORK),
    ("hugging face", WORK), ("pull request", WORK), ("pull requests", WORK),
    # chat
    ("whatsapp", CHAT), ("telegram", CHAT), ("messenger", CHAT), ("discord", CHAT),
    ("slack", CHAT), ("skype", CHAT),
    # email
    ("gmail", EMAIL), ("outlook", EMAIL), ("inbox (", EMAIL), ("proton mail", EMAIL),
    ("yahoo mail", EMAIL), ("zoho mail", EMAIL),
    # video
    ("youtube", VIDEO), ("netflix", VIDEO), ("twitch", VIDEO), ("hotstar", VIDEO),
    ("jiocinema", VIDEO), ("sonyliv", VIDEO), ("zee5", VIDEO), ("mx player", VIDEO),
    ("disney+", VIDEO), ("vimeo", VIDEO), ("dailymotion", VIDEO), ("crunchyroll", VIDEO),
    ("hulu", VIDEO), ("hbo max", VIDEO), ("bilibili", VIDEO), 
    ("anime", VIDEO), ("fmovies", VIDEO), ("123movies", VIDEO), ("movies", VIDEO),
    # music
    ("spotify", MUSIC), ("soundcloud", MUSIC), ("jiosaavn", MUSIC), ("gaana", MUSIC),
    ("wynk", MUSIC), ("deezer", MUSIC), ("bandcamp", MUSIC), 
    # social
    ("instagram", SOCIAL), ("facebook", SOCIAL), ("reddit", SOCIAL), ("tiktok", SOCIAL),
    ("snapchat", SOCIAL), ("linkedin", SOCIAL), ("pinterest", SOCIAL), ("threads", SOCIAL),
    ("twitter", SOCIAL), ("/ x", SOCIAL), ("tumblr", SOCIAL), ("quora", SOCIAL),
    ("bluesky", SOCIAL), ("mastodon", SOCIAL), ("imgur", SOCIAL), ("9gag", SOCIAL),
    ("tinder", SOCIAL), ("sharechat", SOCIAL), ("bereal", SOCIAL),
    ("character.ai", SOCIAL),
    # ai
    ("chatgpt", AI), ("openai", AI), ("perplexity", AI), ("deepseek", AI), ("claude", AI),
    ("notebooklm", AI), ("midjourney", AI), ("mistral", AI),
    # work
    ("github", WORK), ("gitlab", WORK), ("bitbucket", WORK), ("notion", WORK), ("figma", WORK),
    ("overleaf", WORK), ("jira", WORK), ("confluence", WORK), ("trello", WORK), ("asana", WORK),
    ("clickup", WORK), ("airtable", WORK), ("miro", WORK), ("canva", WORK), ("vercel", WORK),
    ("netlify", WORK), ("kaggle", WORK), ("codepen", WORK), ("replit", WORK),
    ("codesandbox", WORK), ("aws console", WORK), ("azure portal", WORK), ("sharepoint", WORK),
    ("onedrive", WORK), ("dropbox", WORK), ("grammarly", WORK), ("postman", WORK),
    # learning
    ("coursera", LEARNING), ("udemy", LEARNING), ("khan academy", LEARNING), ("edx", LEARNING),
    ("duolingo", LEARNING), ("leetcode", LEARNING), ("hackerrank", LEARNING),
    ("codeforces", LEARNING), ("codechef", LEARNING), ("geeksforgeeks", LEARNING),
    ("w3schools", LEARNING), ("freecodecamp", LEARNING), ("codecademy", LEARNING),
    ("quizlet", LEARNING), ("byju", LEARNING),
    ("unacademy", LEARNING), ("vedantu", LEARNING), ("physics wallah", LEARNING),
    ("nptel", LEARNING), ("skillshare", LEARNING), ("pluralsight", LEARNING),
    ("datacamp", LEARNING), ("chegg", LEARNING), ("brainly", LEARNING), ("ted talk", LEARNING),
    ("tutorialspoint", LEARNING), ("javatpoint", LEARNING), ("programiz", LEARNING),
    ("neetcode", LEARNING), ("interviewbit", LEARNING), ("hackerearth", LEARNING),
    # reference
    ("wikipedia", REFERENCE), ("wiktionary", REFERENCE), ("britannica", REFERENCE),
    ("merriam-webster", REFERENCE), ("dictionary.com", REFERENCE), ("thesaurus", REFERENCE),
    ("wikihow", REFERENCE), ("fandom", REFERENCE), ("arxiv", REFERENCE),
    ("mdn web docs", REFERENCE), ("cppreference", REFERENCE), ("wolfram", REFERENCE),
    ("espressif", REFERENCE), ("pypi", REFERENCE), ("readthedocs", REFERENCE),
    ("sciencedirect", REFERENCE), ("researchgate", REFERENCE), ("ieee xplore", REFERENCE),
    ("documentation", REFERENCE), ("api reference", REFERENCE),
    # news and blogs
    ("hacker news", NEWS), ("bbc news", NEWS), ("| cnn", NEWS), ("- cnn", NEWS), ("new york times", NEWS),
    ("the guardian", NEWS), ("reuters", NEWS), ("bloomberg", NEWS), ("the verge", NEWS),
    ("techcrunch", NEWS), ("ars technica", NEWS), ("| wired", NEWS), ("ndtv", NEWS),
    ("the hindu", NEWS), ("hindustan times", NEWS), ("times of india", NEWS),
    ("indian express", NEWS), ("livemint", NEWS), ("economic times", NEWS),
    ("cricbuzz", NEWS), ("espncricinfo", NEWS), ("espn", NEWS), ("sportskeeda", NEWS),
    ("al jazeera", NEWS), ("washington post", NEWS), ("forbes", NEWS),
    ("business insider", NEWS), ("huffpost", NEWS), ("buzzfeed", NEWS), ("| medium", NEWS),
    ("- medium", NEWS), ("substack", NEWS), ("flipboard", NEWS), ("feedly", NEWS),
    ("moneycontrol", NEWS), ("news18", NEWS), ("india today", NEWS), ("scroll.in", NEWS),
    # finance
    ("tradingview", FINANCE), ("coinmarketcap", FINANCE), ("coingecko", FINANCE),
    ("zerodha", FINANCE), ("groww", FINANCE), ("investing.com", FINANCE),
    ("yahoo finance", FINANCE), ("robinhood", FINANCE), ("coinbase", FINANCE),
    ("binance", FINANCE), ("wazirx", FINANCE), ("coindcx", FINANCE), ("upstox", FINANCE),
    ("paypal", FINANCE), ("net banking", FINANCE), ("netbanking", FINANCE),
    # games
    ("steam community", GAMES), ("welcome to steam", GAMES), (" on steam", GAMES),
    ("epic games", GAMES), ("roblox", GAMES), ("minecraft", GAMES), ("chess.com", GAMES),
    ("lichess", GAMES), ("poki", GAMES), ("crazygames", GAMES), ("itch.io", GAMES),
    ("geoguessr", GAMES), ("gamespot", GAMES), ("kotaku", GAMES), ("pc gamer", GAMES),
    ("miniclip", GAMES), ("friv", GAMES), ("op.gg", GAMES), ("battle.net", GAMES),
    ("unblocked games", GAMES),
    # shopping and booking (amazon after amazon music and prime video above)
    ("amazon", SHOPPING), ("flipkart", SHOPPING), ("myntra", SHOPPING), ("ajio", SHOPPING),
    ("meesho", SHOPPING), ("nykaa", SHOPPING), ("ebay", SHOPPING), ("etsy", SHOPPING),
    ("aliexpress", SHOPPING), ("alibaba", SHOPPING), ("walmart", SHOPPING),
    ("swiggy", SHOPPING), ("zomato", SHOPPING), ("blinkit", SHOPPING), ("bigbasket", SHOPPING),
    ("zepto", SHOPPING), ("makemytrip", SHOPPING), ("goibibo", SHOPPING), ("airbnb", SHOPPING),
    ("booking.com", SHOPPING), ("irctc", SHOPPING), ("olx", SHOPPING), ("ikea", SHOPPING),
    ("shein", SHOPPING), ("temu", SHOPPING), ("decathlon", SHOPPING), ("bookmyshow", SHOPPING),
    ("croma", SHOPPING), ("snapdeal", SHOPPING), ("tata cliq", SHOPPING),
    ("add to cart", SHOPPING), ("gsmarena", SHOPPING),
]

SITE_LISTS = {
    SOCIAL: """
        instagram.com facebook.com fb.com fb.watch x.com twitter.com t.co reddit.com redd.it
        tiktok.com snapchat.com linkedin.com pinterest.com pinterest.co.uk threads.net threads.com
        tumblr.com quora.com bsky.app bsky.social mastodon.social mastodon.online vk.com weibo.com
        9gag.com imgur.com ifunny.co sharechat.com bereal.com tinder.com bumble.com hinge.co
        okcupid.com badoo.com truthsocial.com gab.com parler.com lemon8-app.com clubhouse.com
        nextdoor.com meetup.com goodreads.com letterboxd.com untappd.com strava.com
        facebook.net fbcdn.net character.ai janitorai.com wattpad.com
        """,
    VIDEO: """
        youtube.com youtu.be netflix.com twitch.tv primevideo.com hotstar.com jiocinema.com
        jiohotstar.com sonyliv.com zee5.com mxplayer.in altt.in voot.com erosnow.com hoichoi.tv
        aha.video sunnxt.com disneyplus.com disney.com vimeo.com hulu.com max.com hbomax.com
        peacocktv.com paramountplus.com crunchyroll.com funimation.com dailymotion.com rumble.com
        bilibili.com kick.com plex.tv tubitv.com pluto.tv fmovies.to fmovies.ps 123movies.com
        soap2day.to hianime.to aniwatch.to 9anime.to gogoanime.cl myflixer.to putlocker.vip
        yts.mx dramacool.sr viki.com appletv.apple.com tv.apple.com youtubekids.com
        netflix.net nflxvideo.net animepahe.ru animixplay.to kissanime.com bflix.to movie4u.com
        vegamovies.nl filmyzilla.com mp4moviez.com hdhub4u.tv skymovieshd.com
        """,
    MUSIC: """
        spotify.com open.spotify.com music.youtube.com soundcloud.com music.apple.com gaana.com
        jiosaavn.com saavn.com wynk.in hungama.com deezer.com tidal.com pandora.com last.fm
        bandcamp.com audiomack.com music.amazon.com music.amazon.in genius.com azlyrics.com
        musixmatch.com shazam.com podcasts.apple.com anchor.fm audible.com audible.in
        radio.garden tunein.com iheart.com mixcloud.com beatport.com
        """,
    EMAIL: """
        mail.google.com outlook.live.com outlook.office.com outlook.office365.com mail.yahoo.com
        mail.proton.me mail.zoho.com mail.aol.com hey.com fastmail.com superhuman.com
        mail.ru gmx.com mail.com tutanota.com tuta.com inbox.google.com
        webmail.hostinger.com roundcube.net
        """,
    CHAT: """
        web.whatsapp.com whatsapp.com web.telegram.org telegram.org messenger.com discord.com
        discordapp.com app.slack.com slack.com chat.google.com web.skype.com app.element.io
        element.io groupme.com line.me viber.com wechat.com signal.org zulip.com
        mattermost.com rocket.chat gitter.im app.gather.town
        """,
    MEETING: """
        meet.google.com teams.microsoft.com teams.live.com zoom.us zoom.com whereby.com webex.com
        gotomeeting.com goto.com around.co bluejeans.com meet.jit.si jitsi.org riverside.fm
        streamyard.com skype.com huddle01.com dialpad.com ringcentral.com 8x8.vc
        """,
    WORK: """
        github.com gitlab.com bitbucket.org stackoverflow.com overleaf.com figma.com
        docs.google.com drive.google.com sheets.google.com slides.google.com calendar.google.com
        keep.google.com colab.research.google.com notion.so notion.site coda.io airtable.com
        trello.com asana.com linear.app atlassian.net jira.com confluence.com clickup.com
        monday.com miro.com canva.com lucid.app lucidchart.com diagrams.net draw.io excalidraw.com
        office.com office365.com sharepoint.com onedrive.live.com dropbox.com box.com
        canvas.instructure.com instructure.com vercel.com netlify.com heroku.com render.com
        railway.app fly.io cloudflare.com digitalocean.com supabase.com firebase.google.com
        console.firebase.google.com console.aws.amazon.com portal.azure.com
        console.cloud.google.com replit.com codesandbox.io codepen.io jsfiddle.net stackblitz.com
        glitch.com huggingface.co kaggle.com wandb.ai sentry.io datadoghq.com grafana.com
        postman.com mongodb.com cloud.mongodb.com planetscale.com neon.tech upstash.com
        zapier.com calendly.com grammarly.com regex101.com jsonformatter.org
        wokwi.com tinkercad.com circuito.io easyeda.com kicad.org snapcraft.io
        docker.com hub.docker.com circleci.com travis-ci.com app.circleci.com gitpod.io
        coder.com typeform.com tally.so forms.gle forms.office.com
        slite.com evernote.com roamresearch.com obsidian.md workflowy.com todoist.com ticktick.com
        any.do basecamp.com wrike.com smartsheet.com zoho.com freshworks.com hubspot.com
        salesforce.com my.salesforce.com quickbooks.intuit.com xero.com zoho.in
        """,
    AI: """
        chatgpt.com chat.openai.com openai.com platform.openai.com claude.ai console.anthropic.com
        gemini.google.com bard.google.com aistudio.google.com notebooklm.google.com
        perplexity.ai copilot.microsoft.com poe.com deepseek.com chat.deepseek.com grok.com
        you.com midjourney.com lmarena.ai chat.mistral.ai mistral.ai phind.com kimi.com
        qwen.ai chat.qwen.ai meta.ai pi.ai suno.com runwayml.com leonardo.ai stability.ai
        civitai.com lexica.art labs.google
        """,
    LEARNING: """
        coursera.org udemy.com edx.org khanacademy.org brilliant.org duolingo.com leetcode.com
        hackerrank.com hackerearth.com codechef.com codeforces.com atcoder.jp geeksforgeeks.org
        w3schools.com freecodecamp.org codecademy.com datacamp.com pluralsight.com udacity.com
        skillshare.com masterclass.com realpython.com tutorialspoint.com javatpoint.com
        programiz.com scaler.com interviewbit.com neetcode.io cs50.harvard.edu ocw.mit.edu
        nptel.ac.in swayam.gov.in unacademy.com byjus.com vedantu.com toppr.com doubtnut.com
        pw.live physicswallah.live embibe.com meritnation.com ncert.nic.in diksha.gov.in
        quizlet.com ankiweb.net brainly.com chegg.com coursehero.com numerade.com symbolab.com
        desmos.com geogebra.org classroom.google.com ted.com open.edu futurelearn.com
        alison.com codewars.com exercism.org projecteuler.net codingame.com
        kodekloud.com educative.io frontendmentor.io theodinproject.com sololearn.com mimo.org
        mathway.com photomath.com testbook.com adda247.com gradeup.co shiksha.com
        aakash.ac.in allen.ac.in fiitjee.com careers360.com collegedunia.com
        jeemain.nta.ac.in neet.nta.nic.in nta.ac.in cuet.samarth.ac.in studyiq.com
        """,
    REFERENCE: """
        wikipedia.org wikimedia.org wiktionary.org wikibooks.org wikiquote.org britannica.com
        merriam-webster.com dictionary.com thesaurus.com dictionary.cambridge.org
        oxfordlearnersdictionaries.com collinsdictionary.com translate.google.com deepl.com
        wolframalpha.com developer.mozilla.org docs.python.org devdocs.io readthedocs.io
        readthedocs.org learn.microsoft.com docs.microsoft.com developer.apple.com
        developer.android.com developer.chrome.com docs.oracle.com cppreference.com
        cplusplus.com doc.rust-lang.org docs.rs crates.io pkg.go.dev go.dev npmjs.com pypi.org
        docs.docker.com kubernetes.io nodejs.org react.dev reactjs.org vuejs.org angular.io
        tailwindcss.com getbootstrap.com nextjs.org expressjs.com palletsprojects.com
        djangoproject.com numpy.org pandas.pydata.org scikit-learn.org pytorch.org tensorflow.org
        matplotlib.org docs.aws.amazon.com cloud.google.com docs.github.com espressif.com
        docs.espressif.com arduino.cc docs.arduino.cc platformio.org micropython.org
        randomnerdtutorials.com stackexchange.com superuser.com serverfault.com askubuntu.com
        mathoverflow.net man7.org linux.die.net caniuse.com archive.org gutenberg.org
        openlibrary.org wikihow.com fandom.com scholar.google.com jstor.org arxiv.org
        researchgate.net semanticscholar.org pubmed.ncbi.nlm.nih.gov ncbi.nlm.nih.gov
        sciencedirect.com springer.com link.springer.com ieeexplore.ieee.org ieee.org dl.acm.org
        acm.org nature.com science.org plos.org biorxiv.org medrxiv.org sci-hub.se
        wikidata.org unicode.org rfc-editor.org w3.org whatwg.org ecma-international.org
        sqlite.org postgresql.org mysql.com redis.io docs.mongodb.com pytest.org
        packaging.python.org python.org pep8.org docs.conda.io
        cmake.org gnu.org kernel.org wiki.archlinux.org man.archlinux.org tldp.org
        howtogeek.com wikiwand.com infoplease.com
        """,
    NEWS: """
        bbc.com bbc.co.uk cnn.com nytimes.com theguardian.com washingtonpost.com reuters.com
        apnews.com bloomberg.com ft.com wsj.com economist.com forbes.com businessinsider.com
        theverge.com techcrunch.com wired.com arstechnica.com engadget.com gizmodo.com
        mashable.com vice.com buzzfeed.com huffpost.com nbcnews.com cbsnews.com abcnews.go.com
        foxnews.com usatoday.com npr.org aljazeera.com dw.com news.google.com news.yahoo.com
        msn.com indiatimes.com ndtv.com thehindu.com hindustantimes.com indianexpress.com
        news18.com indiatoday.in livemint.com economictimes.com business-standard.com scroll.in
        thewire.in theprint.in firstpost.com deccanherald.com telegraphindia.com dnaindia.com
        zeenews.india.com republicworld.com aajtak.in abplive.com jagran.com bhaskar.com
        amarujala.com thequint.com medianama.com cricbuzz.com espncricinfo.com espn.com espn.in
        sportskeeda.com skysports.com goal.com bleacherreport.com theathletic.com
        news.ycombinator.com lobste.rs slashdot.org medium.com substack.com
        towardsdatascience.com hashnode.com flipboard.com feedly.com inoreader.com getpocket.com
        dev.to css-tricks.com smashingmagazine.com alistapart.com
        producthunt.com indiehackers.com theregister.com zdnet.com cnet.com pcmag.com tomshardware.com
        anandtech.com 9to5mac.com 9to5google.com macrumors.com androidauthority.com xda-developers.com
        telegraph.co.uk independent.co.uk dailymail.co.uk thesun.co.uk mirror.co.uk
        sky.com euronews.com france24.com scmp.com straitstimes.com japantimes.co.jp
        theatlantic.com newyorker.com vox.com slate.com politico.com axios.com time.com
        newsweek.com thehill.com latimes.com chicagotribune.com nypost.com
        cricinfo.com iplt20.com espnfootball.com transfermarkt.com fotmob.com
        sofascore.com flashscore.com livescore.com nba.com nfl.com mlb.com nhl.com formula1.com
        weather.com accuweather.com timeanddate.com
        """,
    SHOPPING: """
        amazon.com amazon.in amazon.co.uk amazon.de amazon.ca amazon.com.au amazon.co.jp
        amazon.fr amazon.it amazon.es amazon.ae amazon.sg flipkart.com myntra.com ajio.com
        meesho.com nykaa.com snapdeal.com tatacliq.com croma.com reliancedigital.in jiomart.com
        bigbasket.com blinkit.com zeptonow.com swiggy.com zomato.com dunzo.com instamart.com
        ebay.com etsy.com aliexpress.com alibaba.com walmart.com target.com bestbuy.com
        costco.com ikea.com shein.com temu.com wish.com zara.com hm.com nike.com adidas.com
        uniqlo.com olx.in quikr.com cardekho.com cars24.com carwale.com makemytrip.com
        goibibo.com booking.com airbnb.com expedia.com skyscanner.com skyscanner.net cleartrip.com
        irctc.co.in redbus.in ixigo.com easemytrip.com yatra.com agoda.com tripadvisor.com
        kayak.com bookmyshow.com paytminsider.com district.in gsmarena.com pcpartpicker.com
        91mobiles.com smartprix.com pricebaba.com mysmartprice.com 99acres.com magicbricks.com
        housing.com nobroker.in practo.com 1mg.com pharmeasy.in netmeds.com lenskart.com
        pepperfry.com urbanladder.com firstcry.com decathlon.in boat-lifestyle.com
        purplle.com bewakoof.com snitch.co.in thesouledstore.com
        dominos.co.in pizzahut.co.in mcdelivery.co.in kfc.co.in starbucks.in ubereats.com
        doordash.com grubhub.com instacart.com uber.com ola.com olacabs.com rapido.bike
        """,
    FINANCE: """
        tradingview.com coinmarketcap.com coingecko.com binance.com coindcx.com wazirx.com
        kite.zerodha.com zerodha.com groww.in upstox.com angelone.in moneycontrol.com screener.in
        investing.com finance.yahoo.com nseindia.com bseindia.com robinhood.com coinbase.com
        kraken.com etoro.com fidelity.com schwab.com vanguard.com paypal.com hdfcbank.com
        onlinesbi.sbi sbi.co.in icicibank.com axisbank.com kotak.com paytm.com phonepe.com
        razorpay.com stripe.com wise.com revolut.com mintos.com 5paisa.com dhan.co
        tickertape.in trendlyne.com chartink.com stockedge.com smallcase.com
        cred.club bankbazaar.com policybazaar.com
        """,
    GAMES: """
        store.steampowered.com steamcommunity.com steampowered.com epicgames.com roblox.com
        minecraft.net miniclip.com poki.com crazygames.com y8.com kongregate.com itch.io
        chess.com lichess.org playstation.com xbox.com ea.com ubisoft.com blizzard.com battle.net
        riotgames.com leagueoflegends.com playvalorant.com op.gg garena.com
        play.geforcenow.com pokemon.com gamespot.com ign.com polygon.com kotaku.com pcgamer.com
        gamefaqs.gamespot.com geoguessr.com tracker.gg gog.com humblebundle.com fanatical.com
        igg-games.com fitgirl-repacks.site skidrowreloaded.com play2048.co wordle.com
        skribbl.io gartic.io agar.io slither.io krunker.io shellshock.io town-of-salem.com
        pokerstars.com betway.com bet365.com dream11.com mpl.live rummycircle.com
        newgrounds.com armorgames.com addictinggames.com cool-math-games.com coolmathgames.com
        unblockedgames.com now.gg poki.net chess24.com chesstempo.com
        """,
}


def build_sites() -> dict:
    sites = {}
    for category, text in SITE_LISTS.items():
        for domain in text.split():
            if "/" in domain or "." not in domain:
                continue  # a note or a path, not a host name
            if domain in sites and sites[domain] != category:
                raise ValueError(domain + " is in two category lists")
            sites[domain] = category
    return sites


# A site matches if its host is the domain or ends with ".domain".
SITES = build_sites()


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
    if app_name.lower() in WINDOWS_APPS:
        return WINDOWS_APPS[app_name.lower()]
    for start, category in APP_PREFIXES:
        if app_name.startswith(start):
            return category
    return OTHER


def host_from_url(url: str | None) -> str | None:
    """Normalised host name from a web address, or None if there is no host."""
    if not url:
        return None
    text = url.strip().lower()
    if "://" in text:
        text = text.split("://", 1)[1]
    host = text.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0].split(":", 1)[0]
    if host.startswith("www."):
        host = host[4:]
    return host or None


def site_category(url: str | None) -> str | None:
    """Category of a web address, or None if there is no address.

    Only the host name is looked at. Nothing from the address is kept.
    """
    host = host_from_url(url)
    if host is None:
        return None
    parts = host.split(".")
    for i in range(len(parts) - 1):  # most specific first: docs.google.com, then google.com
        domain = ".".join(parts[i:])
        if domain in SITES:
            return SITES[domain]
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
