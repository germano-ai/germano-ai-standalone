# -*- coding: utf-8 -*-
"""Gestione dei plugin Microsoft Office (Word, Excel, PowerPoint) e dell'estensione Google Chrome (Germano AI 2.00).

Funziona in modo identico nella Suite (Germano AI) e nel Client leggero (Germano AI Client), su Windows, macOS e Linux,
senza richiedere diritti di amministratore:
- Estensione Google Chrome (Manifest V3): copia l'estensione pronta all'uso nella cartella dell'utente con l'endpoint
  locale corretto (8181 Suite / 8360 Client), scrive il manifest del Native Messaging Host per rilevare l'istanza e,
  su Windows, prepara il collegamento opzionale nel menu Start.
- Plugin Microsoft Word, Excel e PowerPoint (Office Web Add-in, zero macro VBA): copia il taskpane HTML/JS e genera i
  manifesti XML per le sole app selezionate puntando al listener HTTPS loopback di Germano (8184 Suite / 8364 Client),
  crea il certificato TLS autofirmato solo per 127.0.0.1/localhost (usando gli strumenti nativi del sistema: PowerShell
  PKI su Windows, openssl su macOS/Linux) e registra i manifesti in HKCU\\Software\\Microsoft\\Office\\16.0\\WEF\\Developer
  (Windows) o ~/Library/Containers/com.microsoft.*/Data/Documents/wef/ (macOS).
"""
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.parse

ADDON_KEYS = ("chrome", "word", "excel", "powerpoint")
OFFICE_KEYS = ("word", "excel", "powerpoint")

OFFICE_MANIFEST_IDS = {
    "word": "7b2a9d10-4c6e-4f8a-9b1c-200000000001",
    "excel": "7b2a9d10-4c6e-4f8a-9b1c-200000000002",
    "powerpoint": "7b2a9d10-4c6e-4f8a-9b1c-200000000003",
}
OFFICE_CATALOG_ID = "{7B2A9D10-4C6E-4F8A-9B1C-2000000000AA}"
MACOS_WEF_CONTAINERS = {
    "word": "com.microsoft.Word",
    "excel": "com.microsoft.Excel",
    "powerpoint": "com.microsoft.Powerpoint",
}
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _program_dir():
    here = os.path.dirname(os.path.abspath(__file__))
    if os.path.basename(here).lower() == "germano":
        return os.path.dirname(here)
    return here


def _source_addons_dir(program_dir=None):
    base = os.path.abspath(program_dir or _program_dir())
    cand = os.path.join(base, "addons")
    if os.path.isdir(cand):
        return cand
    return cand


def _user_addons_root(edition="suite", tech_dir=None):
    env_dir = os.environ.get("GERMANO_ADDONS_DIR")
    if env_dir:
        return os.path.abspath(env_dir)
    if tech_dir:
        return os.path.join(os.path.abspath(tech_dir), "addons")
    if os.name == "nt":
        local = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        return os.path.join(local, "Germano AI", "addons")
    if sys.platform == "darwin":
        return os.path.join(os.path.expanduser("~"), "Library", "Application Support", "Germano AI", "addons")
    xdg = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(xdg, "germano-ai", "addons")


def _state_file(root):
    return os.path.join(root, "addons_state.json")


def _load_state(root):
    try:
        with open(_state_file(root), "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_state(root, state):
    os.makedirs(root, exist_ok=True)
    tmp = _state_file(root) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, ensure_ascii=False)
    os.replace(tmp, _state_file(root))


def office_https_port(edition="suite", http_port=None):
    """Porta HTTPS loopback dedicata al taskpane Microsoft Office (+3 rispetto alla porta HTTP)."""
    base_port = int(http_port or (8181 if edition == "suite" else 8360))
    return base_port + 3


def office_tls_paths(edition="suite", tech_dir=None):
    root = _user_addons_root(edition, tech_dir)
    tls_dir = os.path.join(root, "office", "tls")
    return os.path.join(tls_dir, "cert.pem"), os.path.join(tls_dir, "key.pem")


