#!/usr/bin/env python3
"""
THOMASVPN - a personal VPN menu that runs on Mullvad's servers.

Windows: just double-click this file (or run `python thomasvpn.py`).
It will ask for administrator rights, log in with your Mullvad account
automatically, and let you pick a location with a 5-letter access code.

Needs: Python 3.8+ and WireGuard for Windows (https://www.wireguard.com/install/)
"""

import base64
import ctypes
import json
import os
import platform
import random
import secrets
import shutil
import string
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

# ===================== YOUR SETTINGS =====================

# Version of this file. Raise it every time you upload a new version to GitHub,
# e.g. "1.0.0" -> "1.0.1". Everyone with an older version is forced to update.
VERSION = "1.0.1"

# Your GitHub repo with thomasvpn.py in it, as "username/repo-name".
# The repo must be public. Leave empty to turn update checks off.
GITHUB_REPO = "vrmatsvr-hub/thomasvpn"
GITHUB_BRANCH = "main"

# Put your Mullvad account number here to log in automatically,
# e.g. "1234567890123456". Leave it empty and the app asks once and remembers it.
# Don't share this file with the number filled in: anyone with it can use your account.
MULLVAD_ACCOUNT = "2051681667373723"

# Starting accounts, created the first time THOMASVPN runs.
# After that, manage users from inside the app (admins: USERS / ADD / DEL).
# Codes are scrambled here so they can't be read at a glance.
DEFAULT_USERS = [
    # (username, scrambled code, admin?)
    ("USER 1", "UFlNVEs=", True),
    ("USER 2", "V1lCWUo=", False),
    ("USER 3", "WkRCUUc=", False),
    ("USER 4", "QkxRQkc=", False),
    ("USER 5", "Q0hMRUs=", False),
]
MAX_TRIES = 3

# Locations you can choose after logging in: (name, Mullvad location prefix)
SERVERS = [
    ("Amsterdam, Netherlands", "nl-ams"),
    ("Stockholm, Sweden",      "se-sto"),
    ("Frankfurt, Germany",     "de-fra"),
    ("London, United Kingdom", "gb-lon"),
    ("Paris, France",          "fr-par"),
    ("New York, USA",          "us-nyc"),
    ("Los Angeles, USA",       "us-lax"),
    ("Tokyo, Japan",           "jp-tyo"),
]

# =========================================================

API = "https://api.mullvad.net"
RELAYS_URL = f"{API}/public/relays/wireguard/v2/"
CHECK_URL = "https://am.i.mullvad.net/json"
TUNNEL = "thomasvpn"
STATE_DIR = Path.home() / ".thomasvpn"
STATE_FILE = STATE_DIR / "state.json"
ACCOUNTS_FILE = STATE_DIR / "accounts.json"   # all user accounts
CONF_FILE = STATE_DIR / f"{TUNNEL}.conf"
IS_WINDOWS = platform.system() == "Windows"

# ---------- colours & ascii art ----------

if IS_WINDOWS:
    os.system("")  # turns on colour support in the Windows console

GREEN, RED, CYAN, YELLOW, DIM, BOLD, RESET = (
    "\033[92m", "\033[91m", "\033[96m", "\033[93m", "\033[2m", "\033[1m", "\033[0m")

_LOGO_THOMASVP = [
    "████████╗██╗  ██╗ ██████╗ ███╗   ███╗ █████╗ ███████╗██╗   ██╗██████╗ ",
    "╚══██╔══╝██║  ██║██╔═══██╗████╗ ████║██╔══██╗██╔════╝██║   ██║██╔══██╗",
    "   ██║   ███████║██║   ██║██╔████╔██║███████║███████╗██║   ██║██████╔╝",
    "   ██║   ██╔══██║██║   ██║██║╚██╔╝██║██╔══██║╚════██║╚██╗ ██╔╝██╔═══╝ ",
    "   ██║   ██║  ██║╚██████╔╝██║ ╚═╝ ██║██║  ██║███████║ ╚████╔╝ ██║     ",
    "   ╚═╝   ╚═╝  ╚═╝ ╚═════╝ ╚═╝     ╚═╝╚═╝  ╚═╝╚══════╝  ╚═══╝  ╚═╝     ",
]
_LOGO_N = [
    "███╗   ██╗",
    "████╗  ██║",
    "██╔██╗ ██║",
    "██║╚██╗██║",
    "██║ ╚████║",
    "╚═╝  ╚═══╝",
]
_W = max(len(r) for r in _LOGO_THOMASVP)
LOGO = [a.ljust(_W) + n for a, n in zip(_LOGO_THOMASVP, _LOGO_N)]


