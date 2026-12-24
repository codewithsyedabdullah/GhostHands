"""Industry-grade OS application, folder, file, UWP, and URL launcher.

Multi-tier zero-flash discovery on Windows (never dumps raw PowerShell Start-Process errors):
  1. Direct file/folder path check
  2. Normalized known Windows apps & user folders
  3. Fuzzy match against KNOWN_APPS (DSA Levenshtein)
  4. Windows Registry App Paths lookup (HKCU / HKLM)
  5. Windows Start Menu .lnk/.url cache (DSA LRUCache)
  6. Windows UWP / Microsoft Store shell:AppsFolder lookup (Get-StartApps)
  7. PATH executable lookup (shutil.which)
  8. Smart web-app fallback for popular cloud apps (YouTube, ChatGPT, GitHub, etc.)
"""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import threading
import time
import webbrowser
from urllib.parse import urlparse

from dsa.levenshtein import best_fuzzy_match  # noqa: F401  (kept for backwards compatibility)
from dsa.lru_cache import LRUCache
from os_control.app_resolver import AUTO_LAUNCH_SCORE, EXACT_SCORE, compact, resolve_app

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

KNOWN_APPS: dict[str, str] = {
    "calendar": "outlookcal:",
    "mail": "mailto:",
    "calculator": "calc.exe",
    "calc": "calc.exe",
    "notes": "notepad.exe",
    "notepad": "notepad.exe",
    "files": "explorer.exe",
    "file explorer": "explorer.exe",
    "explorer": "explorer.exe",
    "this pc": "explorer.exe",
    "browser": "https://www.google.com",
    "youtube": "https://www.youtube.com",
    "gmail": "https://mail.google.com",
    "google": "https://www.google.com",
    "chatgpt": "https://chatgpt.com",
    "gemini": "https://gemini.google.com",
    "github": "https://github.com",
    "instagram": "https://www.instagram.com",
    "twitter": "https://x.com",
    "x": "https://x.com",
    "netflix": "https://www.netflix.com",
    "canva": "https://www.canva.com",
    "figma": "https://www.figma.com",
    "notion": "https://www.notion.so",
    "linkedin": "https://www.linkedin.com",
    "reddit": "https://www.reddit.com",
    "settings": "ms-settings:",
    "windows settings": "ms-settings:",
    "control panel": "control.exe",
    "task manager": "taskmgr.exe",
    "device manager": "devmgmt.msc",
    "snipping tool": "snippingtool.exe",
    "sticky notes": "ms-stickynotes:",
    "microsoft store": "ms-windows-store:",
    "store": "ms-windows-store:",
    "music": "spotify:",
    "spotify": "spotify:",
    "whatsapp": "whatsapp:",
    "discord": "discord:",
    "telegram": "tg:",
    "zoom": "zoommtg:",
    "teams": "msteams:",
    "camera": "microsoft.windows.camera:",
    "chrome": "chrome.exe",
    "google chrome": "chrome.exe",
    "edge": "msedge.exe",
    "microsoft edge": "msedge.exe",
    "firefox": "firefox.exe",
    "brave": "brave.exe",
    "paint": "mspaint.exe",
    "ms paint": "mspaint.exe",
    "microsoft paint": "mspaint.exe",
    "mspaint": "mspaint.exe",
    "word": "winword.exe",
    "microsoft word": "winword.exe",
    "winword": "winword.exe",
    "excel": "excel.exe",
    "microsoft excel": "excel.exe",
    "powerpoint": "powerpnt.exe",
    "microsoft powerpoint": "powerpnt.exe",
    "powerpnt": "powerpnt.exe",
    "cmd": "cmd.exe",
    "command prompt": "cmd.exe",
    "terminal": "wt.exe",
    "windows terminal": "wt.exe",
    "powershell": "powershell.exe",
    "vscode": "code",
    "vs code": "code",
    "visual studio code": "code",
    "code": "code",
    "vlc": "vlc.exe",
    "obs": "obs64.exe",
    "slack": "slack:",
}

