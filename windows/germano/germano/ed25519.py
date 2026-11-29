"""Firma Ed25519 (RFC 8032) in solo Python, senza dipendenze: verifica dell'indice degli aggiornamenti (2.00, INT-03).

Il runtime di Germano non include librerie crittografiche di terze parti. Questo modulo segue l'implementazione di
riferimento della RFC 8032 (sezione 6): aritmetica sui punti della curva edwards25519 con interi di Python e SHA-512
della libreria standard.
- `verify(public_key, message, signature)` e' cio' che usa il programma: lavora solo su dati pubblici (chiave
  pubblica, messaggio, firma), quindi il fatto che non sia a tempo costante non espone alcun segreto.
- `sign`, `public_from_secret` e `generate_secret` servono allo strumento di firma del fondatore
  (build/firma_aggiornamenti.py), usato fuori linea sul computer che custodisce la chiave privata.
Prova interna: `self_test()` controlla i vettori di prova della RFC 8032 (sezione 7.1).
"""
import hashlib
import os

_P = 2 ** 255 - 19
_L = 2 ** 252 + 27742317777372353535851937790883648493
_D = -121665 * pow(121666, _P - 2, _P) % _P
_SQRT_M1 = pow(2, (_P - 1) // 4, _P)


def _sha512_int(data):
    return int.from_bytes(hashlib.sha512(data).digest(), "little")


def _add(a, b):
    """Somma di due punti in coordinate estese (X, Y, Z, T)."""
    A = (a[1] - a[0]) * (b[1] - b[0]) % _P
    B = (a[1] + a[0]) * (b[1] + b[0]) % _P
    C = 2 * a[3] * b[3] * _D % _P
    D = 2 * a[2] * b[2] % _P
    E, F, G, H = B - A, D - C, D + C, B + A
    return (E * F % _P, G * H % _P, F * G % _P, E * H % _P)


def _mul(s, point):
    q = (0, 1, 1, 0)                                # elemento neutro
    while s > 0:
        if s & 1:
            q = _add(q, point)
        point = _add(point, point)
        s >>= 1
    return q


def _equal(a, b):
    return (a[0] * b[2] - b[0] * a[2]) % _P == 0 and (a[1] * b[2] - b[1] * a[2]) % _P == 0


def _recover_x(y, sign):
    if y >= _P:
        return None
    x2 = (y * y - 1) * pow(_D * y * y + 1, _P - 2, _P) % _P
    if x2 == 0:
        return None if sign else 0
    x = pow(x2, (_P + 3) // 8, _P)
    if (x * x - x2) % _P != 0:
        x = x * _SQRT_M1 % _P
    if (x * x - x2) % _P != 0:
        return None
    if (x & 1) != sign:
        x = _P - x
    return x


_GY = 4 * pow(5, _P - 2, _P) % _P
_GX = _recover_x(_GY, 0)
_G = (_GX, _GY, 1, _GX * _GY % _P)


def _compress(point):
    zinv = pow(point[2], _P - 2, _P)
    x, y = point[0] * zinv % _P, point[1] * zinv % _P
    return (y | ((x & 1) << 255)).to_bytes(32, "little")


def _decompress(data):
    if len(data) != 32:
        return None
    y = int.from_bytes(data, "little")
    sign = y >> 255
    y &= (1 << 255) - 1
    x = _recover_x(y, sign)
    if x is None:
        return None
    return (x, y, 1, x * y % _P)


def _expand(secret):
    if len(secret) != 32:
        raise ValueError("la chiave privata Ed25519 e' di 32 byte")
    h = hashlib.sha512(secret).digest()
    a = int.from_bytes(h[:32], "little")
    a &= (1 << 254) - 8
    a |= 1 << 254
    return a, h[32:]


def generate_secret():
    """32 byte casuali dal generatore del sistema operativo."""
    return os.urandom(32)


def public_from_secret(secret):
    a, _prefix = _expand(secret)
    return _compress(_mul(a, _G))


def sign(secret, message):
    a, prefix = _expand(secret)
    public = _compress(_mul(a, _G))
    r = _sha512_int(prefix + message) % _L
    rs = _compress(_mul(r, _G))
    h = _sha512_int(rs + public + message) % _L
    s = (r + h * a) % _L
    return rs + s.to_bytes(32, "little")


def verify(public, message, signature):
    """True solo se `signature` (64 byte) e' la firma di `message` per la chiave pubblica `public` (32 byte)."""
    try:
        if len(public) != 32 or len(signature) != 64:
            return False
        a = _decompress(bytes(public))
        r = _decompress(bytes(signature[:32]))
        if a is None or r is None:
            return False
        s = int.from_bytes(signature[32:], "little")
        if s >= _L:
            return False
        h = _sha512_int(bytes(signature[:32]) + bytes(public) + bytes(message)) % _L
        return _equal(_mul(s, _G), _add(r, _mul(h, a)))
    except Exception:
        return False


def self_test():
    """Vettori di prova della RFC 8032, sezione 7.1 (TEST 1, 2, 3) e rifiuto di firma e messaggio alterati."""
    vectors = (
        ("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60",
         "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a", "",
         "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46b"
         "d25bf5f0595bbe24655141438e7a100b"),
        ("4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb",
         "3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c", "72",
         "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da085ac1e43e15996e458f3613d0f11d8c"
         "387b2eaeb4302aeeb00d291612bb0c00"),
        ("c5aa8df43f9f837bedb7442f31dcb7b166d38535076f094b85ce3a2e0b4458f7",
         "fc51cd8e6218a1a38da47ed00230f0580816ed13ba3303ac5deb911548908025", "af82",
         "6291d657deec24024827e69c3abe01a30ce548a284743a445e3680d7db5ac3ac18ff9b538d16f290ae67f760984dc659"
         "4a7c15e9716ed28dc027beceea1ec40a"),
    )
    for sk, pk, msg, sig in vectors:
        sk, pk, msg, sig = bytes.fromhex(sk), bytes.fromhex(pk), bytes.fromhex(msg), bytes.fromhex(sig)
        assert public_from_secret(sk) == pk
        assert sign(sk, msg) == sig
        assert verify(pk, msg, sig)
        assert not verify(pk, msg + b"x", sig)
        assert not verify(pk, msg, sig[:10] + bytes([sig[10] ^ 1]) + sig[11:])
        assert not verify(pk, msg, sig[:32] + (int.from_bytes(sig[32:], "little") + _L).to_bytes(33, "little")[:32])
    return True


if __name__ == "__main__":
    print("ed25519:", "OK" if self_test() else "ERRORE")
