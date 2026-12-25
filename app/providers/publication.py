"""검색 공급자가 반환한 원문에서 시간대가 포함된 발행 시각을 확인한다."""

import json
import socket
from datetime import datetime
from html.parser import HTMLParser
from ipaddress import ip_address
from time import monotonic

import httpx


class ArticleMetadata(HTMLParser):
    def __init__(self):
        super().__init__()
        self.published = set()
        self.modified = set()
        self.json_ld = False

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if tag == "script":
            self.json_ld = fields.get("type") == "application/ld+json"
        if tag == "meta":
            name = (fields.get("property") or fields.get("name") or fields.get("itemprop") or "").lower()
            if name in ("article:published_time", "datepublished"):
                self.published.add(fields.get("content"))
            if name in ("article:modified_time", "datemodified"):
                self.modified.add(fields.get("content"))

    def handle_endtag(self, tag):
        if tag == "script":
            self.json_ld = False

    def handle_data(self, data):
        if not self.json_ld:
            return
        try:
            obj = json.loads(data)
        except (ValueError, RecursionError):
            return
        if isinstance(obj, dict):
            obj = obj.get("@graph", [obj])
        if isinstance(obj, list):
            for entry in obj:
                if isinstance(entry, dict) and "datePublished" in entry:
                    self.published.add(entry["datePublished"])
                    if entry.get("dateModified"):
                        self.modified.add(entry["dateModified"])


def publication_time(url: str, cutoff: datetime):
    """공개 HTTPS 원문만 조회한다. 검증한 IP로 연결하고 TLS는 원래 도메인으로 검증한다."""
    try:
        target = httpx.URL(url)
        if target.scheme != "https" or target.port or not target.host or target.userinfo:
            return None, "unsupported_url"
        host = target.raw_host.decode("ascii")
        addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        ip = ip_address(addresses[0][4][0])
        if not ip.is_global or ip.is_multicast or ip.is_reserved or ip.is_loopback or ip.is_link_local:
            return None, "non_public_address"
        deadline = monotonic() + 6
        with httpx.Client(trust_env=False, timeout=4) as client, client.stream(
            "GET", target.copy_with(host=str(ip), fragment=None), headers={"Host": host, "Accept-Encoding": "identity"},
            extensions={"sni_hostname": host}, follow_redirects=False,
        ) as response:
            if response.status_code != 200 or "text/html" not in response.headers.get("content-type", ""):
                return None, "metadata_unavailable"
            if response.headers.get("content-encoding", "identity") != "identity":
                return None, "unsupported_encoding"
            head = bytearray()
            for chunk in response.iter_raw():
                head.extend(chunk)
                if b"</head>" in head or len(head) >= 262144 or monotonic() >= deadline:
                    break
        parser = ArticleMetadata()
        parser.feed(head[:262144].decode("utf-8", errors="replace").split("</head>")[0])
        if not parser.published:
            return None, "publication_time_unknown"
        timestamps = {datetime.fromisoformat(value) for value in parser.published}
        modified = [datetime.fromisoformat(value) for value in parser.modified]
        if len(timestamps) != 1 or any(t.tzinfo is None for t in [*timestamps, *modified]):
            return None, "publication_time_ambiguous"
        published = timestamps.pop()
        if published > cutoff:
            return published, "after_close"
        if any(t > cutoff for t in modified):
            return published, "updated_after_close"
        return published, None
    except (ValueError, TypeError, httpx.HTTPError, httpx.InvalidURL, OSError, IndexError, RecursionError):
        return None, "metadata_unavailable"
