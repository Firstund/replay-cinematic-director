"""Follow 카메라의 '말한 쪽'과 게임 enum `follow.view` 를 구분합니다.

ReplayModCinematics 1.1.4 `EntityFollowCamera` (Minecraft Java 1.21.1 Fabric,
2026-11-29 게임에서 확인, 플레이어 sune5 / 글링,
UUID 68f1d16f-498b-493a-9611-fb4e04d223b2):

    forward f = (-sin yaw, cos yaw)
    BACK = -f, FRONT = +f
    LEFT = (-fz, fx), RIGHT = (fz, -fx)

엔티티가 +Z(남쪽)를 보면 enum RIGHT 는 카메라를 +X(동쪽)에 둡니다.
그 위치는 캐릭터의 왼손(실제 왼쪽)입니다. Follow 는 몸통 yaw 기준입니다.

그래서 사람이 말하는 쪽과 JSON enum 은 반대입니다.

    오른쪽 / true right / "from the right" → follow.view LEFT
    왼쪽   / true left  / "from the left"  → follow.view RIGHT

JSON 에는 게임 enum 이름만 넣습니다 (LEFT/RIGHT/BACK/FRONT/BIRDS_EYE).
새 enum 이름을 만들지 않습니다.

- `--view RIGHT` (대소문자 무시, `left` 포함)는 게임 enum 을 그대로 씁니다.
  `--view RIGHT` = 실제 왼쪽, `--view LEFT` = 실제 오른쪽.
- `--side` 와, `--view` 에 넣은 한국어/서술 표현(오른쪽, from-the-right 등)은
  위의 말한-쪽 변환을 씁니다. `--side right` 와 `--side RIGHT` 모두
  캐릭터의 실제 오른쪽 → enum LEFT 입니다.
"""
from __future__ import annotations

import re
from typing import Any, Optional

from . import schema

# 말한 쪽(캐릭터의 손) → 게임 enum. 키는 normalize_phrase() 결과.
_CHARACTER_RIGHT = "LEFT"  # 실제 오른쪽
_CHARACTER_LEFT = "RIGHT"  # 실제 왼쪽

_SIDE_TO_ENUM = {
    "오른쪽": _CHARACTER_RIGHT,
    "우측": _CHARACTER_RIGHT,
    "오른": _CHARACTER_RIGHT,
    "오른편": _CHARACTER_RIGHT,
    "오른손": _CHARACTER_RIGHT,
    "오른쪽에서": _CHARACTER_RIGHT,
    "오른쪽으로": _CHARACTER_RIGHT,
    "실제오른쪽": _CHARACTER_RIGHT,
    "실제 오른쪽": _CHARACTER_RIGHT,
    "right": _CHARACTER_RIGHT,
    "true right": _CHARACTER_RIGHT,
    "from the right": _CHARACTER_RIGHT,
    "from right": _CHARACTER_RIGHT,
    "on the right": _CHARACTER_RIGHT,
    "right side": _CHARACTER_RIGHT,
    "character right": _CHARACTER_RIGHT,
    "characters right": _CHARACTER_RIGHT,
    "right of the character": _CHARACTER_RIGHT,
    "right of character": _CHARACTER_RIGHT,
    "true right of the character": _CHARACTER_RIGHT,
    "왼쪽": _CHARACTER_LEFT,
    "좌측": _CHARACTER_LEFT,
    "왼": _CHARACTER_LEFT,
    "왼편": _CHARACTER_LEFT,
    "왼손": _CHARACTER_LEFT,
    "왼쪽에서": _CHARACTER_LEFT,
    "왼쪽으로": _CHARACTER_LEFT,
    "실제왼쪽": _CHARACTER_LEFT,
    "실제 왼쪽": _CHARACTER_LEFT,
    "left": _CHARACTER_LEFT,
    "true left": _CHARACTER_LEFT,
    "from the left": _CHARACTER_LEFT,
    "from left": _CHARACTER_LEFT,
    "on the left": _CHARACTER_LEFT,
    "left side": _CHARACTER_LEFT,
    "character left": _CHARACTER_LEFT,
    "characters left": _CHARACTER_LEFT,
    "left of the character": _CHARACTER_LEFT,
    "left of character": _CHARACTER_LEFT,
    "true left of the character": _CHARACTER_LEFT,
}

