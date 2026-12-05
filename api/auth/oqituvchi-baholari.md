# O'qituvchiga qo'yilgan baholar

O'qituvchi o'ziga qo'yilgan dars baholarini ko'radi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/auth/me/ratings/` | `rating.view_own` | O'qituvchiga qo'yilgan baholar: `?page=&page_size=` -> `{count, next, previous, results, summary}` |

## Javob

Sahifalangan (standart 20 ta, `page_size` 100 gacha), eng yangisi birinchi. `results` — baholar (`stars`, `description`, `student`, dars). Har sahifada `summary` — **barcha** baholar bo'yicha, sahifadan mustaqil:

```json
"summary": {"average": 4.7, "count": 25, "distribution": {"5": 20, "4": 4, "3": 0, "2": 0, "1": 1}}
```

- `average` — 1 xonali o'rtacha; baho bo'lmasa `null`.
- `distribution` — har yulduz soni (kalit satr, `"5"` dan `"1"` gacha).

"Mening baholarim" sahifasida o'rtacha va yulduzlar chizig'ini `summary` dan oling. Ro'yxatni `next` bo'yicha yuklang (pastga aylantirganda yoki "Yana ko'rsatish").

## Xatolar

| HTTP | Qachon |
|---|---|
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 403 | Rolda kerakli ruxsat kaliti yo'q (tasdiqlanmagan o'qituvchida hech qanday ruxsat yo'q) |

## Bog'liq hujjatlar

- [Darsni baholash](../lessons/dars-baholash.md)
- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
