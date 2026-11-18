"""Shared Chinese word-frequency extraction for the daily report and panel."""

from __future__ import annotations

import re
import warnings
from collections import Counter
from collections.abc import Iterable
from functools import lru_cache
from typing import Any

try:
    with warnings.catch_warnings():
        # jieba.posseg uses invalid escape sequences in its own regexes;
        # Python 3.12 warns about them at import time.
        warnings.simplefilter("ignore", SyntaxWarning)
        import jieba.posseg as pseg
except ImportError:  # pragma: no cover - optional word segmenter
    pseg = None

STOPWORDS = {
    # Pronouns, particles and generic connectors.
    "这个", "那个", "什么", "怎么", "就是", "还是", "然后", "因为", "所以",
    "但是", "如果", "已经", "可以", "没有", "不是", "我们", "你们", "他们",
    "她们", "它们", "自己", "大家", "别人", "咱们", "现在", "今天", "昨天",
    "明天", "早上", "中午", "晚上", "刚才", "真的", "感觉", "一个", "一下",
    "一点", "一些", "有点", "可能", "应该", "知道", "觉得", "时候", "东西",
    "事情", "时间", "这里", "那里", "哪里", "这样", "那样", "这么", "那么",
    "这种", "那种", "这些", "那些", "一样", "不会", "还有", "只是",
    "而且", "其实", "不过", "或者", "虽然", "于是", "以及", "为什么",
    "是不是", "有没有", "能不能", "怎么样", "怎么办", "有人", "这是",
    "要是", "第一次", "一份", "三点", "一次", "每次", "这次", "那次",
    "这时", "那时", "有时候", "有些", "有的", "没什么", "开始", "结束",
    "继续", "进行", "认为", "希望", "需要", "出来", "出去", "进来",
    "进去", "回来", "回去", "过来", "过去", "起来", "下来", "下去",
    "上来", "上去",
    # Laughter and interjections (the repeated-character rule catches the rest).
    "哈哈", "哈哈哈", "哈哈哈哈", "嘿嘿", "嘻嘻", "呵呵", "呜呜", "啊啊",
    "哦哦", "嗯嗯", "hhh", "hhhh", "233", "2333", "23333", "wwww", "emmm",
    "emm", "lol",
    # OneBot placeholders and bot-specific text.
    "图片", "表情", "表情包", "动画表情", "语音", "视频", "文件", "消息",
    "附件", "链接", "网址", "空艾特", "空引用", "戳了戳", "昵称",
    # English function words that survive segmentation.
    "the", "and", "for", "you", "your", "are", "but", "not", "with", "have",
    "this", "that", "these", "those", "from", "they", "them", "their", "will",
    "would", "could", "should", "what", "when", "where", "which", "who", "why",
    "how", "just", "like", "about", "there", "then", "than", "all", "can",
    "get", "got", "was", "were", "has", "had", "its", "too", "very", "much",
    "some", "any", "our", "out", "one", "two", "new", "now", "see", "use",
    "used", "using", "also", "into", "only", "more", "most", "other", "such",
    "even", "still", "here", "yes", "ok", "okay", "http", "https", "www", "com",
}
# A word made of one repeated syllable ("啊啊啊", "hhhh") carries no topic.
_FILLER_CHARS = set("啊哦嗯呀哈嘿嘻呵呜哇诶唉嗷呃额")
WORD_RE = re.compile(r"[一-鿿]{2,6}|[A-Za-z]{2,}")

# Keep topic-bearing parts of speech only: nouns, verbs, adjectives, idioms,
# abbreviations, set phrases and English. Pronouns (r), particles (u/c/p/d),
# numerals/measure words (m/q), interjections (e/o) and punctuation (w/x) are
# dropped. This is the standard jieba/wordcloud recipe and removes "有人".
_ALLOWED_POS = frozenset({
    "n", "nr", "ns", "nt", "nz", "nrfg", "nrt",
    "v", "vi", "vn", "a", "an", "i", "j", "l", "eng",
})
# Two-letter English words are usually noise ("cn", "vd") unless they are
# established technical terms.
_SHORT_ENGLISH_OK = frozenset({
    "ai", "ar", "vr", "ui", "ux", "ip", "pc", "qq", "os", "js", "ts", "py",
    "go", "3d", "4k", "5g", "8k", "ml", "llm", "api", "gpu", "cpu", "vps",
    "ssh", "vpn", "dns", "cdn", "url",
})