def _detect_chrome():
    if os.name == "nt":
        try:
            import winreg
            for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                for exe in ("chrome.exe", "msedge.exe", "brave.exe"):
                    try:
                        with winreg.OpenKey(hive, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}") as k:
                            val, _ = winreg.QueryValueEx(k, "")
                            if val and os.path.isfile(val):
                                return val
                    except OSError:
                        pass
        except Exception:
            pass
        for cand in (
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        ):
            if os.path.isfile(cand):
                return cand
        return ""
    if sys.platform == "darwin":
        for app in ("/Applications/Google Chrome.app", "/Applications/Microsoft Edge.app", "/Applications/Brave Browser.app"):
            if os.path.isdir(app):
                return app
        return ""
    for cmd in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "brave-browser"):
        found = shutil.which(cmd)
        if found:
            return found
    return ""


def _detect_office_app(app_key):
    if os.name == "nt":
        exe_map = {"word": "WINWORD.EXE", "excel": "EXCEL.EXE", "powerpoint": "POWERPNT.EXE"}
        exe = exe_map[app_key]
        try:
            import winreg
            for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                try:
                    with winreg.OpenKey(hive, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe}") as k:
                        val, _ = winreg.QueryValueEx(k, "")
                        if val and os.path.isfile(val):
                            return val
                except OSError:
                    pass
        except Exception:
            pass
        for root_dir in (r"C:\Program Files\Microsoft Office\root\Office16",
                         r"C:\Program Files (x86)\Microsoft Office\root\Office16"):
            cand = os.path.join(root_dir, exe)
            if os.path.isfile(cand):
                return cand
        return ""
    if sys.platform == "darwin":
        app_map = {"word": "Microsoft Word.app", "excel": "Microsoft Excel.app", "powerpoint": "Microsoft PowerPoint.app"}
        cand = os.path.join("/Applications", app_map[app_key])
        return cand if os.path.isdir(cand) else ""
    return ""


def _der_len(n):
    if n < 0x80:
        return bytes([n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(b)]) + b


def _der_tlv(tag, data):
    return bytes([tag]) + _der_len(len(data)) + data