# Fallback URLs if a URI protocol / desktop binary isn't installed locally
WEB_FALLBACKS: dict[str, str] = {
    "spotify": "https://open.spotify.com",
    "whatsapp": "https://web.whatsapp.com",
    "discord": "https://discord.com/app",
    "telegram": "https://web.telegram.org",
    "slack": "https://app.slack.com",
    "teams": "https://teams.microsoft.com",
    "notion": "https://www.notion.so",
    "figma": "https://www.figma.com",
    "canva": "https://www.canva.com",
    "gmail": "https://mail.google.com",
    "youtube": "https://www.youtube.com",
    "music": "https://music.youtube.com",
}

USER_FOLDERS: dict[str, str] = {
    "desktop": os.path.join(os.path.expanduser("~"), "Desktop"),
    "downloads": os.path.join(os.path.expanduser("~"), "Downloads"),
    "documents": os.path.join(os.path.expanduser("~"), "Documents"),
    "pictures": os.path.join(os.path.expanduser("~"), "Pictures"),
    "photos": os.path.join(os.path.expanduser("~"), "Pictures"),
    "videos": os.path.join(os.path.expanduser("~"), "Videos"),
    "music": os.path.join(os.path.expanduser("~"), "Music"),
    "home": os.path.expanduser("~"),
    "user": os.path.expanduser("~"),
    "user profile": os.path.expanduser("~"),
}

_SPECIAL_SHELL_FOLDERS: dict[str, str] = {
    "recycle bin": "shell:RecycleBinFolder",
    "trash": "shell:RecycleBinFolder",
}

_BLOCKED_SCHEMES = {"javascript", "vbscript", "data"}
_DOMAIN_RE = re.compile(r"^[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}(?:[:/?#].*)?$")
_START_MENU_CACHE: LRUCache[str, dict[str, str]] = LRUCache(capacity=4)
_UWP_CACHE: LRUCache[str, dict[str, str]] = LRUCache(capacity=2)


def normalize_url(raw: str) -> str:
    """Validate and normalize a URL; raises ValueError on invalid targets like '0 links'."""
    text = (raw or "").strip()
    if not text or any(ch.isspace() for ch in text):
        raise ValueError(f"Invalid URL: {raw!r}")

    parsed = urlparse(text)
    if parsed.scheme:
        scheme = parsed.scheme.lower()
        if scheme in _BLOCKED_SCHEMES:
            raise ValueError(f"Blocked URL scheme: {scheme}")
        if scheme in {"http", "https"} and not parsed.netloc:
            raise ValueError(f"Invalid URL without host: {raw!r}")
        return text

    if text.startswith("localhost") or _DOMAIN_RE.match(text):
        return "https://" + text

    raise ValueError(f"Invalid URL: {raw!r}")


def _normalize_app_query(raw: str) -> str:
    """Normalize natural-language app/folder phrases ('my downloads folder' -> 'downloads')."""
    s = (raw or "").strip().strip('"').strip("'")
    low = s.lower()
    if low.startswith("windows_apps."):
        s = s.split(".", 1)[1]
        low = s.lower()
    low = re.sub(r"^(?:the|my|a|an)\s+", "", low).strip()
    low = re.sub(r"\s+(?:folder|directory|dir|app|application|program)$", "", low).strip()
    return low


def _lookup_registry_app_path(exe_name: str) -> str | None:
    """Check Windows HKCU/HKLM App Paths registry keys for installed EXE location."""
    if platform.system().lower() != "windows":
        return None
    try:
        import winreg  # type: ignore
    except ImportError:
        return None

    candidate = exe_name if exe_name.lower().endswith(".exe") else f"{exe_name}.exe"
    subkey = rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{candidate}"
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, subkey) as key:
                val, _ = winreg.QueryValueEx(key, "")
                path = str(val or "").strip().strip('"')
                if path and os.path.exists(path):
                    return path
        except OSError:
            continue
    return None


