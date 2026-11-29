"""Rete della parte Server su Windows: controlli (sola lettura) e regole del firewall.

Controlli. Spiegano all'amministratore perche' i client della rete non raggiungono Germano, anche su Windows Server
e sulle macchine virtuali: rete classificata come «Pubblica», regole del firewall mancanti, disattivate o per un altro
programma, criteri di gruppo che ignorano le regole locali. Una sola interrogazione di PowerShell (circa 2 secondi)
in un thread separato, ripetuta al massimo ogni 2 minuti.

Regole del firewall (2.00, rilievi INT-13 e INT-14). Fino alla 1.10 l'installer creava SEMPRE, con i permessi di
amministratore, una regola per `python.exe` valida su TUTTE le porte, anche per chi usava Germano solo su questo
computer. Ora:
- l'installer non crea regole e non chiede permessi;
- le regole nascono solo quando si attiva la modalita' Server, e sono due, limitate al programma di QUESTA
  installazione e alle sole porte usate: TCP della Dashboard/API (8181) e UDP del rilevamento (8182), solo sulle reti
  private e di dominio;
- i permessi di amministratore si chiedono per il solo `netsh.exe` di Windows (un'unica richiesta UAC), con i comandi
  passati come argomenti: nessun file scrivibile dall'utente viene eseguito con privilegi elevati;
- la regola ampia delle versioni precedenti viene tolta nella stessa operazione.
"""
import json
import os
import subprocess
import sys
import threading
import time

RULE = "Germano AI (Server LAN)"                 # regola ampia delle versioni fino alla 1.10 (tutte le porte)
RULE_TCP = "Germano AI Server (TCP)"
RULE_UDP = "Germano AI Server (UDP)"
LEGACY_RULES = (RULE, "Germano AI HTTP (8181)", "Germano AI Discovery (UDP 8182)", "Germano AI Python Runtime")
TTL = 120.0
_NAMES = "','".join((RULE, RULE_TCP, RULE_UDP))
_PS = (r"[Console]::OutputEncoding=[Text.Encoding]::UTF8; $ErrorActionPreference='SilentlyContinue'; "
       r"$p=@(Get-NetConnectionProfile|Select-Object InterfaceAlias,NetworkCategory); "
       r"$f=@(Get-NetFirewallProfile -PolicyStore ActiveStore|Select-Object Name,Enabled,AllowLocalFirewallRules); "
       r"$r=@(Get-NetFirewallRule -DisplayName '" + _NAMES + r"'|ForEach-Object{$pf=($_|Get-NetFirewallPortFilter);"
       r"[pscustomobject]@{Name=[string]$_.DisplayName;Enabled=[string]$_.Enabled;"
       r"Direction=[string]$_.Direction;Action=[string]$_.Action;Profile=[string]$_.Profile;"
       r"Protocol=[string]$pf.Protocol;LocalPort=[string]$pf.LocalPort;"
       r"Program=($_|Get-NetFirewallApplicationFilter).Program}}); "
       r"@{profiles=$p;firewall=$f;rules=$r}|ConvertTo-Json -Depth 4 -Compress")
_lock = threading.Lock()
_state = {"time": 0.0, "running": False, "warnings": None}