@lru_cache(maxsize=4096)
def _tagged_words(text: str) -> tuple[tuple[str, str], ...]:
    """Jieba words + POS flags; empty flags when jieba is unavailable."""
    if pseg is not None:
        return tuple((pair.word, pair.flag) for pair in pseg.cut(text))
    return tuple((word, "") for word in WORD_RE.findall(text))


def _is_noise(token: str) -> bool:
    if len(set(token)) == 1:
        if token[0] in _FILLER_CHARS:
            return True
        if token.isascii() and token.isalpha():
            return True
    return False


def top_words(
    texts: list[str],
    limit: int = 60,
    *,
    exclude: Iterable[str] = (),
    min_count: int | None = None,
) -> list[dict[str, Any]]:
    """Most frequent CJK/latin topics across chat messages.

    Best-practice word-cloud extraction: POS filtering via jieba (nouns,
    verbs, adjectives, idioms and English), stopword removal, member-name
    exclusion, and document frequency as the weight. ``count`` is how many
    messages mention the word, so one person spamming it only counts once.

    ``min_count`` defaults to 2 once the sample reaches 20 messages, which
    drops one-off typos from the cloud; small samples keep singletons.
    """
    excluded = {
        " ".join(str(name or "").split()).strip().casefold()
        for name in exclude
        if str(name or "").strip()
    }
    counts: Counter[str] = Counter()
    for text in texts:
        if not text or text.startswith("/"):
            continue
        seen: set[str] = set()
        for raw, flag in _tagged_words(text):
            token = str(raw).strip().lower()
            if len(token) < 2 or len(token) > 12:
                continue
            if flag and flag not in _ALLOWED_POS:
                continue
            if token in STOPWORDS or token.isdigit():
                continue
            if token in excluded or _is_noise(token):
                continue
            if flag == "eng" and len(token) <= 2 and token not in _SHORT_ENGLISH_OK:
                continue
            if flag == "v" and len(token) == 2 and token[0] == token[1]:
                continue
            if token.startswith(("http://", "https://", "www.")):
                continue
            if re.fullmatch(r"[^\w一-鿿]+", token):
                continue
            if token in seen:
                continue
            seen.add(token)
            counts[token] += 1
    threshold = (
        max(1, int(min_count))
        if min_count is not None
        else (2 if len(texts) >= 20 else 1)
    )
    words = [
        {"text": token, "count": count}
        for token, count in counts.most_common()
        if count >= threshold
    ]
    return words[: max(1, int(limit))]


def split_text(text: str, limit: int) -> list[str]:
    """Split a message into chunks no longer than ``limit`` characters.

    Prefers breaking after Chinese/ASCII sentence punctuation or a space so a
    chunk rarely cuts mid-sentence; falls back to a hard cut near the limit.
    """
    text = text.strip()
    if limit <= 0 or len(text) <= limit:
        return [text] if text else []
    chunks: list[str] = []
    while text:
        if len(text) <= limit:
            chunks.append(text)
            break
        window = text[:limit]
        cut = -1
        for sep in ("\n", "。", "！", "？", "；", ".", "!", "?", ";", " "):
            cut = max(cut, window.rfind(sep))
        if cut < limit // 2:
            cut = limit
        else:
            cut += 1
        chunk = text[:cut].strip()
        if chunk:
            chunks.append(chunk)
        text = text[cut:].strip()
    return chunks


_FENCE_RE = re.compile(
    r"^[ \t]*(`{3,}|~{3,})[^\n]*\n(.*?)^[ \t]*\1[ \t]*$",
    re.MULTILINE | re.DOTALL,
)
_SINGLE_LINE_FENCE_RE = re.compile(r"(`{3,}|~{3,})([^\n]*?)\1")
_STRAY_FENCE_RE = re.compile(
    r"^[ \t]*(?:`{3,}|~{3,})[A-Za-z0-9_+.-]*[ \t]*$", re.MULTILINE
)
_INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
_LINK_RE = re.compile(
    r"!?\[([^\]\n]*)\]\(\s*(<[^>\n]+>|[^)\s]+)(?:\s+['\"][^'\"]*['\"])?\s*\)"
)
_AUTOLINK_RE = re.compile(r"<((?:https?://|mailto:)[^>\s]+)>", re.IGNORECASE)
_URL_RE = re.compile(r"https?://[^\s<>()（）]+", re.IGNORECASE)
_TABLE_SEPARATOR_RE = re.compile(
    r"^\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*$"
)
_HEADING_RE = re.compile(r"^[ \t]{0,3}#{1,6}(?:[ \t]+|$)")
_BLOCKQUOTE_RE = re.compile(r"^[ \t]{0,3}(?:>[ \t]+)+")
_HORIZONTAL_RULE_RE = re.compile(
    r"^\s{0,3}(?:(?:\*\s*){3,}|(?:-\s*){3,}|(?:_\s*){3,})$"
)
_TASK_ITEM_RE = re.compile(r"^[ \t]*[-+*][ \t]+\[([ xX])\][ \t]+")
_BULLET_RE = re.compile(r"^[ \t]*[-+*][ \t]+")
_INLINE_MARKUP = (
    (re.compile(
        r"(?<![A-Za-z0-9*])\*\*\*(?=\S)(.+?)(?<=\S)\*\*\*(?![A-Za-z0-9*])"
    ), r"\1"),
    (re.compile(
        r"(?<![A-Za-z0-9*])\*\*(?=\S)(.+?)(?<=\S)\*\*(?![A-Za-z0-9*])"
    ), r"\1"),
    (re.compile(r"(?<!~)~~(?=\S)(.+?)(?<=\S)~~(?!~)"), r"\1"),
    (re.compile(
        r"(?<![A-Za-z0-9*])\*(?=\S)(.+?)(?<=\S)\*(?![A-Za-z0-9*])"
    ), r"\1"),
)