# `--view` 가 그대로 통과시키는 짧은 단어. 이건 게임 enum 이름이다.
_RAW_WORDS_NOT_SPOKEN_ON_VIEW = {"right", "left", "오른", "왼"}

# 문장 안에서 쪽을 찾을 때 쓰는 표현. 긴 것부터 지워서 '오른쪽' 이 '오른쪽에서' 에 겹치지 않게 한다.
_RIGHT_PHRASES = (
    "실제 오른쪽", "실제오른쪽", "오른쪽에서", "오른쪽으로", "오른손", "오른편", "오른쪽", "우측",
    "true right of the character", "right of the character", "right of character",
    "character's right", "characters right", "character right",
    "from the right", "from-the-right", "on the right", "right side", "true right", "true-right",
)
_LEFT_PHRASES = (
    "실제 왼쪽", "실제왼쪽", "왼쪽에서", "왼쪽으로", "왼손", "왼편", "왼쪽", "좌측",
    "true left of the character", "left of the character", "left of character",
    "character's left", "characters left", "character left",
    "from the left", "from-the-left", "on the left", "left side", "true left", "true-left",
)
_BEHIND_PHRASES = ("뒤편", "뒤에서", "뒤쪽", "후방", "behind")

TEMPLATE_DIRECTION_NOTE = (
    "말한 오른쪽/실제 오른쪽/from the right 는 params.side 에 right 또는 오른쪽 을 넣습니다 "
    "(게임 enum LEFT = 캐릭터의 실제 오른쪽). "
    "말한 왼쪽/from the left 는 side=left 또는 왼쪽 (게임 enum RIGHT = 실제 왼쪽). "
    "params.view 는 게임 enum 이름을 그대로 넣습니다. --view RIGHT 와 view=RIGHT 는 변환되지 않으며 실제 왼쪽입니다. "
    "side 를 쓸 때 view 가 다른 enum 이면 오류이니, 쪽을 지정하면 view 키를 지우세요."
)

_VIEW_CAPTION = {
    "LEFT": "게임 enum LEFT = 캐릭터의 실제 오른쪽(오른손)",
    "RIGHT": "게임 enum RIGHT = 캐릭터의 실제 왼쪽(왼손)",
    "FRONT": "게임 enum FRONT = 앞",
    "BACK": "게임 enum BACK = 뒤",
    "BIRDS_EYE": "게임 enum BIRDS_EYE = 위",
}


def normalize_phrase(text: Any) -> str:
    t = str(text).strip().lower()
    t = t.replace("’", "'").replace("`", "'")
    t = t.replace("_", " ").replace("-", " ")
    t = re.sub(r"\s+", " ", t)
    t = t.replace("'", "")
    return t


def _blank(value: Any) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def raw_enum(text: Any) -> Optional[str]:
    """게임 enum 이름이면 그 값을, 아니면 None. 대소문자 무시. `birds-eye` → BIRDS_EYE."""
    token = str(text).strip().upper().replace("-", "_").replace(" ", "_")
    if token in schema.FOLLOW_VIEWS:
        return token
    return None


def _spoken_enum(text: Any, *, allow_bare_side_words: bool) -> Optional[str]:
    key = normalize_phrase(text)
    if not allow_bare_side_words and key in _RAW_WORDS_NOT_SPOKEN_ON_VIEW:
        return None
    return _SIDE_TO_ENUM.get(key)


def enum_from_side(text: Any) -> str:
    """`--side` 값. 항상 캐릭터 기준. right/RIGHT/오른쪽 → LEFT, left/LEFT/왼쪽 → RIGHT."""
    mapped = _spoken_enum(text, allow_bare_side_words=True)
    if mapped is None:
        raise ValueError(
            f"side {text!r} 는 캐릭터의 오른쪽/왼쪽이 아닙니다. "
            "오른쪽·right·from the right → 게임 enum LEFT (실제 오른쪽), "
            "왼쪽·left·from the left → 게임 enum RIGHT (실제 왼쪽). "
            "게임 enum 자체는 view/ --view FRONT|BACK|LEFT|RIGHT|BIRDS_EYE 로 넣으세요 "
            "(view RIGHT = 실제 왼쪽)."
        )
    return mapped