def rgb(r, g, b):
    return f"\033[38;2;{r};{g};{b}m"


def red_logo():
    lines = []
    n = len(LOGO)
    # vertical gradient: hot bright red at the top -> deep blood red at the bottom
    top, bottom = (255, 70, 70), (140, 0, 0)
    for i, row in enumerate(LOGO):
        t = i / (n - 1)
        r, g, b = (int(top[k] + (bottom[k] - top[k]) * t) for k in range(3))
        out = []
        for ch in row:
            if ch == "█":
                out.append(rgb(r, g, b) + ch)
            elif ch != " ":
                # the shadow lines get a darker shade for a 3D look
                out.append(rgb(int(r * 0.45), 0, 0) + ch)
            else:
                out.append(" ")
        lines.append("  " + "".join(out) + RESET)
    return "\n".join(lines)


def clear():
    os.system("cls" if IS_WINDOWS else "clear")


def banner():
    clear()
    print()
    print(red_logo())
    print(rgb(170, 30, 30) + "  secure tunnel  //  powered by Mullvad + WireGuard" + RESET)
    print()


def typewriter(text, colour="", delay=0.03):
    sys.stdout.write(colour)
    for ch in text:
        sys.stdout.write(ch)
        sys.stdout.flush()
        time.sleep(delay)
    sys.stdout.write(RESET + "\n")


def access_granted():
    print()
    typewriter("  >>> VERIFYING CODE ...", DIM, 0.04)
    time.sleep(0.4)
    print(GREEN + BOLD)
    print("  ╔══════════════════════════════╗")
    print("  ║       ACCESS  GRANTED        ║")
    print("  ╚══════════════════════════════╝" + RESET)
    time.sleep(0.6)


def access_denied():
    print()
    typewriter("  >>> VERIFYING CODE ...", DIM, 0.04)
    print(RED + BOLD)
    print("  ╔══════════════════════════════╗")
    print("  ║        ACCESS  DENIED        ║")
    print("  ╚══════════════════════════════╝" + RESET)
    time.sleep(1.5)


def pause(msg="  Press Enter to continue..."):
    input(DIM + msg + RESET)

# ---------- admin rights ----------

def ensure_admin():
    if IS_WINDOWS:
        if ctypes.windll.shell32.IsUserAnAdmin():
            return
        # Re-launch this script with administrator rights (Windows shows a UAC prompt)
        params = " ".join(f'"{a}"' for a in [os.path.abspath(__file__)] + sys.argv[1:])
        ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, params, None, 1)
        sys.exit(0)
    elif os.geteuid() != 0:
        sys.exit("Please run with sudo.")

# ---------- helpers ----------

def fail(msg):
    print(RED + "\n  ERROR: " + msg + RESET)
    pause("  Press Enter to close...")
    sys.exit(1)


def http_json(url, data=None, token=None):
    headers = {"Content-Type": "application/json", "User-Agent": "thomasvpn/1.0"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, headers=headers,
                                 method="POST" if body else "GET")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        fail(f"Mullvad API said {e.code}: {e.read().decode(errors='replace')}")
    except urllib.error.URLError as e:
        fail(f"Could not reach Mullvad ({e.reason}). Check your internet.")


def run(cmd, check=True, capture=False, inp=None):
    try:
        return subprocess.run(cmd, check=check, text=True, input=inp,
                              capture_output=capture)
    except subprocess.CalledProcessError as e:
        fail(f"Command failed: {' '.join(cmd)}\n  {e.stderr or ''}")


def find_exe(name, win_path):
    exe = shutil.which(name)
    if not exe and IS_WINDOWS and Path(win_path).exists():
        exe = win_path
    if not exe:
        fail("WireGuard not found. Install it from https://www.wireguard.com/install/")
    return exe


def wg():
    return find_exe("wg", r"C:\Program Files\WireGuard\wg.exe")


def wireguard():
    return find_exe("wireguard", r"C:\Program Files\WireGuard\wireguard.exe")


def load_state():
    return json.loads(STATE_FILE.read_text()) if STATE_FILE.exists() else {}


