"""Check frozen extractive research claims and rendered PDF requirements."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import selectors
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic


MAX_JSON_BYTES = 256 * 1024
MAX_PDF_BYTES = 4 * 1024 * 1024
MAX_PAGES = 8
RASTER_SIDE = 900
PDF_SECONDS = 20
MAX_CLAIMS = 64
POPPLER_DIRECTORIES = (Path("/opt/homebrew/bin"), Path("/usr/local/bin"), Path("/usr/bin"))
POPPLER_TOOLS = ("pdfinfo", "pdftotext", "pdftoppm")
IDENTIFIER = re.compile(r"[a-z][a-z0-9-]{0,63}")
SHA256 = re.compile(r"[a-f0-9]{64}")


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _reject_constant(_value):
    raise ValueError("non-finite JSON number")


def _read_json(data):
    if not 0 < len(data) <= MAX_JSON_BYTES:
        raise ValueError(f"expected 1 to {MAX_JSON_BYTES} JSON bytes")
    try:
        return json.loads(data.decode("utf-8"), object_pairs_hook=_unique_object,
                          parse_constant=_reject_constant)
    except (UnicodeError, ValueError, RecursionError) as error:
        raise ValueError(f"invalid bounded UTF-8 JSON: {error}") from error


def _object(value, keys, label):
    if not isinstance(value, dict) or value.keys() != set(keys):
        raise ValueError(f"invalid fields for {label}")


def _v1(value, fields, label):
    _object(value, ("schema_version", *fields), label)
    if type(value["schema_version"]) is not int or value["schema_version"] != 1:
        raise ValueError(f"expected schema version 1 for {label}")


def _entries(value, upper, label):
    if not isinstance(value, dict) or not 0 < len(value) <= upper:
        raise ValueError(f"expected 1 to {upper} entries for {label}")
    if not all(IDENTIFIER.fullmatch(key) for key in value):
        raise ValueError(f"invalid identifier in {label}")


def _reference(value):
    if (not isinstance(value["path"], str) or not 0 < len(value["path"]) <= 512 or
            not isinstance(value["sha256"], str) or not SHA256.fullmatch(value["sha256"])):
        raise ValueError("expected a source path label and SHA-256")


def _scalar_at(document, pointer):
    """Resolve one nonempty JSON Pointer against the pinned receipt bytes."""
    if (not isinstance(pointer, str) or not pointer.startswith("/") or len(pointer) > 512
            or re.search(r"~(?![01])", pointer)):
        raise ValueError("expected a nonempty JSON Pointer")
    try:
        for part in pointer.split("/")[1:]:
            key = part.replace("~1", "/").replace("~0", "~")
            if isinstance(document, list) and re.fullmatch(r"0|[1-9][0-9]*", key):
                document = document[int(key)]
            elif isinstance(document, dict):
                document = document[key]
            else:
                raise KeyError(key)
    except (IndexError, KeyError) as error:
        raise ValueError("claim pointer is absent from source") from error
    if type(document) not in (str, int, bool, type(None)):
        raise ValueError("claim pointer must select a string, integer, boolean or null")
    return document


def _research(source, candidate):
    manifest = _read_json(source)
    report = _read_json(candidate)
    _v1(manifest, ("sources", "required"), "research source")
    _v1(report, ("claims",), "research candidate")
    _entries(manifest["sources"], 16, "research sources")
    _entries(manifest["required"], MAX_CLAIMS, "required claims")
    _object(report["claims"], manifest["required"], "candidate claims")

    documents = {}
    for name, record in manifest["sources"].items():
        _object(record, ("path", "sha256", "raw_json"), "research source record")
        _reference(record)
        if not isinstance(record["raw_json"], str):
            raise ValueError("expected verbatim source record as UTF-8 text")
        try:
            raw = record["raw_json"].encode("utf-8")
        except UnicodeError as error:
            raise ValueError("source record is not valid UTF-8 text") from error
        if hashlib.sha256(raw).hexdigest() != record["sha256"]:
            raise ValueError(f"source record digest differs for {name}")
        documents[name] = _read_json(raw)

    for claim_id, criterion in manifest["required"].items():
        statement = report["claims"][claim_id]
        _object(criterion, ("source", "pointer"), "required claim citation")
        _object(statement, ("source", "pointer", "value"), "candidate claim")
        name, pointer = criterion["source"], criterion["pointer"]
        if not isinstance(name, str) or name not in documents:
            raise ValueError(f"unknown source for {claim_id}")
        if statement["source"] != name or statement["pointer"] != pointer:
            raise ValueError(f"citation differs for {claim_id}")
        actual = _scalar_at(documents[name], pointer)
        if type(actual) is not type(statement["value"]) or actual != statement["value"]:
            raise ValueError(f"claimed value differs from cited source for {claim_id}")
    return {"claim_ids": sorted(manifest["required"]), "source_count": len(documents)}


def _find_poppler():
    for directory in POPPLER_DIRECTORIES:
        tools = {tool: directory / tool for tool in POPPLER_TOOLS}
        if all(path.is_file() and os.access(path, os.X_OK) for path in tools.values()):
            return tools
    raise ValueError("document-pdf requires pdfinfo, pdftotext and pdftoppm in a system Poppler installation")


def _run(tool, args, directory, deadline, limit, *, version=False):
    # All arguments come from the profile. Captured output, elapsed time and
    # page geometry have separate ceilings. Candidate text is never executed.
    output = bytearray()
    try:
        with subprocess.Popen(
            [str(tool), *args], cwd=directory,
            env={"LC_ALL": "C", "TZ": "UTC", "HOME": str(directory)},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT if version else subprocess.DEVNULL,
        ) as process:
            try:
                with selectors.DefaultSelector() as selector:
                    selector.register(process.stdout, selectors.EVENT_READ)
                    while True:
                        remaining = deadline - monotonic()
                        if remaining <= 0 or not selector.select(remaining):
                            raise ValueError(f"{tool.name} exceeded the PDF time limit")
                        chunk = os.read(process.stdout.fileno(), min(65536, limit + 1 - len(output)))
                        if not chunk:
                            break
                        output.extend(chunk)
                        if len(output) > limit:
                            raise ValueError(f"{tool.name} output exceeds {limit} bytes")
                if process.wait(timeout=max(0, deadline - monotonic())) != 0:
                    raise ValueError(f"{tool.name} could not process the PDF")
            finally:
                if process.poll() is None:
                    process.kill()
    except subprocess.TimeoutExpired as error:
        raise ValueError(f"{tool.name} exceeded the PDF time limit") from error
    except OSError as error:
        raise ValueError(f"could not run {tool.name}") from error
    return bytes(output)


def _raster_stats(pgm):
    header = re.match(rb"P5\s+([0-9]{1,4})\s+([0-9]{1,4})\s+255\n", pgm)
    if not header:
        raise ValueError("Poppler did not return an 8-bit grayscale raster")
    width, height = map(int, header.groups())
    pixels = pgm[header.end():]
    if not (0 < width <= RASTER_SIDE and 0 < height <= RASTER_SIDE and len(pixels) == width * height):
        raise ValueError("Poppler raster dimensions exceed the profile or disagree with its payload")
    return {
        "width": width,
        "height": height,
        "dark_pixels": sum(pixel < 192 for pixel in pixels),
        "render_sha256": hashlib.sha256(pgm).hexdigest(),
    }


def _normalize(string):
    return " ".join(string.split())


def _pdf(source, candidate):
    manifest = _read_json(source)
    _v1(manifest, ("provenance", "pages"), "PDF requirements")
    _object(manifest["provenance"], ("path", "sha256"), "PDF provenance")
    _reference(manifest["provenance"])
    pages = manifest["pages"]
    if not isinstance(pages, list) or not 0 < len(pages) <= MAX_PAGES:
        raise ValueError(f"expected requirements for 1 to {MAX_PAGES} PDF pages")
    for page in pages:
        _object(page, ("required_text", "min_dark_pixels"), "PDF page requirements")
        anchors, minimum = page["required_text"], page["min_dark_pixels"]
        if (not isinstance(anchors, list) or not 0 < len(anchors) <= 12 or
                not all(isinstance(anchor, str) and 0 < len(_normalize(anchor)) <= 256 for anchor in anchors)):
            raise ValueError("expected 1 to 12 nonempty text anchors per PDF page")
        if type(minimum) is not int or not 100 <= minimum <= RASTER_SIDE ** 2:
            raise ValueError("min_dark_pixels is outside the PDF profile bounds")
    if not 0 < len(candidate) <= MAX_PDF_BYTES or not candidate.startswith(b"%PDF-"):
        raise ValueError(f"expected a PDF of at most {MAX_PDF_BYTES} bytes")

    tools = _find_poppler()
    with TemporaryDirectory(prefix="fei-pdf-") as working:
        directory = Path(working)
        (directory / "candidate.pdf").write_bytes(candidate)
        deadline = monotonic() + PDF_SECONDS
        versions = {}
        for name, path in tools.items():
            display = _run(path, ["-v"], directory, deadline, 2048, version=True)
            match = re.search(rb"^" + name.encode("ascii") + rb" version ([0-9.]+)\b", display, re.M)
            if not match:
                raise ValueError(f"could not verify Poppler version for {name}")
            versions[name] = match[1].decode("ascii")

        info = _run(tools["pdfinfo"], ["candidate.pdf"], directory, deadline, 65536)
        page_count = re.findall(rb"^Pages:[ \t]+([0-9]{1,8})[ \t]*$", info, re.M)
        if len(page_count) != 1 or int(page_count[0]) != len(pages):
            raise ValueError(f"PDF page count differs from required count ({len(pages)})")
        encrypted = re.findall(rb"^Encrypted:[ \t]+([^\r\n]+)$", info, re.M)
        if len(encrypted) != 1 or encrypted[0].strip() != b"no":
            raise ValueError("PDF must be unencrypted")

        results = []
        for number, requirements in enumerate(pages, start=1):
            range_args = ["-f", str(number), "-l", str(number)]
            extracted = _run(tools["pdftotext"], [*range_args, "-cropbox", "-layout", "-enc", "UTF-8",
                                                 "candidate.pdf", "-"], directory, deadline, MAX_JSON_BYTES)
            try:
                normalized = _normalize(extracted.decode("utf-8"))
            except UnicodeError as error:
                raise ValueError(f"PDF page {number} could not be extracted as UTF-8") from error
            anchors = requirements["required_text"]
            if any(_normalize(anchor) not in normalized for anchor in anchors):
                raise ValueError(f"PDF page {number} is missing required text")

            raster = _run(tools["pdftoppm"], [*range_args, "-cropbox", "-scale-to", str(RASTER_SIDE), "-gray",
                                             "-singlefile", "candidate.pdf"], directory, deadline,
                          RASTER_SIDE ** 2 + 128)
            stats = _raster_stats(raster)
            if stats["dark_pixels"] < requirements["min_dark_pixels"]:
                raise ValueError(f"PDF page {number} renders blank or below its required dark-pixel minimum")
            results.append({"page": number, "text_anchors": len(anchors), **stats})
    return {"pages": results, "poppler": versions, "raster_max_pixels_per_side": RASTER_SIDE}


def validate(profile: str, source: bytes, candidate: bytes) -> dict:
    """Use pinned contracts to verify a specific bounded editorial property."""
    if profile == "research-claims":
        return _research(source, candidate)
    if profile == "document-pdf":
        return _pdf(source, candidate)
    raise ValueError(f"unknown editorial profile: {profile}")
