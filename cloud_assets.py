"""Fetch immutable, checksum-verified guide assets outside the tracked source tree."""
from functools import lru_cache
from hashlib import sha256
import logging
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from time import monotonic
from urllib.request import Request, urlopen
import ssl
import truststore

TLS = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)

from pdf_corpus import BRIDGE, URL, READINGS, guide_path

ROOT = Path(__file__).resolve().parent / ".models"
BASE = "https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/1110a243fdf4706b3f48f1d95db1a4f5529b4d41/"
FILES = {
    "tokenizer.json": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
    "onnx/model_quint8_avx2.onnx": "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21",
}
BRIDGE_HASH = "f4dd91f8cc2b4c3cb4b331b9fc96f6c4cd9198988a03c75d489d189be03ccbd2"
_retry = {}


@lru_cache(None)
def _lock(path):
    return Lock()


@lru_cache(64)
def _hash(path, size, modified):
    return sha256(path.read_bytes()).hexdigest()


def ensure(path, url, digest):
    with _lock(path):
        if path.exists():
            stat = path.stat()
            if _hash(path, stat.st_size, stat.st_mtime_ns) == digest:
                return True
        if _retry.get(path, 0) > monotonic():
            return False
        temp = None
        try:
            path.parent.mkdir(exist_ok=True, parents=True)
            req = Request(url, headers={"User-Agent": "LiveBeyond/1.0"})
            with urlopen(req, timeout=12, context=TLS) as response, NamedTemporaryFile(dir=path.parent, delete=False) as out:
                temp = Path(out.name)
                h = sha256()
                while block := response.read(256 * 1024):
                    if out.tell() + len(block) > 40 * 1024**2:
                        raise ValueError("Asset exceeds size limit")
                    h.update(block)
                    out.write(block)
            if h.hexdigest() != digest:
                raise ValueError("Asset checksum changed")
            temp.replace(path)
            return True
        except (OSError, ValueError) as exc:
            logging.warning("Unavailable asset %s (%s)", path.name, type(exc).__name__)
            _retry[path] = monotonic() + 300
            return False
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)


def encoder_ready():
    return all(ensure(ROOT / name, BASE + name, digest) for name, digest in FILES.items())


def readings(place):
    entry = READINGS.get(place)
    if entry:
        yield guide_path(place, entry), entry["url"], entry["sha256"]
    if place == BRIDGE.parent.name:
        yield BRIDGE, URL, BRIDGE_HASH


def prepare_place(place):
    return tuple(path for path, url, digest in readings(place) if ensure(path, url, digest))


if __name__ == "__main__":
    from concurrent.futures import ThreadPoolExecutor
    print("MiniLM", encoder_ready(), flush=True)
    with ThreadPoolExecutor(3) as pool:
        for name, paths in zip(READINGS, pool.map(prepare_place, READINGS)):
            print(name, len(paths), flush=True)