def query():
    """Stato di reti e firewall da PowerShell (dict), o None se non disponibile."""
    exe = os.path.join(os.environ.get("SystemRoot") or r"C:\Windows", "System32", "WindowsPowerShell", "v1.0",
                       "powershell.exe")
    r = subprocess.run([exe, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", _PS],
                       capture_output=True, timeout=45, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    text = (r.stdout or b"").decode("utf-8", errors="replace").strip()
    return json.loads(text) if text.startswith("{") else None


def _same_program(a, b):
    def norm(p):
        return os.path.normcase(os.path.abspath(os.path.expandvars(str(p or "").strip().strip('"'))))
    return bool(a and b) and norm(a) == norm(b)


def _active(rule, program):
    return (rule.get("Enabled") == "True" and rule.get("Action") == "Allow"
            and rule.get("Direction", "Inbound") == "Inbound" and _same_program(rule.get("Program"), program))


def rules_state(data, program, port, discovery_port):
    """{"restricted": bool, "broad": bool}: le due regole limitate alle porte ci sono; c'e' ancora la regola ampia."""
    rules = (data or {}).get("rules") or []
    if isinstance(rules, dict):
        rules = [rules]
    tcp = any(r.get("Name") == RULE_TCP and _active(r, program) and str(r.get("Protocol")).upper() == "TCP"
              and str(r.get("LocalPort")) == str(port) for r in rules)
    udp = any(r.get("Name") == RULE_UDP and _active(r, program) and str(r.get("Protocol")).upper() == "UDP"
              and str(r.get("LocalPort")) == str(discovery_port) for r in rules)
    broad = any(r.get("Name") == RULE and r.get("Enabled") == "True" for r in rules)
    return {"restricted": tcp and udp, "broad": broad, "any": bool(rules)}


def firewall_commands(program, port=8181, discovery_port=8182, remove=False):
    """Argomenti di netsh (uno per comando): tolgono le regole di Germano, comprese quelle delle versioni precedenti,
    e - se remove=False - creano le due regole limitate a programma e porta."""
    port, discovery_port = int(port), int(discovery_port)
    if not (1 <= port <= 65535 and 1 <= discovery_port <= 65535) or '"' in str(program) or "&" in str(program):
        raise ValueError("porte o percorso del programma non validi")
    cmds = [f'advfirewall firewall delete rule name="{name}"' for name in (RULE_TCP, RULE_UDP) + LEGACY_RULES]
    if not remove:
        common = f'dir=in action=allow program="{program}" enable=yes profile=private,domain'
        cmds.append(f'advfirewall firewall add rule name="{RULE_TCP}" {common} protocol=TCP localport={port}')
        cmds.append(f'advfirewall firewall add rule name="{RULE_UDP}" {common} protocol=UDP localport={discovery_port}')
    return cmds


def run_elevated_netsh(commands, timeout=120):
    """Esegue i comandi netsh con i permessi di amministratore: UNA richiesta UAC per l'interprete dei comandi di
    Windows (System32), che riceve tutto come argomenti. Restituisce (codice di uscita | None, messaggio)."""
    if os.name != "nt":
        return None, "solo Windows"
    import ctypes
    from ctypes import wintypes
    system32 = os.path.join(os.environ.get("SystemRoot") or r"C:\Windows", "System32")
    netsh = os.path.join(system32, "netsh.exe")
    chain = " & ".join(f'"{netsh}" {c}' for c in commands)

    class SHELLEXECUTEINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("fMask", ctypes.c_ulong), ("hwnd", wintypes.HWND),
                    ("lpVerb", wintypes.LPCWSTR), ("lpFile", wintypes.LPCWSTR), ("lpParameters", wintypes.LPCWSTR),
                    ("lpDirectory", wintypes.LPCWSTR), ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE),
                    ("lpIDList", ctypes.c_void_p), ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY),
                    ("dwHotKey", wintypes.DWORD), ("hIcon", wintypes.HANDLE), ("hProcess", wintypes.HANDLE)]

    info = SHELLEXECUTEINFO()
    info.cbSize = ctypes.sizeof(info)
    info.fMask = 0x00000040                                  # SEE_MASK_NOCLOSEPROCESS
    info.lpVerb = "runas"
    info.lpFile = os.path.join(system32, "cmd.exe")
    info.lpParameters = f'/d /c "{chain}"'
    info.lpDirectory = system32
    info.nShow = 0                                           # SW_HIDE
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    if not shell32.ShellExecuteExW(ctypes.byref(info)):
        err = ctypes.get_last_error()
        return None, "richiesta dei permessi rifiutata" if err == 1223 else f"avvio non riuscito (errore {err})"
    try:
        kernel32.WaitForSingleObject(wintypes.HANDLE(info.hProcess), int(timeout * 1000))
        code = wintypes.DWORD()
        kernel32.GetExitCodeProcess(wintypes.HANDLE(info.hProcess), ctypes.byref(code))
        return int(code.value), ""
    finally:
        kernel32.CloseHandle(wintypes.HANDLE(info.hProcess))


def apply_firewall(program=None, port=8181, discovery_port=8182, remove=False):
    """Crea (o toglie) le regole del firewall della parte Server. Restituisce {"ok", "message", "state"}."""
    if os.name != "nt":
        return {"ok": True, "message": "", "state": {}}
    program = program or sys.executable
    code, msg = run_elevated_netsh(firewall_commands(program, port, discovery_port, remove))
    with _lock:
        _state["time"] = 0.0                                 # il prossimo controllo rilegge lo stato
    try:
        state = rules_state(query(), program, port, discovery_port)
    except Exception:
        state = {}
    ok = (not state.get("any")) if remove else bool(state.get("restricted"))
    return {"ok": ok, "message": msg or ("" if ok else f"netsh ha restituito il codice {code}"), "state": state}


