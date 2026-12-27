import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from build_site import MAX_HEADS, is_article, main_first


def head(url, title="t"):
    return {"title": title, "url": url}


def test_videos_live_blogs_galleries_and_web_stories_are_not_articles():
    for url in ("https://www.thehindu.com/videos/shorts/watch-x/article71827476.ece",
                "https://timesofindia.indiatimes.com/home/videos/x/videoshow/136825445.cms",
                "https://scroll.in/video/1097713/eco-india",
                "https://www.thehindu.com/podcast/x/article71827489.ece",
                "https://timesofindia.indiatimes.com/india/x/liveblog/136812236.cms",
                "https://www.hindustantimes.com/india-news/sanjay-nishad-protest-live-updates-lucknow-101797486047817.html",
                "https://www.news18.com/india/asansol-mine-blast-live-updates-december-16-2026-liveblog-ws-l-10469032.html",
                "https://www.thehindu.com/news/national/parliament-winter-session-live-updates/article71857777.ece",
                "https://www.news18.com/photogallery/india/delhi-katra-expressway-ws-l-10471013.html",
                "https://news.abplive.com/photo-gallery/entertainment/x-1880587",
                "https://www.indiatoday.in/web-stories/x", "https://example.in/webstories/x", "https://example.in/live/x",
                "https://www.aljazeera.com/gallery/2026/12/15/photos-rescue-teams"):
        assert not is_article(url), url


def test_ordinary_articles_stay_articles_even_with_media_words_in_the_slug():
    for url in ("https://www.hindustantimes.com/india-news/haryana-mlas-raise-concerns-over-live-in-relationships-101797366152427.html",
                "https://www.hindustantimes.com/india-news/balaji-telefilms-firing-new-cctv-video-shows-shooters-101797413210474.html",
                "https://scroll.in/article/1097350/a-five-year-study-could-help-save-lives",
                "https://www.indiatoday.in/business/story/bima-sugam-goes-live-with-motor-insurance-3063076-2026-12-17"):
        assert is_article(url), url


def test_the_main_headline_is_the_most_typical_article():
    heads = [head("https://a.in/videos/1", "video"), head("https://a.in/india/2", "article"), head("https://a.in/india/3", "later")]
    assert [h["title"] for h in main_first(heads)] == ["article", "video", "later"]


def test_an_outlet_with_only_videos_keeps_its_most_typical_video_first():
    heads = [head("https://a.in/videos/1", "v1"), head("https://a.in/videos/2", "v2")]
    assert [h["title"] for h in main_first(heads)] == ["v1", "v2"]
    assert main_first([]) == []


def test_at_most_five_headlines_per_outlet_keeping_the_most_typical():
    heads = [head(f"https://a.in/videos/{i}", f"v{i}") for i in range(8)] + [head("https://a.in/india/9", "article")]
    assert MAX_HEADS == 5
    assert [h["title"] for h in main_first(heads)] == ["article", "v0", "v1", "v2", "v3"]
