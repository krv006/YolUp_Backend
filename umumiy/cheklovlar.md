# Cheklovlar (throttling)

So'rovlar chastotasi cheklangan: umumiy chegara va kirish, kod yuborish, qidiruv kabi sezgir endpointlar uchun alohida, qattiqroq chegaralar bor. Chegaradan oshganda:

```json
{ "success": false, "error": { "code": "throttled", "message": "...", "details": { "detail": "..." }, "retry_after": 13 } }
```

- `HTTP 429`, `error.retry_after` soniyada (yuqoriga yaxlitlangan), `Retry-After` sarlavhasi ham keladi.
- Shu muddat o'tmaguncha qayta urinmang; avtomatik qayta urinishlarni cheksiz qilmang.

## Alohida chegaralar (2026-12-23)

| Amal | Chegara |
|---|---|
| Formula yechuvchi (`board/<lesson_id>/solve/`) | 20 ta / daqiqa |
| WebSocket chat xabari | 120 ta / daqiqa ([chat](../websocket/chat.md)) |
| Bitta akkauntga noto'g'ri parol (kirish va akkaunt bog'lash birga) | 20 ta / 15 daqiqa |
| Joriy parolni noto'g'ri kiritish (parol almashtirish, ikki bosqichli himoya, email yoki telefon almashtirish, akkauntni o'chirish) | 10 ta / 15 daqiqa |

## Bog'liq hujjatlar

- [Xato formati](xato-formati.md)
- [Umumiy shartnoma indeksi](README.md)