def _discover_start_menu_apps() -> dict[str, str]:
    """Scan Windows Start Menu .lnk/.url shortcuts once and cache via DSA LRUCache."""
    cached = _START_MENU_CACHE.get("win_start_menu")
    if cached is not None:
        return cached

    found: dict[str, str] = {}
    if platform.system().lower() != "windows":
        _START_MENU_CACHE.put("win_start_menu", found)
        return found

    roots = [
        os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Start Menu", "Programs"),
        os.path.join(os.environ.get("ProgramData", ""), "Microsoft", "Windows", "Start Menu", "Programs"),
    ]
    for root in roots:
        if not root or not os.path.isdir(root):
            continue
        for dirpath, _, filenames in os.walk(root):
            for fn in filenames:
                if fn.lower().endswith((".lnk", ".url")):
                    stem = os.path.splitext(fn)[0].strip().lower()
                    if stem and stem not in found:
                        found[stem] = os.path.join(dirpath, fn)

    _START_MENU_CACHE.put("win_start_menu", found)
    return found


def _discover_uwp_apps() -> dict[str, str]:
    """Discover Microsoft Store / UWP apps via Get-StartApps once and cache in LRUCache."""
    cached = _UWP_CACHE.get("uwp")
    if cached is not None:
        return cached

    found: dict[str, str] = {}
    if platform.system().lower() != "windows":
        _UWP_CACHE.put("uwp", found)
        return found

    try:
        proc = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                "Get-StartApps | Select-Object Name, AppID | ConvertTo-Json -Compress",
            ],
            capture_output=True,
            text=True,
            timeout=5,
            creationflags=_NO_WINDOW,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            data = json.loads(proc.stdout)
            if isinstance(data, dict):
                data = [data]
            if isinstance(data, list):
                for item in data:
                    name = str(item.get("Name") or "").strip().lower()
                    app_id = str(item.get("AppID") or "").strip()
                    if name and app_id:
                        found[name] = app_id
    except Exception:
        pass

    _UWP_CACHE.put("uwp", found)
    return found


_INSTALLED_CACHE: LRUCache[str, dict[str, str]] = LRUCache(capacity=2)
_JUNK_EXE = re.compile(
    r"unins|uninst|update|updater|crash|helper|setup|install|squirrel|redist|elevate|notification|reporter",
    re.I,
)

# What the most recent open_app() call really did. Read by os_control.actions to verify a window appeared,
# and by the UI/LLM so the reply can say which app was ACTUALLY launched.
LAST_LAUNCH: dict[str, object] = {}


def open_app_info() -> dict[str, object]:
    return dict(LAST_LAUNCH)


def _record_launch(requested: str, name: str, target: str, kind: str, score: int = 100) -> None:
    keep = {k: LAST_LAUNCH[k] for k in ("verb_stripped", "cooldown_key") if k in LAST_LAUNCH}
    LAST_LAUNCH.clear()
    LAST_LAUNCH.update(requested=requested, name=name, target=target, kind=kind, score=score, **keep)


def _discover_installed_exes() -> dict[str, str]:
    """Find apps that never made a Start Menu shortcut (portable/Squirrel/Tauri installs such as OpenCode).

    Looks one level deep in %LOCALAPPDATA%\\Programs, %LOCALAPPDATA%, Program Files and Program Files (x86)
    for an .exe named like its folder. Cached.
    """
    cached = _INSTALLED_CACHE.get("installed")
    if cached is not None:
        return cached
    found: dict[str, str] = {}
    if platform.system().lower() == "windows":
        local = os.environ.get("LOCALAPPDATA", "")
        roots = [
            os.path.join(local, "Programs") if local else "",
            local,
            os.environ.get("ProgramFiles", ""),
            os.environ.get("ProgramFiles(x86)", ""),
        ]
        for root in roots:
            if not root or not os.path.isdir(root):
                continue
            try:
                entries = os.listdir(root)
            except OSError:
                continue
            for d in entries:
                folder = os.path.join(root, d)
                if not os.path.isdir(folder):
                    continue
                try:
                    exes = [f for f in os.listdir(folder) if f.lower().endswith(".exe") and not _JUNK_EXE.search(f)]
                except OSError:
                    continue
                if not exes:
                    continue
                dn = compact(d)
                pick = next((e for e in exes if compact(os.path.splitext(e)[0]) == dn), None)
                if pick is None and len(exes) == 1:
                    pick = exes[0]
                if pick:
                    found.setdefault(d.strip().lower(), os.path.join(folder, pick))
                for e in exes[:6]:
                    found.setdefault(os.path.splitext(e)[0].strip().lower(), os.path.join(folder, e))
    _INSTALLED_CACHE.put("installed", found)
    return found


