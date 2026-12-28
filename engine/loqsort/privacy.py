"""Local-only transport settings, display redaction and private filesystem locators."""

import base64
import ctypes
import hashlib
import os
import re
from urllib.parse import urlsplit


class Problem(Exception):
    """Only fixed, public messages may cross the CLI or audit boundary."""


def mask(value):
    # Strict country lengths prevent an unspaced IBAN from consuming the next word.
    pattern = r"(?i)(?<![A-Z0-9])[A-Z]{2}[\s]?\d{2}(?:[\s-]?[A-Z0-9]){10,30}"
    value = re.sub(pattern, "••••", str(value))
    return re.sub(
        r"(?<!\d)\d(?:[\s.-]?\d){5,}(?!\d)",
        lambda m: m[0] if re.fullmatch(r"\d{4}-\d{2}-\d{2}", m[0]) else "••••",
        value,
    )


def endpoint(value):
    try:
        if not isinstance(value, str) or not re.fullmatch(
            r"http://(?:localhost|127\.0\.0\.1)(?::[0-9]{1,5})?/?", value
        ):
            raise ValueError()
        url = urlsplit(value)
        if (
            url.scheme == "http"
            and url.hostname in ("localhost", "127.0.0.1")
            and url.netloc in (url.hostname, f"{url.hostname}:{url.port}")
            and url.path in ("", "/")
            and not url.query
            and not url.fragment
            and (url.port is None or 0 < url.port < 65536)
        ):
            return url.port or 80
    except (ValueError, TypeError):
        pass
    raise Problem("Choose an HTTP endpoint on localhost or 127.0.0.1.")


def model_name(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"[a-z0-9][a-z0-9._-]{0,63}(:[A-Za-z0-9][A-Za-z0-9._-]{0,63})?", value
    ):
        raise Problem("Use a local model name and tag.")
    if ":cloud" in value.lower() or "-cloud" in value.lower():
        raise Problem("Cloud models are blocked.")
    return value if ":" in value else value + ":latest"


class Locators:
    """AES-256-GCM protects reversible Finder paths. Display fields are masked."""

    def __init__(self, home):
        path = home / "locations.key"
        if not path.exists():
            with path.open("xb") as stream:
                stream.write(os.urandom(32))
        self.key = path.read_bytes()
        if len(self.key) != 32:
            raise Problem("The local path key is unavailable.")
        self.crypto = ctypes.CDLL(None)

    def _crypt(self, data, nonce, tag, encrypt):
        operation = "Encrypt" if encrypt else "Decrypt"
        func = getattr(self.crypto, "CCCryptorGCMOneshot" + operation)
        size, ptr = ctypes.c_size_t, ctypes.c_void_p
        func.argtypes = [
            ctypes.c_uint32,
            ptr,
            size,
            ptr,
            size,
            ptr,
            size,
            ptr,
            size,
            ptr,
            ptr,
            size,
        ]
        output = ctypes.create_string_buffer(len(data))
        if func(0, self.key, 32, nonce, 12, None, 0, data, len(data), output, tag, 16):
            raise Problem("A protected file location could not be opened.")
        return output.raw

    def seal(self, value):
        nonce, tag = os.urandom(12), ctypes.create_string_buffer(16)
        data = self._crypt(os.fsencode(value), nonce, tag, True)
        return base64.b64encode(nonce + tag.raw + data).decode()

    def open(self, value):
        data = base64.b64decode(value, validate=True)
        return os.fsdecode(self._crypt(data[28:], data[:12], data[12:28], False))


def identity(st):
    return hashlib.sha256(
        f"{st.st_dev}/{st.st_ino}/{st.st_size}/{st.st_mtime_ns}".encode()
    ).hexdigest()
