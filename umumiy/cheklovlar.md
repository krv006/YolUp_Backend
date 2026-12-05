# Cheklovlar (throttling)

So'rovlar chastotasi cheklangan: umumiy chegara va kirish, kod yuborish, qidiruv kabi sezgir endpointlar uchun alohida, qattiqroq chegaralar bor. Chegaradan oshganda:

```json
{ "success": false, "error": { "code": "throttled", "message": "...", "details": { "detail": "..." }, "retry_after": 13 } }
```

- `HTTP 429`, `error.retry_after` soniyada (yuqoriga yaxlitlangan), `Retry-After` sarlavhasi ham keladi.
- Shu muddat o'tmaguncha qayta urinmang; avtomatik qayta urinishlarni cheksiz qilmang.

## Bog'liq hujjatlar

- [Xato formati](xato-formati.md)
- [Umumiy shartnoma indeksi](README.md)
