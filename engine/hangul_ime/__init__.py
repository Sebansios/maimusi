"""
hangul_ime — 한글 IME 공통 로직.

입력기는 엔진 서비스(ime_service, Windows는 pipe_service)만 띄운다. 서비스는 Kiwi, Pint,
한국 음력 라이브러리와 공개 Unicode/한자 데이터를 쓴다.

아래 이름은 참조 구현이다. 처음 쓸 때 해당 모듈을 불러오므로, 서비스를 시작할 때
쓰지 않는 모듈까지 읽지 않는다.
  jamo      : 음절 조합/분해, 자모 테이블
  automata  : 두벌식 입력 오토마타(자모 -> 음절)
  model     : 띄어쓰기 통계 모델(경계 n-gram) 컨테이너/피처
  spacing   : 자동 띄어쓰기 엔진(Spacer 인터페이스 + Viterbi 디코더)
  correct   : 선택적 맞춤법/오타 교정
  engine    : 변환 키 오케스트레이터
"""
from importlib import import_module as _import_module

from ._version import PRODUCT_VERSION as __version__, ENGINE_VERSION as __engine_version__

_EXPORTS = {
    "automata": ("Hangul2Automaton", "compose_keystrokes"),
    "model": ("SpacingModel",),
    "spacing": ("Spacer", "NgramViterbiSpacer", "MorphViterbiSpacer", "viterbi_decode"),
    "correct": ("Corrector", "NoopCorrector", "DictionaryCorrector"),
    "engine": ("ImeEngine",),
    "word_transform": (
        "ConversionCandidate", "WordSpan", "WordConverter", "EmojiRecord", "EmojiRegistry",
        "EmojiConverter", "HanjaConverter", "UnitDefinition", "UnitConverter", "Era", "DEFAULT_ERAS",
        "DateConverter", "JamoUnicodeConverter", "load_eras", "WordTransformer",
        "default_word_transformer", "WordTransformSession",
    ),
    "settings": (
        "SETTINGS_FORMAT_VERSION", "WIDTH_MODES", "PUNCTUATION_PROFILES", "BRACKET_PROFILES",
        "InputBehaviorSettings", "TypographySettings", "SettingsStore", "settings_schema",
    ),
    "customization": (
        "ConversionRule", "CustomConversionConverter", "CustomConversionRegistry", "LearningStore",
    ),
}
_MODULE_OF = {name: module for module, names in _EXPORTS.items() for name in names}

__all__ = [*_MODULE_OF, "morphology"]


def __getattr__(name):
    if name == "morphology":
        return _import_module(".morphology", __name__)
    if name not in _MODULE_OF:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(_import_module("." + _MODULE_OF[name], __name__), name)
    globals()[name] = value
    return value


def __dir__():
    return sorted({*globals(), *__all__})