def enum_from_view(text: Any) -> str:
    """`--view` 값. 게임 enum 이름은 그대로, 그 외의 말한 쪽 표현만 변환."""
    raw = raw_enum(text)
    if raw is not None:
        return raw
    mapped = _spoken_enum(text, allow_bare_side_words=False)
    if mapped is None:
        raise ValueError(
            f"view {text!r} 를 알 수 없습니다. 게임 enum: {', '.join(schema.FOLLOW_VIEWS)}. "
            "view RIGHT / view right / view LEFT 는 enum 이름 그대로입니다 "
            "(RIGHT = 캐릭터의 실제 왼쪽, LEFT = 실제 오른쪽). "
            "말한 오른쪽/왼쪽은 side=right|left 또는 view 에 오른쪽|왼쪽|from-the-right|from-the-left "
            "(오른쪽 → LEFT, 왼쪽 → RIGHT)."
        )
    return mapped


def resolve_follow_view(view: Any = None, side: Any = None) -> str:
    """side 가 있으면 캐릭터 기준으로 enum 을 고르고, 없으면 view(기본 BACK).

    side 와 view 가 같이 있고 가리키는 enum 이 다르면 ValueError.
    """
    side_s = _blank(side)
    view_s = _blank(view)
    if side_s is not None:
        mapped = enum_from_side(side_s)
        if view_s is not None:
            other = enum_from_view(view_s)
            if other != mapped:
                raise ValueError(
                    f"side {side_s!r} 는 캐릭터 기준이라 게임 enum {mapped} 이고, "
                    f"view {view_s!r} 는 게임 enum {other} 입니다. "
                    "말한 오른쪽/왼쪽은 side 로, 게임 화면의 View 이름은 view 로만 지정하세요. "
                    "(오른쪽 → LEFT, 왼쪽 → RIGHT. view RIGHT 는 실제 왼쪽입니다.)"
                )
        return mapped
    if view_s is None:
        return "BACK"
    return enum_from_view(view_s)


def view_caption(view: Any) -> str:
    """inspect 요약에 붙이는 한 줄. enum 이름과 화면상의 쪽을 같이 보여 줍니다."""
    if view in _VIEW_CAPTION:
        return _VIEW_CAPTION[view]
    return str(view)


def _consume_phrases(text: str, phrases: tuple) -> bool:
    work = text.lower()
    found = False
    for phrase in sorted(phrases, key=len, reverse=True):
        needle = phrase.lower()
        if needle in work:
            found = True
            work = work.replace(needle, " ")
    return found


def explain_spoken_request(text: str) -> str:
    """한국어/영어 요청 문장에 쪽이 있으면, 생성기가 써야 할 enum 을 한 줄로 알립니다. 없으면 빈 문자열."""
    if not text or not str(text).strip():
        return ""
    raw = str(text)
    wants_right = _consume_phrases(raw, _RIGHT_PHRASES)
    wants_left = _consume_phrases(raw, _LEFT_PHRASES)
    wants_behind = _consume_phrases(raw, _BEHIND_PHRASES)
    if not wants_right and not wants_left:
        return ""
    if wants_right and wants_left:
        return ("오른쪽과 왼쪽이 같이 있습니다. 한쪽만 고르세요. "
                "말한 오른쪽 → --side right → follow.view LEFT. "
                "말한 왼쪽 → --side left → follow.view RIGHT. "
                "--view RIGHT 는 게임 enum 이라 실제 왼쪽입니다.")
    if wants_right:
        mapping = "말한 오른쪽(실제 오른쪽) → follow.view LEFT. 생성: --side right (또는 --side 오른쪽)."
        enum_name = "LEFT"
    else:
        mapping = "말한 왼쪽(실제 왼쪽) → follow.view RIGHT. 생성: --side left (또는 --side 왼쪽)."
        enum_name = "RIGHT"
    extra = " --view RIGHT 는 게임 enum 그대로라 캐릭터의 실제 왼쪽이고, --view LEFT 는 실제 오른쪽입니다. 쪽을 말할 때는 battle_side 기본값(enum RIGHT)을 그대로 쓰지 마세요."
    if wants_behind:
        return (f"대각선(옆+뒤)은 스키마에 없습니다. 뒤만이면 --view BACK, 그 쪽만이면 follow.view {enum_name}. {mapping}{extra}")
    return mapping + extra
