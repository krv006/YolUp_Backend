"""Fayl oqimini ASGI ostida bo'lak-bo'lak berish (2026-12-06 audit).

Prodda Django ASGI'da ishlaydi (uvicorn). Django 6.0 da `StreamingHttpResponse.__aiter__` sinxron iteratorni (`FileResponse(open(...))`
shu) avval `sync_to_async(list)` bilan TO'LIQ xotiraga o'qiydi, keyin yuboradi: bir necha GB lik dars yozuvi yoki 50 MB lik fayl bitta
ishchi jarayon xotirasiga tushadi, bir nechta parallel so'rov serverni yiqitishi mumkin.

`install()` (CoreConfig.ready) `__aiter__` ni almashtiradi: sinxron iterator bo'laklari bittadan o'qilib, darhol yuboriladi. Fayl
(`FileResponse`) bo'laklari fon oqimida o'qiladi; boshqa generatorlar (masalan bazadan o'qiydigan eksport) Django'ning odatiy
"thread sensitive" oqimida qoladi. WSGI va testlar (sinxron yo'l) o'zgarmaydi.
"""
from asgiref.sync import sync_to_async
from django.http import FileResponse, StreamingHttpResponse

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