def qq_plain_text(text: str) -> str:
    """Convert common Markdown markup to readable QQ plain text.

    QQ does not render Markdown. Code is kept verbatim inside placeholders so
    formatting characters in code are not mistaken for emphasis. The
    conversion is intentionally conservative: it removes presentation markup,
    not the author's words or URLs.
    """
    if not text:
        return ""

    text = text.replace("\r\n", "\n").replace("\r", "\n")
    protected: list[str] = []

    def protect(value: str) -> str:
        protected.append(value)
        return f"\ue000{len(protected) - 1}\ue001"

    text = _FENCE_RE.sub(lambda match: protect(match.group(2).strip("\n")), text)
    text = _SINGLE_LINE_FENCE_RE.sub(
        lambda match: protect(match.group(2).strip()), text
    )
    text = _STRAY_FENCE_RE.sub("", text)
    text = _INLINE_CODE_RE.sub(lambda match: protect(match.group(1)), text)
    text = _LINK_RE.sub(_replace_link, text)
    text = _AUTOLINK_RE.sub(r"\1", text)
    text = _URL_RE.sub(lambda match: protect(match.group(0)), text)
    text = _format_tables(text)

    lines: list[str] = []
    for line in text.split("\n"):
        line = _HEADING_RE.sub("", line)
        line = _BLOCKQUOTE_RE.sub("", line)
        if _HORIZONTAL_RULE_RE.fullmatch(line):
            continue
        task = _TASK_ITEM_RE.match(line)
        if task is not None:
            marker = "☑" if task.group(1).lower() == "x" else "☐"
            line = marker + " " + line[task.end():]
        elif _BULLET_RE.match(line):
            line = _BULLET_RE.sub("• ", line, count=1)
        lines.append(line.rstrip())

    text = "\n".join(lines)
    for pattern, replacement in _INLINE_MARKUP:
        text = pattern.sub(replacement, text)

    collapsed: list[str] = []
    for line in text.split("\n"):
        if not line.strip():
            if collapsed and collapsed[-1]:
                collapsed.append("")
            continue
        collapsed.append(line)
    text = "\n".join(collapsed).strip()

    for index, value in enumerate(protected):
        text = text.replace(f"\ue000{index}\ue001", value)
    return text.strip()


def _replace_link(match: re.Match[str]) -> str:
    label = match.group(1).strip()
    url = match.group(2).strip()
    if url.startswith("<") and url.endswith(">"):
        url = url[1:-1].strip()
    return f"{label}（{url}）" if label and label != url else url


def _format_tables(text: str) -> str:
    """Render simple Markdown tables as aligned plain-text rows."""
    rows = text.split("\n")
    output: list[str] = []
    index = 0
    while index < len(rows):
        row = rows[index]
        if (
            index + 1 < len(rows)
            and "|" in row
            and _TABLE_SEPARATOR_RE.fullmatch(rows[index + 1])
        ):
            output.append(_table_cells(row))
            index += 2
            while index < len(rows) and "|" in rows[index] and rows[index].strip():
                output.append(_table_cells(rows[index]))
                index += 1
            continue
        output.append(row)
        index += 1
    return "\n".join(output)


def _table_cells(row: str) -> str:
    cells = (cell.strip() for cell in row.strip().strip("|").split("|"))
    return "  ".join(cell for cell in cells if cell)
