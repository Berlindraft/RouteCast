import gzip
import zlib

import brotli


def preferred_encoding(header: str):
    accepted = {}
    for item in header.lower().split(","):
        parts = [part.strip() for part in item.split(";")]
        quality = 1.0
        for part in parts[1:]:
            if part.startswith("q="):
                try:
                    quality = float(part[2:])
                except ValueError:
                    quality = 0.0
        accepted[parts[0]] = quality
    candidates = [(accepted.get(name, accepted.get("*", 0)), -index, name) for index, name in enumerate(("br", "gzip", "deflate"))]
    quality, _, name = max(candidates)
    return name if quality > 0 else None


class CompressAPI:
    """Negotiate the encodings offered by the original Go API for JSON responses."""

    def __init__(self, app, minimum_size=200):
        self.app = app
        self.minimum_size = minimum_size

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/api/"):
            return await self.app(scope, receive, send)
        request_headers = dict(scope["headers"])
        encoding = preferred_encoding(request_headers.get(b"accept-encoding", b"").decode("latin-1"))
        if encoding is None:
            return await self.app(scope, receive, send)
        start = None
        chunks = []
        passthrough = False

        async def compress_send(message):
            nonlocal start, passthrough
            if message["type"] == "http.response.start":
                start = message
                headers = dict(message["headers"])
                passthrough = b"content-encoding" in headers or b"application/json" not in headers.get(b"content-type", b"")
                if passthrough:
                    await send(message)
            elif message["type"] == "http.response.body" and not passthrough:
                chunks.append(message.get("body", b""))
                if message.get("more_body", False):
                    return
                body = b"".join(chunks)
                if len(body) >= self.minimum_size:
                    if encoding == "br":
                        body = brotli.compress(body, quality=1)
                    elif encoding == "gzip":
                        body = gzip.compress(body, compresslevel=1)
                    else:
                        body = zlib.compress(body, level=1)
                    headers = [(key, value) for key, value in start["headers"] if key not in (b"content-length", b"vary")]
                    vary = dict(start["headers"]).get(b"vary", b"")
                    headers.extend([
                        (b"content-length", str(len(body)).encode()),
                        (b"content-encoding", encoding.encode()),
                        (b"vary", (vary + b", " if vary else b"") + b"Accept-Encoding"),
                    ])
                    start = {**start, "headers": headers}
                await send(start)
                await send({"type": "http.response.body", "body": body})
            else:
                await send(message)

        await self.app(scope, receive, compress_send)
