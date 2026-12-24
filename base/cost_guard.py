"""Multilingual action cost & confirmation guard (port of GhostHands app/controls/cost.js)."""

from __future__ import annotations

import re
import sys
from typing import Any

DECLARED_EFFECTS = ("pay", "delete", "run", "send", "move", "agree")
ORDER = ("pay", "delete", "run", "send", "record", "move", "agree")

_LATIN_WORDS: dict[str, list[str]] = {
    "pay": [
        r"pay(?:ment)?", r"buy", r"purchase", r"check ?out", r"subscribe",
        r"donate", r"transfer", r"withdraw", r"bid",
        r"book(?: (?:now|it|this|room|flight|ticket|table).*)?",
        r"reserve", r"order(?: now)?$",
        r"(?:place|complete|submit|confirm) (?:your |my |the )?(?:order|booking|payment|purchase)",
        r"pagar", r"comprar", r"payer", r"acheter", r"commander",
        r"bezahlen", r"kaufen", r"kostenpflichtig", r"paga", r"acquista",
        r"betalen", r"kopen", r"оплатить", r"купить", r"zapłać", r"kup",
    ],
    "delete": [
        r"delete", r"remove", r"erase", r"trash", r"discard", r"uninstall",
        r"wipe", r"destroy", r"don['’]?t save", r"clear (?:all|history|data)",
        r"empty (?:trash|bin|recycle bin)", r"(?:close|deactivate) account",
        r"reset (?:all|everything|settings|device|this pc)",
        r"format (?:disk|drive|card)", r"eliminar", r"borrar", r"supprimer",
        r"effacer", r"löschen", r"entfernen", r"excluir", r"apagar",
        r"elimina", r"verwijderen", r"удалить", r"usuń",
    ],
    "send": [
        r"send", r"post", r"publish", r"share", r"submit", r"tweet", r"invite",
        r"enviar", r"publicar", r"compartir", r"compartilhar", r"envoyer",
        r"publier", r"partager", r"senden", r"veröffentlichen", r"teilen",
        r"invia", r"pubblica", r"condividi", r"verzenden", r"delen",
        r"отправить", r"опубликовать", r"wyślij",
    ],
    "move": [r"move", r"rename", r"new folder with selection", r"replace"],
    "agree": [
        r"allow", r"authori[sz]e", r"approve", r"grant", r"install",
        r"sign(?: (?:now|here|document))?$", r"deploy", r"merge", r"i agree",
    ],
}

_UNSPACED_RES: dict[str, re.Pattern[str]] = {
    "pay": re.compile(r"支付|付款|购买|購買|下单|下單|订购|訂購|結帳|结账|結賬|購入|注文|支払|予約する|결제|구매|주문|지불|ادفع|شراء|دفع|भुगतान|खरीद"),
    "delete": re.compile(r"删除|刪除|移除|清空|卸载|解除安裝|削除|消去|ゴミ箱|삭제|제거|비우기|حذف|हटाएं|मिटाएं"),
    "send": re.compile(r"发送|發送|傳送|发布|發佈|發布|分享|提交|送信|投稿|共有|公開|보내기|전송|게시|공유|제출|إرسال|نشر|مشاركة|भेजें|साझा"),
    "move": re.compile(r"移动|移動|重命名|重新命名|名前を変更|이동|이름 변경"),
    "agree": re.compile(r"授权|授權|允许|允許|批准|安装|安裝|許可|承認|インストール|허용|승인|설치"),
}

_PATTERNS = [
    (kind, re.compile(r"(?<!\w)(?:" + "|".join(words) + r")(?!\w)", re.I))
    for kind, words in _LATIN_WORDS.items()
]

