"""Tłumaczenie przez darmowe API DeepL. Zachowuje formatowanie i nazwy z gry."""

from __future__ import annotations

import html
import logging
import re

import aiohttp

log = logging.getLogger(__name__)

# Adres tylko dla darmowych kluczy, więc klucz płatny nie zadziała i nie naliczy kosztów.
API_URL = "https://api-free.deepl.com/v2/translate"
TARGETS = {"pl": "PL", "en": "EN-GB"}
BATCH = 50
GAME_TERMS = (
    "More Than Gems|Wheel of Fortune|Mightiest Governor|Lohar's Trial|Karuak Ceremony|"
    "Season of Conquest|Low Spender|Superior Tools|Sun Tzu|Joan of Arc|Gaius Marius|"
    "Yi Seong-Gye|Rise of Kingdoms|KvK|VIP|F2P|UTC|R[1-5]|T[1-5]|BZW"
)
PROTECTED = re.compile(
    rf"https?://\S+|<[^<>\s]+>|`[^`]+`|\b[IVX]+\.(?=\s|\*|$)|\b(?:{GAME_TERMS})\b"
)


class TranslationError(RuntimeError):
    """Powód zrozumiały dla osoby używającej komendy."""


def mark(line: str) -> str:
    """Zamienia Markdown na znaczniki, a fragmenty chronione zamyka w <x>."""
    parts, position = [], 0
    for match in PROTECTED.finditer(line):
        parts.append(html.escape(line[position : match.start()], quote=False))
        parts.append(f"<x>{html.escape(match.group(), quote=False)}</x>")
        position = match.end()
    parts.append(html.escape(line[position:], quote=False))
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", "".join(parts))


def restore(line: str) -> str:
    line = re.sub(r"</?x>", "", line)
    return html.unescape(re.sub(r"</?b>", "**", line))


class Translator:
    def __init__(self, key: str) -> None:
        self._key = key

    async def translate(self, title: str, text: str, target: str) -> tuple[str, str]:
        """Tłumaczy tytuł i każdy wiersz osobno, dzięki czemu układ zostaje taki sam."""
        source = "en" if target == "pl" else "pl"
        lines = [title, *text.split("\n")]
        chosen, fenced = [], False
        for number, line in enumerate(lines):
            if number and line.lstrip().startswith("```"):
                fenced = not fenced
            elif not fenced and re.search(r"[^\W\d_]", PROTECTED.sub("", line)):
                chosen.append(number)
        for start in range(0, len(chosen), BATCH):
            batch = chosen[start : start + BATCH]
            results = await self._request([mark(lines[i]) for i in batch], source, target, title)
            if len(results) != len(batch):
                raise TranslationError("DeepL zwrócił niepełną odpowiedź.")
            for number, result in zip(batch, results, strict=True):
                lines[number] = restore(result)
        return lines[0], "\n".join(lines[1:])

    async def _request(
        self, texts: list[str], source: str, target: str, context: str
    ) -> list[str]:
        if not self._key:
            raise TranslationError("Brak klucza DeepL w pliku .env (DEEPL_API_KEY).")
        body = {
            "text": texts,
            "source_lang": source.upper(),
            "target_lang": TARGETS[target],
            "context": context,
            "tag_handling": "xml",
            "ignore_tags": ["x"],
            "preserve_formatting": True,
        }
        try:
            async with (
                aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as session,
                session.post(
                    API_URL, json=body, headers={"Authorization": f"DeepL-Auth-Key {self._key}"}
                ) as response,
            ):
                if response.status == 403:
                    raise TranslationError("DeepL odrzucił klucz. Potrzebny jest klucz API Free.")
                if response.status == 456:
                    raise TranslationError("Miesięczny limit DeepL jest wyczerpany.")
                if response.status != 200:
                    log.warning("DeepL odpowiedział kodem %s", response.status)
                    raise TranslationError("DeepL chwilowo nie odpowiada.")
                data = await response.json()
        except (aiohttp.ClientError, TimeoutError) as error:
            log.warning("Brak połączenia z DeepL: %s", type(error).__name__)
            raise TranslationError("Brak połączenia z DeepL.") from None
        return [item["text"] for item in data["translations"]]