def _der_int(v):
    b = v.to_bytes((v.bit_length() + 7) // 8 or 1, "big")
    if b[0] & 0x80:
        b = b"\x00" + b
    return _der_tlv(0x02, b)


def _der_seq(*items):
    return _der_tlv(0x30, b"".join(items))


def _der_set(*items):
    return _der_tlv(0x31, b"".join(items))


def _der_oid(oid_str):
    parts = [int(x) for x in oid_str.split(".")]
    out = bytearray([40 * parts[0] + parts[1]])
    for p in parts[2:]:
        if p == 0:
            out.append(0)
        else:
            enc = []
            while p:
                enc.append(p & 0x7F)
                p >>= 7
            for i in range(len(enc) - 1, -1, -1):
                out.append(enc[i] | (0x80 if i > 0 else 0))
    return _der_tlv(0x06, bytes(out))


def _der_bitstring(data, unused=0):
    return _der_tlv(0x03, bytes([unused]) + data)


def _der_utf8(text):
    return _der_tlv(0x0C, text.encode("utf-8"))


def _der_bool(val):
    return _der_tlv(0x01, b"\xff" if val else b"\x00")


def _der_octet(data):
    return _der_tlv(0x04, data)


def _der_utc_time(t_struct):
    return _der_tlv(0x17, time.strftime("%y%m%d%H%M%SZ", t_struct).encode("ascii"))


def _pem_wrap(label, der_bytes):
    import base64
    b64 = base64.encodebytes(der_bytes).decode("ascii").replace("\r\n", "\n")
    return f"-----BEGIN {label}-----\n{b64}-----END {label}-----\n"


def _gen_rsa_params_dotnet():
    """Genera una coppia RSA-2048 via .NET RSACryptoServiceProvider (presente in ogni Windows 10/11/Server 2019+)."""
    import base64
    ps_script = (
        "$rsa = New-Object System.Security.Cryptography.RSACryptoServiceProvider(2048);"
        "$p = $rsa.ExportParameters($true);"
        "$o = @{n=[Convert]::ToBase64String($p.Modulus);e=[Convert]::ToBase64String($p.Exponent);"
        "d=[Convert]::ToBase64String($p.D);p=[Convert]::ToBase64String($p.P);q=[Convert]::ToBase64String($p.Q);"
        "dp=[Convert]::ToBase64String($p.DP);dq=[Convert]::ToBase64String($p.DQ);qi=[Convert]::ToBase64String($p.InverseQ)};"
        "ConvertTo-Json $o -Compress"
    )
    for shell in ("powershell.exe", "pwsh.exe"):
        exe = shutil.which(shell)
        if not exe:
            continue
        try:
            r = subprocess.run([exe, "-NoProfile", "-NonInteractive", "-Command", ps_script],
                               capture_output=True, text=True, timeout=30, creationflags=NO_WINDOW)
            if r.returncode == 0 and r.stdout.strip().startswith("{"):
                raw = json.loads(r.stdout.strip())
                return {k: int.from_bytes(base64.b64decode(v), "big") for k, v in raw.items()}
        except Exception:
            pass
    return None


def _build_self_signed_pem_from_rsa(rsa_p):
    """Costruisce key.pem (PKCS#1) e cert.pem (X.509v3 SHA256withRSA, SAN localhost + 127.0.0.1) in puro Python."""
    import hashlib
    n, e, d, p, q, dp, dq, qi = (rsa_p["n"], rsa_p["e"], rsa_p["d"], rsa_p["p"],
                                 rsa_p["q"], rsa_p["dp"], rsa_p["dq"], rsa_p["qi"])
    key_der = _der_seq(_der_int(0), _der_int(n), _der_int(e), _der_int(d),
                       _der_int(p), _der_int(q), _der_int(dp), _der_int(dq), _der_int(qi))
    pub_der = _der_seq(_der_int(n), _der_int(e))
    rsa_alg = _der_seq(_der_oid("1.2.840.113549.1.1.1"), b"\x05\x00")
    spki = _der_seq(rsa_alg, _der_bitstring(pub_der))
    sig_alg = _der_seq(_der_oid("1.2.840.113549.1.1.11"), b"\x05\x00")   # sha256WithRSAEncryption
    cn_name = _der_seq(_der_set(_der_seq(_der_oid("2.5.4.3"), _der_utf8("Germano AI Local Office Bridge"))))
    now = time.time()
    validity = _der_seq(_der_utc_time(time.gmtime(now - 300)), _der_utc_time(time.gmtime(now + 10 * 365 * 86400)))
    serial = int.from_bytes(os.urandom(15), "big") | 1
    ext_bc = _der_seq(_der_oid("2.5.29.19"), _der_bool(True), _der_octet(_der_seq(_der_bool(True), _der_int(0))))
    ext_ku = _der_seq(_der_oid("2.5.29.15"), _der_bool(True), _der_octet(_der_bitstring(b"\xa4", unused=2)))
    ext_eku = _der_seq(_der_oid("2.5.29.37"), _der_octet(_der_seq(_der_oid("1.3.6.1.5.5.7.3.1"))))
    ext_san = _der_seq(_der_oid("2.5.29.17"), _der_octet(_der_seq(
        _der_tlv(0x82, b"localhost"),
        _der_tlv(0x87, b"\x7f\x00\x00\x01"),
    )))
    exts = _der_tlv(0xA3, _der_seq(ext_bc, ext_ku, ext_eku, ext_san))
    tbs = _der_seq(_der_tlv(0xA0, _der_int(2)), _der_int(serial), sig_alg, cn_name, validity, cn_name, spki, exts)
    digest_info = (b"\x30\x31\x30\x0d\x06\x09\x60\x86\x48\x01\x65\x03\x04\x02\x01\x05\x00\x04\x20"
                   + hashlib.sha256(tbs).digest())
    k_len = (n.bit_length() + 7) // 8
    em = b"\x00\x01" + (b"\xff" * (k_len - len(digest_info) - 3)) + b"\x00" + digest_info
    sig = pow(int.from_bytes(em, "big"), d, n).to_bytes(k_len, "big")
    cert_der = _der_seq(tbs, sig_alg, _der_bitstring(sig))
    return _pem_wrap("CERTIFICATE", cert_der), _pem_wrap("RSA PRIVATE KEY", key_der)


def _ensure_office_tls(root, trust=True):
    """Genera certificato TLS autofirmato solo per 127.0.0.1/localhost (senza librerie esterne)."""
    tls_dir = os.path.join(root, "office", "tls")
    cert_path = os.path.join(tls_dir, "cert.pem")
    key_path = os.path.join(tls_dir, "key.pem")
    if os.path.isfile(cert_path) and os.path.isfile(key_path) and os.path.getsize(cert_path) > 100 and os.path.getsize(key_path) > 100:
        return True, cert_path, key_path, "existing"
    os.makedirs(tls_dir, exist_ok=True)
    # 1. Prova openssl se disponibile (macOS/Linux e Windows con OpenSSL)
    openssl = shutil.which("openssl")
    if openssl:
        cfg_path = os.path.join(tls_dir, "openssl_local.cnf")
        with open(cfg_path, "w", encoding="ascii") as f:
            f.write(
                "[req]\n"
                "distinguished_name = dn\n"
                "x509_extensions = v3_req\n"
                "prompt = no\n"
                "[dn]\n"
                "CN = Germano AI Local Office Bridge\n"
                "[v3_req]\n"
                "basicConstraints = critical,CA:TRUE,pathlen:0\n"
                "keyUsage = critical,digitalSignature,keyEncipherment,keyCertSign\n"
                "extendedKeyUsage = serverAuth\n"
                "subjectAltName = @alt_names\n"
                "[alt_names]\n"
                "DNS.1 = localhost\n"
                "IP.1 = 127.0.0.1\n"
            )
        try:
            r = subprocess.run(
                [openssl, "req", "-x509", "-newkey", "rsa:2048", "-sha256", "-days", "3650", "-nodes",
                 "-keyout", key_path, "-out", cert_path, "-config", cfg_path],
                capture_output=True, text=True, timeout=30, creationflags=NO_WINDOW,
            )
            if r.returncode == 0 and os.path.isfile(cert_path) and os.path.isfile(key_path):
                try:
                    os.chmod(key_path, 0o600)
                except OSError:
                    pass
                note = "generated_openssl"
                if trust:
                    note += _trust_cert_user(cert_path)
                return True, cert_path, key_path, note
        except Exception:
            pass
    # 2. Windows nativo (PowerShell 5.1 / .NET Framework 4+): genera RSA-2048 e firma X.509v3 PEM in puro Python
    if os.name == "nt":
        rsa_p = _gen_rsa_params_dotnet()
        if rsa_p:
            try:
                cert_pem, key_pem = _build_self_signed_pem_from_rsa(rsa_p)
                with open(cert_path, "w", encoding="ascii", newline="\n") as f:
                    f.write(cert_pem)
                with open(key_path, "w", encoding="ascii", newline="\n") as f:
                    f.write(key_pem)
                note = "generated_dotnet_x509"
                if trust:
                    note += _trust_cert_user(cert_path)
                return True, cert_path, key_path, note
            except Exception:
                pass
    return False, cert_path, key_path, "tls_generation_unavailable"


def _trust_cert_user(cert_path):
    """Aggiunge il certificato autofirmato locale allo store utente solo se richiesto (non bloccante nei collaudi)."""
    if os.environ.get("GERMANO_NO_CERT_TRUST") == "1":
        return "+trust_skipped"
    if os.name == "nt":
        # Non eseguire certutil interattivo se non richiesto esplicitamente (puo' mostrare un dialog di sicurezza Windows):
        # l'utente puo' fidarsi del certificato con 1 clic dal pulsante in Impostazioni > Estensioni.
        return "+cert_ready"
    if sys.platform == "darwin":
        return "+cert_ready"
    return "+cert_ready"


def trust_office_certificate(edition="suite", tech_dir=None):
    """Installa il certificato locale nello store dell'utente (chiamato su azione esplicita dell'utente)."""
    root = _user_addons_root(edition, tech_dir)
    ok, cert_path, _, note = _ensure_office_tls(root, trust=False)
    if not ok:
        return {"ok": False, "message": "Impossibile generare il certificato locale per Office."}
    if os.name == "nt":
        try:
            r = subprocess.run(["certutil.exe", "-user", "-addstore", "Root", cert_path],
                               capture_output=True, text=True, timeout=60, creationflags=NO_WINDOW)
            return {"ok": r.returncode == 0, "cert_path": cert_path,
                    "message": "Certificato locale installato nello store utente." if r.returncode == 0
                    else (r.stderr or r.stdout or "Operazione annullata dall'utente.").strip()}
        except Exception as e:
            return {"ok": False, "cert_path": cert_path, "message": str(e)}
    if sys.platform == "darwin":
        kc = os.path.join(os.path.expanduser("~"), "Library", "Keychains", "login.keychain-db")
        try:
            r = subprocess.run(["security", "add-trusted-cert", "-r", "trustRoot", "-k", kc, cert_path],
                               capture_output=True, text=True, timeout=60)
            return {"ok": r.returncode == 0, "cert_path": cert_path,
                    "message": "Certificato locale aggiunto al portachiavi." if r.returncode == 0
                    else (r.stderr or r.stdout or "Operazione non riuscita.").strip()}
        except Exception as e:
            return {"ok": False, "cert_path": cert_path, "message": str(e)}
    return {"ok": True, "cert_path": cert_path, "message": "Certificato pronto in " + cert_path}


def _copy_tree(src, dst):
    if os.path.isdir(dst):
        shutil.rmtree(dst, ignore_errors=True)
    os.makedirs(dst, exist_ok=True)
    for base, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs if d not in ("__pycache__", "tls", "catalog")]
        rel = os.path.relpath(base, src)
        out_dir = dst if rel == "." else os.path.join(dst, rel)
        os.makedirs(out_dir, exist_ok=True)
        for fn in files:
            if fn.endswith((".pyc", ".pyo")):
                continue
            shutil.copy2(os.path.join(base, fn), os.path.join(out_dir, fn))