def _discover_path_commands(query: str) -> dict[str, str]:
    """CLI tools on PATH whose command name equals the spoken name ('open code' -> 'opencode')."""
    out: dict[str, str] = {}
    for cand in {compact(query), (query or "").strip().lower().replace(" ", "")}:
        if len(cand) >= 3:
            exe = shutil.which(cand)
            if exe:
                out[cand] = exe
    return out


def _app_sources(query: str) -> list[tuple[str, dict[str, str]]]:
    """Ordered candidate tables for the resolver (earlier wins ties)."""
    start = _discover_start_menu_apps()
    uwp = {name: f"shell:AppsFolder\\{app_id}" for name, app_id in _discover_uwp_apps().items()}
    return [
        ("start_menu", start),
        ("uwp", uwp),
        ("installed", _discover_installed_exes()),
        ("path", _discover_path_commands(query)),
    ]


def _launch_match(match, raw: str) -> str:
    """Launch a resolver match and record exactly what was started."""
    if match.kind == "path" and platform.system().lower() == "windows":
        # CLI/TUI tool (e.g. `opencode`): needs a visible terminal window of its own.
        subprocess.Popen(["cmd.exe", "/c", "start", "", "cmd.exe", "/k", match.target])
    else:
        _launch_native(match.target, focus_hint=match.name)
    _record_launch(raw, match.name, match.target, match.kind, match.score)
    return match.target


