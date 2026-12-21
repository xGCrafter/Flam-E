"""Tests for the category lists in focus/categories.py."""

from focus import categories


def test_every_site_is_in_one_list_only_and_looks_like_a_host() -> None:
    listed = [d for text in categories.SITE_LISTS.values() for d in text.split() if "/" not in d and "." in d]
    assert len(listed) == len(set(listed))
    assert len(categories.SITES) == len(set(listed))
    assert len(categories.SITES) > 800
    assert set(categories.SITES.values()) <= {
        "work", "chat", "social", "video", "music", "email", "meeting", "learning", "reference",
        "ai", "news", "shopping", "finance", "games",
    }


def test_the_most_specific_host_wins() -> None:
    assert categories.site_category("https://music.youtube.com/watch") == "music"
    assert categories.site_category("https://www.youtube.com/watch") == "video"
    assert categories.site_category("https://docs.google.com/document/d/1") == "work"
    assert categories.site_category("https://math.stackexchange.com/q/1") == "reference"
    assert categories.site_category("https://timesofindia.indiatimes.com/x") == "news"
    assert categories.site_category("https://leetcode.com/problems/two-sum") == "learning"
    assert categories.site_category("https://chatgpt.com/c/1") == "ai"
    assert categories.site_category("https://www.amazon.in/dp/B0") == "shopping"
    assert categories.site_category("http://localhost:3000/dashboard") == "web"


def test_titles_on_windows_pick_the_new_words() -> None:
    assert categories.category_from_title("Two Sum - LeetCode - Google Chrome") == "learning"
    assert categories.category_from_title("Photosynthesis - Wikipedia - Microsoft Edge") == "reference"
    assert categories.category_from_title("lofi beats - YouTube Music") == "music"
    assert categories.category_from_title("Lofi beats - YouTube") == "video"
    assert categories.category_from_title("Convolutional CNN results") == "web"
    assert categories.category_from_title("Weekly plan") == "web"


def test_apps_include_families_and_new_words() -> None:
    assert categories.app_category("Spotify") == "music"
    assert categories.app_category("Adobe Photoshop 2025") == "work"
    assert categories.app_category("steam.exe") == "games"
    assert categories.app_category("SomethingNew") == "other"
