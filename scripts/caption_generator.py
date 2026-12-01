"""Script, caption, and hashtag generator for Instagram Reels."""

import json
import os
import re
import urllib.request
import urllib.error


NICHE_HASHTAGS = {
    "india_trending": [
        "#india", "#trendingindia", "#hindireels", "#viralindia", "#bharat",
        "#reelsindia", "#indianews", "#hindi", "#hindinews", "#instaindia",
        "#dailynews", "#trendingnow", "#exploreindia", "#reelsinstagram", "#viralreels",
    ],
    "science": [
        "#sciencefacts", "#spacefacts", "#mindblown", "#didyouknow",
        "#physics", "#cosmos", "#science", "#curiosity", "#learning",
        "#factsdaily", "#astrophysics", "#reelsinstagram", "#viralreels",
    ],
    "tech": [
        "#tech", "#aitools", "#productivityhacks", "#artificialintelligence",
        "#automation", "#techfacts", "#coding", "#futuretech", "#smartwork",
        "#techreels", "#reelsinstagram", "#digitaltips", "#learnai",
    ],
    "productivity": [
        "#productivity", "#habits", "#selfimprovement", "#focus",
        "#timemanagement", "#mindset", "#dailyhabits", "#growthmindset",
        "#successhabits", "#lifehacks", "#reelsinstagram", "#motivation",
    ],
    "finance": [
        "#personalfinance", "#moneytips", "#investing", "#wealthbuilding",
        "#financialfreedom", "#smartmoney", "#financialliteracy", "#savingtips",
        "#reelsinstagram", "#moneyhabits", "#entrepreneur",
    ],
    "facts": [
        "#didyouknow", "#amazingfacts", "#mindblowingfacts", "#dailyfacts",
        "#funfacts", "#knowledge", "#learnsomethingnew", "#reelsviral",
        "#interestingfacts", "#factsoftheday", "#reelsinstagram",
    ],
    "general": [
        "#reels", "#reelsinstagram", "#instareels", "#viralreels",
        "#didyouknow", "#learnontiktok", "#dailyinspiration", "#knowledge",
        "#explorepage", "#trending", "#contentcreator",
    ],
}


def _extract_json_block(text: str) -> dict | None:
    match = re.search(r"\{[\s\S]*\}", text)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return None


def _call_gemini(prompt: str, api_key: str, model: str) -> dict | None:
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}"
        f":generateContent?key={api_key}"
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.7, "responseMimeType": "application/json"},
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        text = body["candidates"][0]["content"]["parts"][0]["text"]
        return _extract_json_block(text)
    except Exception:
        return None


def _call_openai(prompt: str, api_key: str, model: str) -> dict | None:
    url = "https://api.openai.com/v1/chat/completions"
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": "Return valid JSON only."},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.7,
        "response_format": {"type": "json_object"},
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        text = body["choices"][0]["message"]["content"]
        return _extract_json_block(text)
    except Exception:
        return None


def _build_llm_prompt(topic: str, niche: str, language: str, cta: str) -> str:
    lang_label = "Hindi (Devanagari script)" if language.startswith("hi") else "English"
    return f"""Create a high-retention 20-second Instagram Reel script in {lang_label} for:
Topic: {topic}
Niche: {niche}

Return ONLY JSON matching this exact schema:
{{
  "hook_title": "SHORT 2-5 WORD TITLE",
  "badge": "{niche.upper()} // REEL",
  "beats": [
    {{
      "spoken": "Short natural spoken sentence (8-14 words).",
      "display": "Punchy on-screen caption (5-10 words)",
      "highlight": "1-3 exact words from display to highlight",
      "scene_label": "01 / HOOK"
    }}
  ],
  "caption": "2-3 short engaging lines with a question CTA (no hashtags inside caption).",
  "hashtags": ["#tag1", "#tag2"]
}}

Rules:
- Exactly 5 to 6 beats.
- First beat must be an attention-grabbing hook.
- Final beat should include a quick CTA like "{cta}".
- Keep each beat's 'display' under 55 characters and 'highlight' an exact substring of 'display'.
- Include 12 relevant hashtags in 'hashtags'.
"""


STOPWORDS = {
    "about", "after", "before", "being", "between", "could", "every", "first",
    "from", "have", "here", "into", "just", "like", "make", "more", "most",
    "much", "must", "only", "other", "over", "same", "should", "some", "such",
    "than", "that", "their", "them", "then", "there", "these", "they", "this",
    "those", "three", "through", "very", "what", "when", "where", "which",
    "while", "will", "with", "would", "your",
}