def _preferred_browser_exe() -> tuple[str, str] | None:
    """Pick one consistent browser (Chrome first, then Edge) so tabs don't split."""
    for exe, title in (("chrome.exe", "Google Chrome"), ("chrome", "Chrome"), ("msedge.exe", "Edge")):
        found = shutil.which(exe)
        if found:
            return found, title
    if platform.system().lower() == "windows":
        for path, title in (
            (r"C:\Program Files\Google\Chrome\Application\chrome.exe", "Google Chrome"),
            (r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe", "Google Chrome"),
            (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", "Edge"),
        ):
            if os.path.exists(path):
                return path, title
    return None


_DEDUP_LOCK = threading.Lock()
_RECENT_URLS: dict[str, float] = {}
_RECENT_APPS: dict[str, float] = {}
_URL_COOLDOWN_S = 6.0
_APP_COOLDOWN_S = 4.0


def _canon_url_key(url: str) -> str:
    p = urlparse(url)
    host = (p.netloc or "").lower()
    if host.startswith("www."):
        host = host[4:]
    path = (p.path or "").rstrip("/")
    query = p.query or ""
    return f"{host}{path}?{query}" if query else f"{host}{path}"


def reset_launch_cooldowns() -> None:
    """Clear dedup cooldown caches (used by unit tests)."""
    with _DEDUP_LOCK:
        _RECENT_URLS.clear()
        _RECENT_APPS.clear()


def open_url(url: str) -> str:
    """Open a validated URL in a consistent browser (deduped so it never spams tabs)."""
    safe_url = normalize_url(url)
    key = _canon_url_key(safe_url)
    now = time.monotonic()
    with _DEDUP_LOCK:
        last = _RECENT_URLS.get(key)
        if last is not None and (now - last) < _URL_COOLDOWN_S:
            return f"{safe_url} (already opened)"
        _RECENT_URLS[key] = now
    browser = _preferred_browser_exe()
    if browser:
        exe, win_hint = browser
        subprocess.Popen([exe, safe_url], creationflags=_NO_WINDOW)
        from os_control.window_manager import focus_window

        time.sleep(0.12)
        focus_window(win_hint)
    else:
        webbrowser.open(safe_url, new=2)
    return safe_url


def _open_folder_native(folder: str) -> str:
    """Open a folder reliably and bring its Explorer/Finder window to the foreground."""
    abs_folder = os.path.abspath(folder)
    os.makedirs(abs_folder, exist_ok=True)
    system = platform.system().lower()
    if system == "windows":
        subprocess.Popen(["explorer.exe", abs_folder], creationflags=_NO_WINDOW)
        from os_control.window_manager import focus_window

        time.sleep(0.15)
        leaf = os.path.basename(abs_folder) or abs_folder
        focus_window(leaf) or focus_window("File Explorer")
    elif system == "darwin":
        subprocess.Popen(["open", abs_folder])
    else:
        subprocess.Popen(["xdg-open", abs_folder])
    return abs_folder


def open_app(target: str) -> str:
    """Open any application, folder, file, UWP app, or URL cleanly on the first try."""
    try:
        return _open_app_impl(target)
    except Exception:
        key = LAST_LAUNCH.get("cooldown_key")
        if key:
            with _DEDUP_LOCK:
                _RECENT_APPS.pop(str(key), None)  # a failed attempt must be retryable immediately
        raise


def _open_app_impl(target: str) -> str:
    raw = (target or "").strip().strip('"').strip("'")
    if not raw:
        raise ValueError("Empty target passed to open_app")
    LAST_LAUNCH.clear()
    LAST_LAUNCH.update(requested=raw, name="", target="", kind="", score=0)

    # 1. Direct filesystem path check
    expanded = os.path.expanduser(os.path.expandvars(raw))
    if os.path.isdir(expanded):
        _record_launch(raw, os.path.basename(expanded) or expanded, expanded, "folder")
        return _open_folder_native(expanded)
    if os.path.exists(expanded):
        abs_path = os.path.abspath(expanded)
        _launch_native(abs_path)
        _record_launch(raw, os.path.basename(abs_path), abs_path, "file")
        return abs_path

    # 2. Normalized folder / special shell / known app lookup (with cooldown dedup)
    norm = _normalize_app_query(raw)
    # Strip trailing 'on chrome' / 'in chrome' / 'in browser' so it maps cleanly to 1 tab
    norm_clean = re.sub(r"\s+(?:on|in)\s+(?:chrome|google chrome|edge|browser|brave|firefox)$", "", norm).strip()
    if norm_clean:
        norm = norm_clean
    now = time.monotonic()
    with _DEDUP_LOCK:
        last_app = _RECENT_APPS.get(norm)
        if last_app is not None and (now - last_app) < _APP_COOLDOWN_S:
            LAST_LAUNCH.update(kind="duplicate", name=norm)
            return f"{raw} (already opened)"
        _RECENT_APPS[norm] = now
        LAST_LAUNCH["cooldown_key"] = norm

    # 2a. "open code" may be the *app named* "Open Code"/"OpenCode" (not "open" + VS Code's "code").
    #     If the full spoken phrase exactly matches an installed app, that wins over stripping the verb.
    if norm.startswith("open ") and norm not in KNOWN_APPS:
        full = resolve_app(norm, _app_sources(norm))
        if full is not None and full.score >= EXACT_SCORE and not full.ambiguous:
            return _launch_match(full, raw)
        norm = norm.split(" ", 1)[1].strip()
        LAST_LAUNCH["verb_stripped"] = True  # "open code" was NOT found as an app name; fell back to plain "code"

    if norm in USER_FOLDERS:
        _record_launch(raw, norm, USER_FOLDERS[norm], "folder")
        return _open_folder_native(USER_FOLDERS[norm])

    if norm in _SPECIAL_SHELL_FOLDERS:
        _launch_native(_SPECIAL_SHELL_FOLDERS[norm])
        _record_launch(raw, norm, _SPECIAL_SHELL_FOLDERS[norm], "shell")
        return _SPECIAL_SHELL_FOLDERS[norm]

    resolved = KNOWN_APPS.get(norm) or KNOWN_APPS.get(raw.lower())
    if resolved:
        if resolved.startswith(("http://", "https://")):
            _record_launch(raw, norm, resolved, "web")
            return open_url(resolved)
        try:
            _launch_native(resolved, focus_hint=norm)
            _record_launch(raw, norm, resolved, "known")
            return resolved
        except RuntimeError:
            if norm in WEB_FALLBACKS:
                _record_launch(raw, norm, WEB_FALLBACKS[norm], "web")
                return open_url(WEB_FALLBACKS[norm])
            raise

    # 3. Registry App Paths lookup (Windows) - exact exe name only
    reg_path = _lookup_registry_app_path(norm)
    if reg_path:
        _launch_native(reg_path, focus_hint=norm)
        _record_launch(raw, norm, reg_path, "registry")
        return reg_path

    # 4. Strict resolver over Start Menu, Store/UWP, portable installs and PATH commands.
    #    Exact (compact) name wins; fuzzy only when genuinely close; ambiguity is reported, never guessed.
    closest: list[tuple[str, int]] = []
    match = resolve_app(norm, _app_sources(norm))
    if match is not None:
        if match.score >= AUTO_LAUNCH_SCORE:
            if match.ambiguous:
                names = ", ".join([match.name] + [a for a, _ in match.alternatives[:2]])
                raise RuntimeError(f"'{raw}' matches several apps ({names}). Say which one you want.")
            return _launch_match(match, raw)
        closest = [(match.name, match.score)] + match.alternatives

    # 5. Direct URL / web fallback / native fallback
    if raw.lower().startswith(("http://", "https://")):
        _record_launch(raw, norm, raw, "web")
        return open_url(raw)
    if norm in WEB_FALLBACKS:
        _record_launch(raw, norm, WEB_FALLBACKS[norm], "web")
        return open_url(WEB_FALLBACKS[norm])

    try:
        _launch_native(raw, focus_hint=norm)
        _record_launch(raw, norm, raw, "native")
        return raw
    except RuntimeError:
        hint = ""
        if closest:
            hint = " Closest installed apps: " + ", ".join(n for n, _ in closest[:3]) + " (not launched - not a confident match)."
        raise RuntimeError(
            f"Couldn't find '{raw}' on this PC. Install it or say 'open {raw} in browser'.{hint}"
        ) from None


def _launch_native(target: str, focus_hint: str = "") -> None:
    system = platform.system().lower()
    if system == "windows":
        # Method 1: os.startfile (handles .exe, .lnk, .url, URIs, documents natively)
        try:
            os.startfile(target)  # type: ignore[attr-defined]
            if focus_hint:
                from os_control.window_manager import focus_window

                time.sleep(0.15)
                focus_window(focus_hint)
            return
        except OSError:
            pass

        # Method 2: PATH executable lookup (no console flash)
        exe = shutil.which(target) or shutil.which(f"{target}.exe")
        if exe:
            subprocess.Popen([exe], shell=False, creationflags=_NO_WINDOW)
            if focus_hint:
                from os_control.window_manager import focus_window

                time.sleep(0.15)
                focus_window(focus_hint)
            return

        # Method 3: explorer.exe for shell:AppsFolder / URIs
        if target.lower().startswith("shell:") or ":" in target:
            subprocess.Popen(["explorer.exe", target], shell=False, creationflags=_NO_WINDOW)
            if focus_hint:
                from os_control.window_manager import focus_window

                time.sleep(0.2)
                focus_window(focus_hint)
            return

        # Method 4: App Paths registry fallback
        reg_path = _lookup_registry_app_path(target)
        if reg_path:
            subprocess.Popen([reg_path], shell=False, creationflags=_NO_WINDOW)
            return

        # Clean, human-readable error (never raw PowerShell Start-Process traceback!)
        raise RuntimeError(f"Couldn't launch '{target}' — app not found on this PC.")

    if system == "darwin":
        subprocess.Popen(["open", target])
        return

    exe = shutil.which(target) or target
    try:
        subprocess.Popen([exe])
    except OSError:
        subprocess.Popen(["xdg-open", target])
