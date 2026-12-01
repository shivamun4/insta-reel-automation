"""Fetch live Indian trending topics from Google News India (Hindi) & Google Trends India."""

import re
import urllib.request
import xml.etree.ElementTree as ET


GOOGLE_NEWS_HI_RSS = "https://news.google.com/rss?hl=hi&gl=IN&ceid=IN:hi"
GOOGLE_TRENDS_IN_RSS = "https://trends.google.com/trending/rss?geo=IN"

FALLBACK_INDIAN_TOPICS = [
    {
        "topic": "ISRO का नया मिशन और भारत की स्पेस छलांग",
        "niche": "india_trending",
        "summary": "भारत के अंतरिक्ष कार्यक्रम और ISRO के आने वाले बड़े मिशनों की बड़ी चर्चा।",
        "source": "Evergreen India",
    },
    {
        "topic": "UPI ने तोड़ा वर्ल्ड रिकॉर्ड: डिजिटल इंडिया की नई रफ्तार",
        "niche": "india_trending",
        "summary": "भारत का UPI सिस्टम दुनिया के सबसे तेज डिजिटल पेमेंट नेटवर्क में नंबर 1 बन चुका है।",
        "source": "Evergreen India",
    },
    {
        "topic": "भारत में AI और टेक जॉब्स का नया दौर",
        "niche": "india_trending",
        "summary": "तेजी से बदलते टेक सेक्टर में भारतीय युवाओं के लिए नए AI स्किल्स की मांग।",
        "source": "Evergreen India",
    },
    {
        "topic": "भारतीय रेलवे की वंदे भारत और बुलेट ट्रेन अपडेट",
        "niche": "india_trending",
        "summary": "हाई-स्पीड रेल नेटवर्क से भारत के बड़े शहरों का सफर और भी तेज होने वाला है।",
        "source": "Evergreen India",
    },
]


def _clean_headline(raw: str) -> str:
    # Strip trailing " - SourceName" added by Google News RSS
    text = re.sub(r"\s+-\s+[^-]+$", "", (raw or "").strip())
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _has_devanagari(text: str) -> bool:
    return any("\u0900" <= ch <= "\u097f" for ch in text)


def fetch_indian_trending_topics(limit: int = 8) -> list[dict]:
    """Return a list of live Indian trending topic dicts (Hindi preferred)."""
    results: list[dict] = []
    seen: set[str] = set()

    # 1. Google News India (Hindi) - crisp, readable Hindi trending headlines
    try:
        req = urllib.request.Request(
            GOOGLE_NEWS_HI_RSS,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            xml_bytes = resp.read()
        root = ET.fromstring(xml_bytes)
        for item in root.findall(".//item"):
            raw_title = item.findtext("title") or ""
            source_el = item.find("source")
            source = source_el.text.strip() if source_el is not None and source_el.text else "Google News India"
            headline = _clean_headline(raw_title)
            if not headline or len(headline) < 12:
                continue
            key = headline.lower()
            if key in seen:
                continue
            seen.add(key)
            results.append(
                {
                    "topic": headline,
                    "niche": "india_trending",
                    "summary": headline,
                    "source": source,
                }
            )
            if len(results) >= limit:
                return results
    except Exception:
        pass

    # 2. Google Trends India RSS (Latin/Hindi topics with news snippets)
    try:
        req = urllib.request.Request(
            GOOGLE_TRENDS_IN_RSS,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            xml_bytes = resp.read()
        root = ET.fromstring(xml_bytes)
        for item in root.findall(".//item"):
            title = (item.findtext("title") or "").strip()
            # Keep Latin or Devanagari topics cleanly
            if not title or not (title.isascii() or _has_devanagari(title)):
                continue
            news_title = ""
            for child in item:
                if child.tag.endswith("news_item"):
                    for sub in child:
                        if sub.tag.endswith("news_item_title") and sub.text:
                            nt = sub.text.strip()
                            if nt.isascii() or _has_devanagari(nt):
                                news_title = nt
                                break
                    if news_title:
                        break
            key = title.lower()
            if key in seen:
                continue
            seen.add(key)
            results.append(
                {
                    "topic": title,
                    "niche": "india_trending",
                    "summary": news_title or title,
                    "source": "Google Trends IN",
                }
            )
            if len(results) >= limit:
                return results
    except Exception:
        pass

    if not results:
        return FALLBACK_INDIAN_TOPICS[:limit]
    return results
