"""Spacing by Kiwi alone, for builds without the spacing model, with bounded work."""
import re
from functools import lru_cache
from .spacing import Spacer
from .spacing_preferences import SpacingPreferences
from .spacing_policy import apply_policy
from .informal import register_informal_vocabulary
from .user_spacing import apply_user

_PROSE = re.compile(r"[가-힣A-Za-z0-9]+(?: [가-힣A-Za-z0-9]+)*")


def _restore_manual_spaces(source, result):
    boundaries, position = set(), 0
    for char in source:
        if char == " ":
            boundaries.add(position)
        else:
            position += 1
    position, chunks = 0, []
    for char in result:
        if char != " ":
            if position in boundaries and chunks and chunks[-1] != " ":
                chunks.append(" ")
            position += 1
        chunks.append(char)
    return "".join(chunks)


class KiwiSpacer(Spacer):
    def __init__(self):
        from kiwipiepy import Kiwi
        self.kiwi = Kiwi(num_workers=1, model_type="cong")
        register_informal_vocabulary(self.kiwi)
        # Kiwi builds its analyzer lazily. Pay this cost before accepting input,
        # not on the first user's Space. This is fixed public text, never a log.
        self.kiwi.tokenize("한글 입력 준비")

    def space(self, text, preferences=None, *, preserve_phrase=False):
        if len(text) > 4096:
            raise ValueError("한 번에 최대 4,096자까지 변환할 수 있습니다. 부분을 선택해 주세요.")
        preferences = (preferences or SpacingPreferences()).validate()
        if not preferences.enabled:
            return text
        # One contextual analysis per prose span, rather than per existing word.
        # Tabs, newlines, indentation and protected identifiers are opaque.
        # Latin must share context with Hangul: 오늘RTX5090 and ASMR영상
        # have real word boundaries that separate Hangul-only spans cannot see.
        def convert(match):
            source = match.group()
            compact = source.replace(" ", "")
            raw = compact if preferences.existing_spaces == "normalize" else source
            result = source if preserve_phrase else self.kiwi.space(raw)
            if result.replace(" ", "") != compact:
                return source
            if preferences.existing_spaces == "preserve":
                # Keep manually entered boundaries unless an explicit style
                # rule below owns them. No global result cache retains input.
                result = _restore_manual_spaces(source, result)
            result = apply_policy(result, preferences, self.kiwi.tokenize,
                                  lookup_morpheme=self.kiwi.morpheme)
            return result if result.replace(" ", "") == compact else source

        def unprotected(source):
            return apply_user(_PROSE.sub(convert, source), preferences)

        from .settings import _PROTECTED_TEXT
        chunks, last = [], 0
        for protected in _PROTECTED_TEXT.finditer(text):
            chunks.append(unprotected(text[last:protected.start()]))
            chunks.append(protected[0])
            last = protected.end()
        chunks.append(unprotected(text[last:]))
        return "".join(chunks)


@lru_cache(maxsize=1)
def default_spacer():
    return KiwiSpacer()