def analyze(data, program, installed, port, discovery_port):
    """Avvisi [{code, it, en, command}] dai dati di query()."""
    out = []
    for p in (data or {}).get("profiles") or []:
        if p.get("NetworkCategory") == 0:
            alias = str(p.get("InterfaceAlias") or "?").replace("\r", "").replace("\n", "")
            alias_ps = alias.replace("'", "''")
            out.append({
                "code": "public_network",
                "it": f"La rete «{alias}» è classificata come Pubblica: Windows blocca i computer della rete (le regole "
                      "di Germano valgono per le reti private e di dominio, come scelto per la sicurezza). Se è la rete "
                      "dell'ufficio impostala come Privata, da PowerShell come amministratore:",
                "en": f"The «{alias}» network is classified as Public: Windows blocks the network computers (Germano's "
                      "rules apply to private and domain networks, by design). If it is the office network set it to "
                      "Private, from PowerShell as administrator:",
                "command": f"Set-NetConnectionProfile -InterfaceAlias '{alias_ps}' -NetworkCategory Private"})
    state = rules_state(data, program, port, discovery_port)
    if installed and not state["restricted"]:
        cmds = "\n".join("netsh " + c for c in firewall_commands(program, port, discovery_port)[-2:])
        if state["broad"]:
            out.append({
                "code": "firewall_legacy", "fix": "firewall",
                "it": f"È ancora attiva la regola del firewall delle versioni precedenti («{RULE}»), valida su tutte le "
                      f"porte. Premi «Sistema il firewall» per sostituirla con due regole limitate alle porte {port}/TCP "
                      f"e {discovery_port}/UDP (Windows chiede i permessi di amministratore per netsh), oppure:",
                "en": f"The firewall rule of the previous versions («{RULE}»), valid on every port, is still active. "
                      f"Press «Fix the firewall» to replace it with two rules limited to ports {port}/TCP and "
                      f"{discovery_port}/UDP (Windows asks administrator permission for netsh), or:",
                "command": cmds})
        else:
            out.append({
                "code": "firewall_rule", "fix": "firewall",
                "it": f"Mancano le regole del firewall per la modalità Server ({port}/TCP e {discovery_port}/UDP): i "
                      "computer della rete non raggiungono Germano. Premi «Sistema il firewall» (Windows chiede i "
                      "permessi di amministratore per netsh), oppure da un prompt dei comandi come amministratore:",
                "en": f"The firewall rules for Server mode ({port}/TCP and {discovery_port}/UDP) are missing: the "
                      "network computers cannot reach Germano. Press «Fix the firewall» (Windows asks administrator "
                      "permission for netsh), or from a command prompt as administrator:",
                "command": cmds})
    for fw in (data or {}).get("firewall") or []:
        if fw.get("Enabled") == 1 and fw.get("AllowLocalFirewallRules") == 0 and fw.get("Name") in ("Domain", "Private"):
            name = {"Domain": ("Dominio", "Domain"), "Private": ("Privata", "Private")}[fw["Name"]]
            out.append({
                "code": "gpo_local_rules",
                "it": f"I criteri di gruppo ignorano le regole locali del firewall (profilo {name[0]}): l'amministratore "
                      f"di dominio deve consentire {program} (TCP {port} e UDP {discovery_port}) con un criterio.",
                "en": f"Group Policy ignores local firewall rules ({name[1]} profile): the domain administrator must "
                      f"allow {program} (TCP {port} and UDP {discovery_port}) with a policy.",
                "command": ""})
    return out


def warnings(program=None, installed=False, port=8181, discovery_port=8182, wait=False):
    """Ultimi avvisi noti (lista) o None se il primo controllo e' ancora in corso. Su Windows avvia un controllo in
    background quando i dati hanno piu' di TTL secondi; altrove restituisce sempre []."""
    if os.name != "nt":
        return []
    program = program or sys.executable
    with _lock:
        stale = time.time() - _state["time"] > TTL
        start = stale and not _state["running"]
        if start:
            _state["running"] = True
    if start:
        def run():
            try:
                data = query()
                res = analyze(data, program, installed, port, discovery_port) if data is not None else []
            except Exception:
                res = []
            with _lock:
                _state.update(time=time.time(), running=False, warnings=res)
        t = threading.Thread(target=run, name="germano-netcheck", daemon=True)
        t.start()
        if wait:
            t.join(60)
    with _lock:
        return _state["warnings"]