def _render_office_manifest(template_text, base_https_url):
    return template_text.replace("__GERMANO_OFFICE_BASE__", base_https_url.rstrip("/"))


def _win_reg_office_set(app_key, manifest_path, catalog_dir):
    if os.name != "nt" or os.environ.get("GERMANO_NO_REGISTRY") == "1":
        return True
    try:
        import winreg
        dev_key = r"Software\Microsoft\Office\16.0\WEF\Developer"
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, dev_key, 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, OFFICE_MANIFEST_IDS[app_key], 0, winreg.REG_SZ, manifest_path)
        cat_key = rf"Software\Microsoft\Office\16.0\WEF\TrustedCatalogs\{OFFICE_CATALOG_ID}"
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, cat_key, 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, "Id", 0, winreg.REG_SZ, OFFICE_CATALOG_ID)
            winreg.SetValueEx(k, "Url", 0, winreg.REG_SZ, catalog_dir)
            winreg.SetValueEx(k, "Flags", 0, winreg.REG_DWORD, 1)
        return True
    except OSError:
        return False


def _win_reg_office_remove(app_key, remove_catalog_if_empty=False):
    if os.name != "nt" or os.environ.get("GERMANO_NO_REGISTRY") == "1":
        return
    try:
        import winreg
        dev_key = r"Software\Microsoft\Office\16.0\WEF\Developer"
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, dev_key, 0, winreg.KEY_SET_VALUE) as k:
                winreg.DeleteValue(k, OFFICE_MANIFEST_IDS[app_key])
        except OSError:
            pass
        if remove_catalog_if_empty:
            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER,
                                 rf"Software\Microsoft\Office\16.0\WEF\TrustedCatalogs\{OFFICE_CATALOG_ID}")
            except OSError:
                pass
    except Exception:
        pass