_HARMLESS_RE = re.compile(
    r"^(?:orders|order (?:by|history)|posts$|bookings$|payments?$|shared|move (?:up|down))",
    re.I,
)
_TERMINALS_RE = re.compile(
    r"terminal|iterm|warp|ghostty|kitty|alacritty|wezterm|hyper|tabby|rio\b|"
    r"^(?:cmd|powershell|pwsh|conhost|wsl|bash|putty|mintty|openconsole)(?:\.exe)?$|"
    r"vscode|^code(?: - insiders)?(?:\.exe)?$|cursor|todesktop|windsurf|vscodium|zed|jetbrains|idea64|pycharm|webstorm",
    re.I,
)
_MESSENGERS_RE = re.compile(
    r"mobilesms|whatsapp|telegram|signal|slack|discord|teams|messenger|wechat|xinwechat|line\b|kakao|viber|skype|zoom|lark|feishu|dingtalk",
    re.I,
)
_MAIL_RE = re.compile(r"apple\.mail|outlook|thunderbird|spark|airmail|olk(?:\.exe)?$", re.I)
_FILES_RE = re.compile(r"apple\.finder|^explorer(?:\.exe)?$", re.I)
_EDITING_RE = re.compile(r"^(?:shift\+)?(?:tab|escape|left|right|up|down|home|end|pageup|pagedown|backspace|[a-z0-9,./=\[\]-])$", re.I)
_COMMANDS_RE = re.compile(r"^(?:primary|ctrl|alt|shift)(?:\+(?:primary|ctrl|alt|shift))?\+(?:tab|left|right|up|down|home|end|pageup|pagedown|[a-z0-9,./=\[\]-])$", re.I)


def classify_name(name: str | None) -> str | None:
    """Classify a UI control label by potential real-world cost."""
    if not name or _HARMLESS_RE.search(name):
        return None
    for kind, pattern in _PATTERNS:
        if pattern.search(name):
            return kind
        unspaced = _UNSPACED_RES.get(kind)
        if unspaced and unspaced.search(name):
            return kind
    return None


def _submits(step: dict[str, Any], app: dict[str, Any] | None) -> str | None:
    if not app:
        return "unknown"
    app_id = str(app.get("id") or "")
    if _TERMINALS_RE.search(app_id):
        return "run"
    if _MESSENGERS_RE.search(app_id):
        return "send"
    return None if step.get("effect") == "none" else "unknown"


def _assess_key(step: dict[str, Any], app: dict[str, Any] | None, platform: str) -> str | None:
    chord = str(step.get("text") or "").lower()
    if chord in ("enter", "space"):
        return _submits(step, app)
    if chord == "shift+enter":
        return None
    if chord.endswith("+enter"):
        return "send"
    if re.search(r"(?:^|\+)(?:delete|backspace)$", chord):
        if chord == "backspace":
            return None
        if chord == "delete" and (platform == "darwin" or (app and not _FILES_RE.search(str(app.get("id") or "")))):
            return None
        return "delete"
    if app and _MAIL_RE.search(str(app.get("id") or "")) and chord == "primary+shift+d":
        return "send"
    if chord == "primary+alt+v":
        return "move"
    if (not app or _TERMINALS_RE.search(str(app.get("id") or ""))) and re.match(r"^(?:primary|ctrl)\+(?:shift\+)?v$", chord):
        return "run" if app else "unknown"
    if _EDITING_RE.match(chord) or _COMMANDS_RE.match(chord):
        return None
    return "unknown"


def assess_cost(
    step: dict[str, Any],
    item: dict[str, Any] | None = None,
    app: dict[str, Any] | None = None,
    platform: str | None = None,
) -> str | None:
    """Return the highest-risk cost category for a step, or None if harmless."""
    plat = platform or sys.platform
    found: list[str] = []
    action = str(step.get("action") or "")
    if action == "record":
        found.append("record")
    if step.get("effect") in DECLARED_EFFECTS:
        found.append(str(step["effect"]))
    if action in ("click", "double_click"):
        kind = classify_name(str(item.get("name") or "") if item else None)
        if kind:
            found.append(kind)
        elif not item and step.get("effect") != "none":
            found.append("unknown")
    if action == "press":
        k = _assess_key(step, app, plat)
        if k:
            found.append(k)
    if action == "type" and re.search(r"[\r\n]", str(step.get("text") or "")):
        s = _submits(step, app)
        if s:
            found.append(s)
    for kind in ORDER:
        if kind in found:
            return kind
    return "unknown" if "unknown" in found else None


def needs_hand(step: dict[str, Any], kind: str | None, item: dict[str, Any] | None = None) -> bool:
    """Return True when the step must be confirmed explicitly by hand."""
    return kind in ("pay", "delete", "run", "unknown") or (
        "click" in str(step.get("action") or "") and item is None
    )