def save_state(state):
    STATE_DIR.mkdir(exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2))

# ---------- Mullvad ----------

def auto_login():
    state = load_state()
    account = (MULLVAD_ACCOUNT or state.get("account", "")).replace(" ", "")
    if not account:
        account = input("  Enter your Mullvad account number: ").replace(" ", "").strip()
    if not account.isdigit():
        fail("That doesn't look like a Mullvad account number (digits only).")

    # Already registered with this account? Reuse the key (saves a device slot).
    if state.get("account") == account and state.get("private_key"):
        typewriter(f"  >>> AUTO LOGIN ... account ****{account[-4:]}  OK", GREEN, 0.02)
        return state

    typewriter("  >>> LOGGING IN TO MULLVAD ...", YELLOW, 0.02)
    priv = run([wg(), "genkey"], capture=True).stdout.strip()
    pub = run([wg(), "pubkey"], capture=True, inp=priv).stdout.strip()
    token = http_json(f"{API}/auth/v1/token", {"account_number": account})["access_token"]
    dev = http_json(f"{API}/accounts/v1/devices",
                    {"pubkey": pub, "hijack_dns": False}, token=token)
    state = {"account": account, "private_key": priv, "public_key": pub,
             "ipv4": dev["ipv4_address"], "ipv6": dev.get("ipv6_address"),
             "device_name": dev.get("name", "")}
    save_state(state)
    typewriter(f"  >>> LOGGED IN as device '{state['device_name']}'", GREEN, 0.02)
    return state


def get_relays():
    data = http_json(RELAYS_URL)
    wgdata = data.get("wireguard", data)
    relays = [r for r in wgdata.get("relays", []) if r.get("active", True)]
    return relays, wgdata.get("ipv4_gateway", "10.64.0.1")


def connect(state, choice):
    name, prefix = SERVERS[choice]
    typewriter(f"  >>> FINDING SERVER IN {name.upper()} ...", YELLOW, 0.02)
    relays, gateway = get_relays()
    options = [r for r in relays if r["hostname"].startswith(prefix + "-")]
    if not options:
        fail(f"No Mullvad servers found for {prefix}.")
    relay = random.choice(options)

    addresses = state["ipv4"] + (f",{state['ipv6']}" if state.get("ipv6") else "")
    CONF_FILE.write_text(f"""[Interface]
PrivateKey = {state['private_key']}
Address = {addresses}
DNS = {gateway}

[Peer]
PublicKey = {relay['public_key']}
AllowedIPs = 0.0.0.0/0, ::/0
Endpoint = {relay['ipv4_addr_in']}:51820
""")
    disconnect(quiet=True)
    typewriter(f"  >>> OPENING TUNNEL TO {relay['hostname']} ...", YELLOW, 0.02)
    if IS_WINDOWS:
        run([wireguard(), "/installtunnelservice", str(CONF_FILE)])
    else:
        run(["wg-quick", "up", str(CONF_FILE)])
    state["server"] = f"{name} ({relay['hostname']})"
    save_state(state)
    time.sleep(3)
    typewriter(f"  >>> CONNECTED: {name}", GREEN, 0.02)
    show_ip()


def disconnect(quiet=False):
    if IS_WINDOWS:
        subprocess.run([wireguard(), "/uninstalltunnelservice", TUNNEL],
                       capture_output=True)
        time.sleep(2)
    elif CONF_FILE.exists():
        subprocess.run(["wg-quick", "down", str(CONF_FILE)], capture_output=True)
    state = load_state()
    state.pop("server", None)
    save_state(state)
    if not quiet:
        typewriter("  >>> DISCONNECTED", RED, 0.02)


def show_ip():
    try:
        with urllib.request.urlopen(CHECK_URL, timeout=15) as r:
            info = json.loads(r.read().decode())
        ok = info.get("mullvad_exit_ip")
        colour = GREEN if ok else RED
        print(colour + f"  Your IP: {info.get('ip')}  ({info.get('city')}, {info.get('country')})"
              + ("  [PROTECTED]" if ok else "  [NOT PROTECTED]") + RESET)
    except Exception:
        print(DIM + "  (couldn't check IP right now)" + RESET)

# ---------- menu ----------

# ---------- accounts ----------
# Accounts are saved in ~/.thomasvpn/accounts.json. Codes are stored
# scrambled (not readable at a glance) so admins can still look them up.
# This is NOT strong encryption - anyone who digs into the file can decode it.