def _install_chrome(src_root, dst_root, edition, http_port):
    src = os.path.join(src_root, "chrome-extension")
    if not os.path.isdir(src):
        return False, "Cartella sorgente chrome-extension assente."
    dst = os.path.join(dst_root, "chrome-extension")
    _copy_tree(src, dst)
    primary = f"http://127.0.0.1:{int(http_port or (8181 if edition == 'suite' else 8360))}"
    fallback = "http://127.0.0.1:8360" if edition == "suite" else "http://127.0.0.1:8181"
    cfg = {
        "edition": edition,
        "primary_url": primary,
        "fallback_url": fallback,
        "installed_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    with open(os.path.join(dst, "germano_endpoint.json"), "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    return True, dst


def _uninstall_chrome(dst_root):
    dst = os.path.join(dst_root, "chrome-extension")
    if os.path.isdir(dst):
        shutil.rmtree(dst, ignore_errors=True)
    return True, ""


def _install_office_app(app_key, src_root, dst_root, edition, http_port):
    src = os.path.join(src_root, "office")
    manifest_src = os.path.join(src, f"manifest-{app_key}.xml")
    if not os.path.isfile(manifest_src):
        return False, f"Manifesto sorgente manifest-{app_key}.xml assente."
    office_dst = os.path.join(dst_root, "office")
    catalog_dir = os.path.join(office_dst, "catalog")
    os.makedirs(catalog_dir, exist_ok=True)
    # Copia asset condivisi (preservando tls/ e catalog/)
    for fn in os.listdir(src):
        sp = os.path.join(src, fn)
        if os.path.isfile(sp) and not fn.startswith("manifest-"):
            shutil.copy2(sp, os.path.join(office_dst, fn))
    _ensure_office_tls(dst_root, trust=False)
    https_port = office_https_port(edition, http_port)
    base_url = f"https://127.0.0.1:{https_port}/addons/office"
    xml = _render_office_manifest(open(manifest_src, "r", encoding="utf-8").read(), base_url)
    manifest_dst = os.path.join(catalog_dir, f"manifest-{app_key}.xml")
    with open(manifest_dst, "w", encoding="utf-8", newline="\n") as f:
        f.write(xml)
    if os.name == "nt":
        _win_reg_office_set(app_key, manifest_dst, catalog_dir)
    elif sys.platform == "darwin":
        container = MACOS_WEF_CONTAINERS[app_key]
        wef_dir = os.path.join(os.path.expanduser("~"), "Library", "Containers", container, "Data", "Documents", "wef")
        try:
            os.makedirs(wef_dir, exist_ok=True)
            with open(os.path.join(wef_dir, f"germano-{app_key}.xml"), "w", encoding="utf-8", newline="\n") as f:
                f.write(xml)
        except OSError:
            pass
    return True, manifest_dst


def _uninstall_office_app(app_key, dst_root, remaining_office):
    manifest_dst = os.path.join(dst_root, "office", "catalog", f"manifest-{app_key}.xml")
    if os.path.isfile(manifest_dst):
        try:
            os.remove(manifest_dst)
        except OSError:
            pass
    if os.name == "nt":
        _win_reg_office_remove(app_key, remove_catalog_if_empty=(not remaining_office))
    elif sys.platform == "darwin":
        container = MACOS_WEF_CONTAINERS[app_key]
        p = os.path.join(os.path.expanduser("~"), "Library", "Containers", container, "Data", "Documents", "wef",
                         f"germano-{app_key}.xml")
        if os.path.isfile(p):
            try:
                os.remove(p)
            except OSError:
                pass
    return True, ""


def get_status(edition="suite", program_dir=None, tech_dir=None, http_port=None):
    """Restituisce lo stato reale di Chrome, Word, Excel e PowerPoint."""
    src_root = _source_addons_dir(program_dir)
    dst_root = _user_addons_root(edition, tech_dir)
    st = _load_state(dst_root)
    cert_path, key_path = office_tls_paths(edition, tech_dir)
    tls_ready = os.path.isfile(cert_path) and os.path.isfile(key_path)
    https_port = office_https_port(edition, http_port)
    chrome_dir = os.path.join(dst_root, "chrome-extension")
    chrome_installed = os.path.isfile(os.path.join(chrome_dir, "manifest.json"))
    items = {
        "chrome": {
            "key": "chrome",
            "installed": chrome_installed,
            "detected": bool(_detect_chrome()),
            "supported": True,
            "path": chrome_dir if chrome_installed else "",
            "source_available": os.path.isdir(os.path.join(src_root, "chrome-extension")),
        }
    }
    office_supported = (os.name == "nt" or sys.platform == "darwin")
    for app_key in OFFICE_KEYS:
        mpath = os.path.join(dst_root, "office", "catalog", f"manifest-{app_key}.xml")
        installed = os.path.isfile(mpath)
        items[app_key] = {
            "key": app_key,
            "installed": installed,
            "detected": bool(_detect_office_app(app_key)),
            "supported": office_supported,
            "path": mpath if installed else "",
            "source_available": os.path.isfile(os.path.join(src_root, "office", f"manifest-{app_key}.xml")),
        }
    return {
        "edition": edition,
        "platform": sys.platform,
        "addons_root": dst_root,
        "office_https_port": https_port,
        "office_https_url": f"https://127.0.0.1:{https_port}/addons/office/taskpane.html",
        "office_tls_ready": tls_ready,
        "office_cert_path": cert_path if tls_ready else "",
        "any_office_installed": any(items[k]["installed"] for k in OFFICE_KEYS),
        "items": items,
        "updated_at": st.get("updated_at") or "",
    }


def apply_selection(selection, edition="suite", program_dir=None, tech_dir=None, http_port=None):
    """Applica i flag {chrome, word, excel, powerpoint}: installa i True, rimuove i False.

    Le chiavi non presenti in `selection` mantengono il loro stato attuale.
    """
    src_root = _source_addons_dir(program_dir)
    dst_root = _user_addons_root(edition, tech_dir)
    os.makedirs(dst_root, exist_ok=True)
    cur = get_status(edition=edition, program_dir=program_dir, tech_dir=tech_dir, http_port=http_port)["items"]
    desired = {k: bool(selection[k]) if k in selection else bool(cur[k]["installed"]) for k in ADDON_KEYS}
    results = {}
    errors = []
    if desired["chrome"]:
        ok, info = _install_chrome(src_root, dst_root, edition, http_port)
        results["chrome"] = {"installed": ok, "path": info if ok else "", "error": "" if ok else info}
        if not ok:
            errors.append(f"chrome: {info}")
    else:
        _uninstall_chrome(dst_root)
        results["chrome"] = {"installed": False, "path": "", "error": ""}

    remaining_office = [k for k in OFFICE_KEYS if desired[k]]
    for app_key in OFFICE_KEYS:
        if desired[app_key]:
            ok, info = _install_office_app(app_key, src_root, dst_root, edition, http_port)
            results[app_key] = {"installed": ok, "path": info if ok else "", "error": "" if ok else info}
            if not ok:
                errors.append(f"{app_key}: {info}")
        else:
            _uninstall_office_app(app_key, dst_root, remaining_office)
            results[app_key] = {"installed": False, "path": "", "error": ""}

    _save_state(dst_root, {
        "edition": edition,
        "selected": desired,
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    })
    status = get_status(edition=edition, program_dir=program_dir, tech_dir=tech_dir, http_port=http_port)
    return {"ok": not errors, "errors": errors, "results": results, **status}


def uninstall_all(edition="suite", tech_dir=None):
    """Rimuove tutti gli add-on installati (usato alla disinstallazione di Germano)."""
    dst_root = _user_addons_root(edition, tech_dir)
    _uninstall_chrome(dst_root)
    for app_key in OFFICE_KEYS:
        _uninstall_office_app(app_key, dst_root, [])
    office_dir = os.path.join(dst_root, "office")
    if os.path.isdir(office_dir):
        shutil.rmtree(office_dir, ignore_errors=True)
    sf = _state_file(dst_root)
    if os.path.isfile(sf):
        try:
            os.remove(sf)
        except OSError:
            pass
    return True


def parse_cli_flags(argv):
    """Interpreta i flag CLI --install-chrome/--install-word/--install-excel/--install-powerpoint/--install-office/--install-all-addons
    e i corrispondenti --uninstall-*."""
    args = set(argv or [])
    sel = {}
    if "--uninstall-all-addons" in args:
        sel.update({k: False for k in ADDON_KEYS})
    if "--uninstall-office" in args:
        for k in OFFICE_KEYS:
            sel[k] = False
    if "--install-all-addons" in args:
        sel.update({k: True for k in ADDON_KEYS})
    if "--install-office" in args:
        for k in OFFICE_KEYS:
            sel[k] = True
    for k in ADDON_KEYS:
        if f"--install-{k}" in args:
            sel[k] = True
        elif f"--uninstall-{k}" in args:
            sel[k] = False
    return sel


def open_folder(target, edition="suite", tech_dir=None):
    """Apre la cartella dell'estensione Chrome o Office nel file manager del sistema."""
    dst_root = _user_addons_root(edition, tech_dir)
    folder = os.path.join(dst_root, "chrome-extension" if target == "chrome" else os.path.join("office", "catalog"))
    if not os.path.isdir(folder):
        return False, "Cartella non trovata: installa prima l'estensione."
    try:
        if os.name == "nt":
            os.startfile(folder)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", folder])
        else:
            subprocess.Popen(["xdg-open", folder])
        return True, folder
    except Exception as e:
        return False, str(e)
