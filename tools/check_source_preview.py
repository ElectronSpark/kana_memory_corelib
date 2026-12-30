"""Preview attribution in memory without granting distribution rights."""
from collections.abc import Mapping
from ipaddress import ip_address
import re
from urllib.parse import urlsplit


def _valid_url(url):
    if re.search(r'[\s\x00-\x1f\x7f\\<>"{}|^\x60]|%(?![0-9a-fA-F]{2})', url):
        return False
    try:
        parts = urlsplit(url)
        host = parts.hostname
        if (parts.scheme not in ("http", "https") or not host
                or parts.username is not None or parts.netloc.endswith(":")
                or parts.port == 0):
            return False
        if "[" in parts.netloc:
            return (re.fullmatch(r"\[[^\]]+\](?::[0-9]+)?", parts.netloc) is not None
                    and ip_address(host).version == 6)
        host = host.encode("idna").decode("ascii").removesuffix(".")
        if re.fullmatch(r"[0-9.]+", host):
            return ip_address(host).version == 4
        return len(host) <= 253 and all(
            re.fullmatch(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?", label)
            for label in host.split("."))
    except ValueError:
        return False


def _text(row, field, path):
    value = row.get(field)
    if type(value) is not str or not value.strip():
        raise ValueError(f"{path}.{field} must be nonblank text")
    return value


def _snapshot(row, path):
    if not isinstance(row, Mapping):
        raise ValueError(f"{path} must be a source record")
    source = {key: _text(row, key, path)
              for key in ("name", "version", "url", "license", "credit")}
    if row.get("verified") is not True:
        raise ValueError(f"{path}.verified must be true")
    if not _valid_url(source["url"]):
        raise ValueError(f"{path}.url must be an absolute HTTP(S) URL")
    source["verified"] = True
    return source


def preview_sources(groups):
    """Merge equal source tables by group name, sorting groups and sources by key.

    Each group has a name and sources. A (name, version) pair identifies
    one source across groups. Only validated scalar fields enter the preview.
    """
    tables = {}
    registry = {}
    for i, group in enumerate(groups):
        path = f"groups[{i}]"
        if not isinstance(group, Mapping):
            raise ValueError(f"{path}.sources missing group")
        name = _text(group, "name", path)
        try:
            rows = iter(group.get("sources"))
        except TypeError:
            raise ValueError(f"{path}.sources must be iterable") from None
        table = {}
        for j, row in enumerate(rows):
            location = f"{path}.sources[{j}]"
            source = _snapshot(row, location)
            key = source["name"], source["version"]
            previous = registry.setdefault(key, source)
            for field in ("url", "license", "credit"):
                if previous[field] != source[field]:
                    raise ValueError(f"{location}.{field} conflicts with prior source")
            table[key] = source
        if not table:
            raise ValueError(f"{path}.sources must contain at least one source")
        if tables.setdefault(name, table) != table:
            raise ValueError(f"{path}.sources differs from prior group")
    if not tables:
        raise ValueError("groups must contain sources")
    return {"groups": {name: [table[key] for key in sorted(table)]
                       for name, table in sorted(tables.items())},
            "distributable": False}