def _fallback_script(
    topic: str,
    niche: str,
    language: str,
    cta: str,
    summary: str = "",
) -> dict:
    """Deterministic zero-API structured script generator for any topic."""
    clean_topic = topic.strip().rstrip(".!?")
    words = re.findall(r"[A-Za-z0-9]+", clean_topic)
    topic_tags = [
        f"#{w.lower()}" for w in words if len(w) > 3 and w.lower() not in STOPWORDS
    ][:4]
    niche_tags = NICHE_HASHTAGS.get(niche.lower(), NICHE_HASHTAGS["india_trending"])

    all_tags = []
    for t in topic_tags + niche_tags:
        if t not in all_tags:
            all_tags.append(t)
    all_tags = all_tags[:15]

    if language.startswith("hi"):
        short_title = clean_topic if len(clean_topic) <= 34 else " ".join(clean_topic.split()[:5])
        detail_line = (summary or clean_topic).strip()
        if len(detail_line) > 88:
            detail_line = " ".join(detail_line.split()[:12]) + "..."
        beats = [
            {
                "spoken": f"आज पूरे भारत में एक बड़ी खबर ट्रेंड कर रही है — {clean_topic}।",
                "display": f"भारत में ट्रेंडिंग: {short_title}",
                "highlight": "ट्रेंडिंग",
                "scene_label": "01 // TRENDING NOW",
            },
            {
                "spoken": "इस मुद्दे को लेकर सोशल मीडिया और खबरों में लगातार चर्चा तेज हो रही है।",
                "display": detail_line if len(detail_line) <= 58 else short_title,
                "highlight": "चर्चा",
                "scene_label": "02 // KEY UPDATE",
            },
            {
                "spoken": "लोगों की नजर इस बात पर टिकी है कि इसका आम लोगों और देश पर क्या असर पड़ेगा।",
                "display": "इसका बड़ा असर क्या हो सकता है?",
                "highlight": "बड़ा असर",
                "scene_label": "03 // IMPACT",
            },
            {
                "spoken": "इस मामले में आने वाले अपडेट्स बेहद अहम साबित होने वाले हैं।",
                "display": "हर नए अपडेट पर नजर रखें!",
                "highlight": "नए अपडेट",
                "scene_label": "04 // WATCH",
            },
            {
                "spoken": cta,
                "display": "सेव करें और फॉलो करें!",
                "highlight": "सेव करें",
                "scene_label": "05 // CTA",
            },
        ]
        caption = (
            f"🇮🇳 ट्रेंडिंग अपडेट: {clean_topic}\n\n"
            "इस पर आपकी क्या राय है? कमेंट में जरूर बताएं! 👇"
        )
        hook_title = short_title
        badge = "INDIA TRENDING // HINDI"
    else:
        short_hook = clean_topic if len(clean_topic) <= 36 else " ".join(clean_topic.split()[:5])
        beats = [
            {
                "spoken": f"Wait—most people completely miss the truth about {clean_topic}.",
                "display": f"Most people miss this about {short_hook}",
                "highlight": "miss this",
                "scene_label": "01 // HOOK",
            },
            {
                "spoken": "Here is the key detail that changes how everything works.",
                "display": "One detail changes everything",
                "highlight": "changes everything",
                "scene_label": "02 // REVEAL",
            },
            {
                "spoken": "When you break it down step by step, the pattern becomes crystal clear.",
                "display": "Break it down: the pattern is clear",
                "highlight": "pattern is clear",
                "scene_label": "03 // BREAKDOWN",
            },
            {
                "spoken": "Instead of guessing, start with one small repeatable move today.",
                "display": "Start with one repeatable move today",
                "highlight": "repeatable move",
                "scene_label": "04 // TAKEAWAY",
            },
            {
                "spoken": cta,
                "display": cta,
                "highlight": "Save this Reel",
                "scene_label": "05 // CTA",
            },
        ]
        caption = (
            f"{clean_topic} — saved for the next time you need a quick reminder.\n\n"
            "What do you think? Drop your thoughts in the comments!"
        )
        hook_title = clean_topic[:32].upper()
        badge = f"{niche.upper()} // INSIGHT"

    return {
        "hook_title": hook_title,
        "badge": badge,
        "beats": beats,
        "caption": caption,
        "hashtags": all_tags,
    }


def generate_reel_script(
    topic: str,
    niche: str = "india_trending",
    language: str = "hi",
    config: dict | None = None,
    summary: str = "",
) -> dict:
    """Generate structured Reel beats, caption, and hashtags for a topic."""
    cfg = config or {}
    llm_cfg = cfg.get("llm", {})
    cta = cfg.get("instagram", {}).get("default_cta", "ऐसे ही और ट्रेंडिंग रील्स के लिए सेव और फॉलो करें!")
    max_tags = int(cfg.get("instagram", {}).get("max_hashtags", 15))

    prompt = _build_llm_prompt(topic, niche, language, cta)

    gemini_env = llm_cfg.get("gemini_api_key_env", "GEMINI_API_KEY")
    openai_env = llm_cfg.get("openai_api_key_env", "OPENAI_API_KEY")

    result = None
    gemini_key = os.environ.get(gemini_env, "").strip()
    openai_key = os.environ.get(openai_env, "").strip()

    if gemini_key:
        result = _call_gemini(prompt, gemini_key, llm_cfg.get("gemini_model", "gemini-2.5-flash"))
    if result is None and openai_key:
        result = _call_openai(prompt, openai_key, llm_cfg.get("openai_model", "gpt-4o-mini"))

    if not result or not isinstance(result.get("beats"), list) or len(result["beats"]) == 0:
        result = _fallback_script(topic, niche, language, cta, summary=summary)

    hashtags = [
        h if h.startswith("#") else f"#{h}"
        for h in result.get("hashtags", [])
        if str(h).strip()
    ][:max_tags]
    result["hashtags"] = hashtags

    full_caption = result.get("caption", "").strip()
    if hashtags:
        full_caption = f"{full_caption}\n\n{' '.join(hashtags)}"
    result["full_caption"] = full_caption
    return result