def _enc(code):
    return base64.b64encode(code[::-1].encode()).decode()


def _dec(s):
    return base64.b64decode(s.encode()).decode()[::-1]


def load_accounts():
    if ACCOUNTS_FILE.exists():
        return json.loads(ACCOUNTS_FILE.read_text())
    accounts = [{"name": n, "code": c, "admin": a} for n, c, a in DEFAULT_USERS]
    save_accounts(accounts)
    return accounts


def save_accounts(accounts):
    STATE_DIR.mkdir(exist_ok=True)
    ACCOUNTS_FILE.write_text(json.dumps(accounts, indent=2))


def find_by_code(code):
    code = code.strip().upper()
    for acc in load_accounts():
        if _dec(acc["code"]) == code:
            return acc
    return None


def find_by_name(name):
    for acc in load_accounts():
        if acc["name"] == name:
            return acc
    return None


def _valid_code(code):
    return len(code) == 5 and code.isalpha()


def _msg(text, colour=RED):
    print(colour + "  " + text + RESET)
    pause()


def change_code(user):
    print()
    old = code_input("  Current code > ")
    acc = find_by_code(old)
    if not acc or acc["name"] != user:
        return _msg("Wrong current code.")
    new = code_input("  New 5-letter code > ")
    if not _valid_code(new):
        return _msg("The code must be exactly 5 letters.")
    again = code_input("  Type new code again > ")
    if new != again:
        return _msg("The codes don't match.")
    other = find_by_code(new)
    if other and other["name"] != user:
        return _msg("That code is already used by someone else.")
    accounts = load_accounts()
    for a in accounts:
        if a["name"] == user:
            a["code"] = _enc(new)
    save_accounts(accounts)
    _msg("Code changed!", GREEN)


def change_name(user):
    new = input("\n  New username > ").strip().upper()
    if not new:
        return user
    if find_by_name(new):
        _msg("That username is already taken.")
        return user
    accounts = load_accounts()
    for a in accounts:
        if a["name"] == user:
            a["name"] = new
    save_accounts(accounts)
    _msg(f"Username changed to {new}!", GREEN)
    return new


def settings_menu(user):
    while True:
        banner()
        print(BOLD + f"  ACCOUNT SETTINGS  -  {CYAN}{user}{RESET}")
        print("  ─────────────────────────────────────")
        print(f"   [{CYAN}1{RESET}]  Change code (password)")
        print(f"   [{CYAN}2{RESET}]  Change username")
        print(f"   [{CYAN}3{RESET}]  Back")
        print()
        choice = input("  CHOOSE > ").strip()
        if choice == "1":
            change_code(user)
        elif choice == "2":
            user = change_name(user)
        elif choice == "3" or choice.upper() == "BACK" or choice == "":
            return user


def list_users():
    banner()
    print(BOLD + "  ALL USERS" + RESET)
    print("  ─────────────────────────────────────")
    print(f"   {'NAME':<16}{'CODE':<8}ROLE")
    for acc in load_accounts():
        role = YELLOW + "admin" + RESET if acc.get("admin") else "user"
        print(f"   {CYAN}{acc['name']:<16}{RESET}{BOLD}{_dec(acc['code']):<8}{RESET}{role}")
    print()
    pause()


def add_user():
    print()
    name = input("  New username > ").strip().upper()
    if not name:
        return
    if find_by_name(name):
        return _msg("That username already exists.")
    code = input("  5-letter code (leave empty for a random one) > ").strip().upper()
    if not code:
        code = "".join(secrets.choice(string.ascii_uppercase) for _ in range(5))
        while find_by_code(code):
            code = "".join(secrets.choice(string.ascii_uppercase) for _ in range(5))
    if not _valid_code(code):
        return _msg("The code must be exactly 5 letters.")
    if find_by_code(code):
        return _msg("That code is already taken, pick another one.")
    admin = input("  Make this user an admin? (y/n) > ").strip().lower() == "y"
    accounts = load_accounts()
    accounts.append({"name": name, "code": _enc(code), "admin": admin})
    save_accounts(accounts)
    _msg(f"User {name} created with code {code}" + (" (admin)" if admin else ""), GREEN)


