"""Fayl oqimini ASGI ostida bo'lak-bo'lak berish (2026-12-06 audit).

Prodda Django ASGI'da ishlaydi (uvicorn). Django 6.0 da `StreamingHttpResponse.__aiter__` sinxron iteratorni (`FileResponse(open(...))`
shu) avval `sync_to_async(list)` bilan TO'LIQ xotiraga o'qiydi, keyin yuboradi: bir necha GB lik dars yozuvi yoki 50 MB lik fayl bitta
ishchi jarayon xotirasiga tushadi, bir nechta parallel so'rov serverni yiqitishi mumkin.

`install()` (CoreConfig.ready) `__aiter__` ni almashtiradi: sinxron iterator bo'laklari bittadan o'qilib, darhol yuboriladi. Fayl
(`FileResponse`) bo'laklari fon oqimida o'qiladi; boshqa generatorlar (masalan bazadan o'qiydigan eksport) Django'ning odatiy
"thread sensitive" oqimida qoladi. WSGI va testlar (sinxron yo'l) o'zgarmaydi.
"""
import re

from asgiref.sync import sync_to_async
from django.http import FileResponse, HttpResponse, StreamingHttpResponse

FILE_BLOCK_SIZE = 256 * 1024  # FileResponse standarti 4 KB — har bo'lak uchun oqim almashinuvi qimmat
_DONE = object()


async def _chunked_aiter(self):
    if self.is_async:
        async for part in self.streaming_content:
            yield part
        return
    iterator = iter(self.streaming_content)
    pull = sync_to_async(next, thread_sensitive=not isinstance(self, FileResponse))
    while True:
        part = await pull(iterator, _DONE)
        if part is _DONE:
            return
        yield part


def install() -> None:
    if getattr(StreamingHttpResponse, '_yolup_chunked', False):
        return
    StreamingHttpResponse.__aiter__ = _chunked_aiter
    StreamingHttpResponse._yolup_chunked = True
    FileResponse.block_size = FILE_BLOCK_SIZE


class FileSlice:
    """Faylning `Range` bilan so'ralgan qismi (xotiraga yuklamasdan)."""

    def __init__(self, fileobj, length):
        self._f = fileobj
        self._remaining = length

    def read(self, size=8192):
        if self._remaining <= 0:
            return b''
        chunk = self._f.read(min(size, self._remaining))
        self._remaining -= len(chunk)
        return chunk

    def close(self):
        self._f.close()


_RANGE = re.compile(r'bytes=(\d{1,18})-(\d{0,18})(?!\d)')


def with_range(request, response: FileResponse):
    """To'liq fayl javobiga `Range` qo'shadi: mobil pleer ovoz va videoni bo'lak-bo'lak o'qiydi, yuklab olish esa uzilgan
    joyidan davom etadi. `bytes=a-b` va `bytes=a-` bajariladi, boshqa ko'rinishdagisiga butun fayl beriladi (RFC 9110)."""
    response['Accept-Ranges'] = 'bytes'
    handle, size = response.file_to_stream, response.get('Content-Length')
    match = _RANGE.match(request.META.get('HTTP_RANGE', ''))
    if match is None or handle is None or size is None:
        return response
    size, start = int(size), int(match[1])
    end = int(match[2]) if match[2] else size - 1
    if match[2] and end < start:
        return response
    if start >= size:
        handle.close()
        return HttpResponse(status=416, headers={'Content-Range': f'bytes */{size}', 'Accept-Ranges': 'bytes'})
    length = min(end, size - 1) - start + 1
    handle.seek(start)
    partial = FileResponse(FileSlice(handle, length), status=206, content_type=response['Content-Type'])
    for header in ('Content-Disposition', 'Cache-Control', 'X-Content-Type-Options', 'Accept-Ranges'):
        if header in response:
            partial[header] = response[header]
    partial['Content-Range'] = f'bytes {start}-{start + length - 1}/{size}'
    partial['Content-Length'] = str(length)
    return partial