def remove_user(me):
    name = input("\n  Username to remove > ").strip().upper()
    if not name:
        return
    if name == me:
        return _msg("You can't remove your own account.")
    accounts = load_accounts()
    target = find_by_name(name)
    if not target:
        return _msg("No user with that name.")
    if input(f"  Really remove {name}? (y/n) > ").strip().lower() != "y":
        return
    save_accounts([a for a in accounts if a["name"] != name])
    _msg(f"User {name} removed.", GREEN)


def _getch():
    """Read one key press without showing it."""
    if IS_WINDOWS:
        import msvcrt
        ch = msvcrt.getwch()
        if ch in ("\x00", "\xe0"):      # arrow keys etc. -> ignore
            msvcrt.getwch()
            return ""
        return ch
    import termios
    import tty
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        return sys.stdin.read(1)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


def code_input(prompt, length=5):
    """Shows only the last letter you typed, the rest as stars:
    K -> *T -> **M -> ***Y -> ****P. Submits by itself after 5 letters."""
    typed = ""
    sys.stdout.write(prompt)
    sys.stdout.flush()
    while True:
        ch = _getch()
        if ch in ("\r", "\n"):
            break
        if ch == "\x03":                      # Ctrl+C
            raise KeyboardInterrupt
        if ch in ("\x08", "\x7f"):            # Backspace
            typed = typed[:-1]
        elif ch.isalpha() and len(typed) < length:
            typed += ch.upper()
        else:
            continue
        shown = "*" * (len(typed) - 1) + typed[-1:] if typed else ""
        sys.stdout.write("\r" + prompt + shown + " " * (length + 1) + "\r" + prompt + shown)
        sys.stdout.flush()
        if len(typed) == length:
            time.sleep(0.5)                  # let you see the last letter
            break
    # hide the last letter too before checking
    sys.stdout.write("\r" + prompt + "*" * len(typed) + "\n")
    sys.stdout.flush()
    return typed


def login_screen():
    """Secret code login. Returns the account name, or exits after too many tries."""
    for attempt in range(1, MAX_TRIES + 1):
        banner()
        print(BOLD + "  RESTRICTED ACCESS - IDENTIFY YOURSELF" + RESET)
        print(DIM + f"  attempt {attempt}/{MAX_TRIES}" + RESET + "\n")
        code = code_input("  ENTER 5-LETTER ACCESS CODE > ")
        acc = find_by_code(code)
        if acc:
            access_granted()
            typewriter(f"  >>> WELCOME, {acc['name']}", GREEN, 0.03)
            time.sleep(0.8)
            return acc["name"]
        access_denied()
    print(RED + BOLD + "\n  TOO MANY WRONG CODES. THOMASVPN LOCKED." + RESET)
    time.sleep(2)
    sys.exit(1)


def menu(state, user):
    """Main menu. Returns 'logout' to switch account, or 'exit' to close."""
    while True:
        acc = find_by_name(user)
        if not acc:                     # account was removed
            return "logout"
        user = acc["name"]
        is_admin = acc.get("admin", False)

        banner()
        current = load_state().get("server")
        status = (GREEN + f"CONNECTED  -> {current}") if current else (RED + "NOT CONNECTED")
        role = f"{YELLOW} [ADMIN]{RESET}" if is_admin else ""
        print(f"  ACCOUNT: {CYAN}{user}{RESET}{role}")
        print(f"  STATUS:  {status}{RESET}\n")
        print(BOLD + "  CHOOSE YOUR LOCATION" + RESET)
        print("  ─────────────────────────────────────")
        for i, (name, _) in enumerate(SERVERS, 1):
            print(f"   [{CYAN}{i}{RESET}]  {name}")
        print("  ─────────────────────────────────────")
        print(f"   [{YELLOW}OFF{RESET}]       Disconnect")
        print(f"   [{YELLOW}IP{RESET}]        Check my IP")
        print(f"   [{YELLOW}SETTINGS{RESET}]  Account settings")
        print(f"   [{YELLOW}LOGOUT{RESET}]    Log out / switch user")
        print(f"   [{YELLOW}EXIT{RESET}]      Close THOMASVPN (VPN stays on)")
        if is_admin:
            print("  ── ADMIN ─────────────────────────────")
            print(f"   [{YELLOW}USERS{RESET}]     All users + their codes")
            print(f"   [{YELLOW}ADD{RESET}]       Add a user")
            print(f"   [{YELLOW}DEL{RESET}]       Remove a user")
        print()
        choice = input("  CHOOSE > ").strip().upper()

        if choice.isdigit() and 1 <= int(choice) <= len(SERVERS):
            connect(state, int(choice) - 1)
            pause()
        elif choice == "OFF":
            disconnect()
            pause()
        elif choice == "IP":
            show_ip()
            pause()
        elif choice in ("SETTINGS", "S"):
            user = settings_menu(user)
        elif choice == "LOGOUT":
            typewriter(f"  >>> LOGGED OUT {user}", RED, 0.02)
            time.sleep(0.8)
            return "logout"
        elif choice in ("EXIT", "QUIT", "Q"):
            print(CYAN + "\n  Bye from THOMASVPN!" + RESET)
            time.sleep(0.8)
            return "exit"
        elif is_admin and choice == "USERS":
            list_users()
        elif is_admin and choice == "ADD":
            add_user()
        elif is_admin and choice == "DEL":
            remove_user(user)
        else:
            print(RED + "  Unknown choice." + RESET)
            time.sleep(1)


# ---------- forced updates from GitHub ----------

def _version_tuple(v):
    return tuple(int(x) for x in v.strip().split(".") if x.isdigit())


def _read_setting(source, name):
    import re
    m = re.search(rf'^{name}\s*=\s*"([^"]*)"', source, re.M)
    return m.group(1) if m else None


def check_for_update():
    """Compares this file with the one on GitHub. If GitHub has a higher
    VERSION, the update is downloaded, installed and THOMASVPN restarts.
    There is no way to skip it."""
    if not GITHUB_REPO:
        return
    banner()
    typewriter("  >>> CHECKING FOR UPDATES ...", DIM, 0.02)
    url = (f"https://raw.githubusercontent.com/{GITHUB_REPO}/{GITHUB_BRANCH}/thomasvpn.py"
           f"?t={int(time.time())}")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "thomasvpn-updater",
                                                   "Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=15) as r:
            new_source = r.read().decode("utf-8")
    except Exception as e:
        print(YELLOW + f"  Couldn't check for updates ({e}). Starting anyway." + RESET)
        time.sleep(2)
        return

    remote_version = _read_setting(new_source, "VERSION")
    if not remote_version or _version_tuple(remote_version) <= _version_tuple(VERSION):
        typewriter(f"  >>> UP TO DATE (v{VERSION})", GREEN, 0.02)
        time.sleep(0.6)
        return

    # A newer version exists: the update is required.
    print(RED + BOLD)
    print("  ╔══════════════════════════════════════╗")
    print("  ║          UPDATE  REQUIRED            ║")
    print("  ║" + f"v{VERSION}  ->  v{remote_version}".center(38) + "║")
    print("  ╚══════════════════════════════════════╝" + RESET)
    typewriter("  >>> INSTALLING UPDATE ...", YELLOW, 0.03)

    # Make sure the download is a working Python file before replacing anything
    try:
        compile(new_source, "thomasvpn.py", "exec")
    except SyntaxError:
        fail("The update on GitHub is broken. Ask the admin to fix it.")

    # Keep your own Mullvad account number (the GitHub copy shouldn't contain it)
    if MULLVAD_ACCOUNT and not _read_setting(new_source, "MULLVAD_ACCOUNT"):
        new_source = new_source.replace('MULLVAD_ACCOUNT = ""',
                                        f'MULLVAD_ACCOUNT = "{MULLVAD_ACCOUNT}"', 1)

    me = Path(os.path.abspath(__file__))
    try:
        shutil.copy2(me, me.with_suffix(".py.bak"))      # backup of the old version
        me.write_text(new_source, encoding="utf-8")
    except OSError as e:
        fail(f"Couldn't install the update: {e}")

    typewriter(f"  >>> UPDATED TO v{remote_version}. RESTARTING ...", GREEN, 0.03)
    time.sleep(1.5)
    subprocess.run([sys.executable, str(me)] + sys.argv[1:])
    sys.exit(0)


def main():
    ensure_admin()
    check_for_update()
    STATE_DIR.mkdir(exist_ok=True)
    load_accounts()                     # creates the default users the first time
    state = None
    while True:
        user = login_screen()
        if state is None:
            banner()
            state = auto_login()
            time.sleep(1)
        if menu(state, user) == "exit":
            break


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n  Bye!")
