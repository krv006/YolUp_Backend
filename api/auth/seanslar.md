# Faol seanslar

Seanslar (qurilmalar) ro'yxati va ularni yopish. Yopilgan seans ro'yxatdan darhol yo'qolmaydi: 30 kun davomida
`active: false` ("Faol emas") holatida ko'rinib turadi.

## Endpointlar

| Method | Yo'l | Kim | So'rov va javob |
|---|---|---|---|
| GET | `/api/v1/auth/sessions/` | kirgan | `[{id, device, ip, city, last_active, is_current, active, revoked_at}]` |
| DELETE | `/api/v1/auth/sessions/<id>/` | kirgan | Seansni yopish |
| POST | `/api/v1/auth/sessions/logout-others/` | kirgan | `{revoked}` |

## Ro'yxat maydonlari

- `active`: `true` ochiq seans, `false` yopilgan (chiqarilgan, chiqib ketilgan yoki parol o'zgargani uchun yopilgan).
- `revoked_at`: seans yopilgan vaqt, ochiq seansda `null`.
- `is_current`: faqat ochiq joriy seansda `true`.
- Tartib: avval ochiq seanslar (oxirgi faollik bo'yicha), keyin oxirgi 30 kunda yopilganlar (yopilish vaqti bo'yicha,
  ko'pi bilan 30 ta).
- Yopilgan seansni `DELETE` qilib bo'lmaydi (`404`), shuning uchun "Chiqarish" tugmasi faqat `active: true` da.

## Xatolar

| HTTP | Qachon |
|---|---|
| 400 | Joriy seans aniqlanmadi (qayta kiring) |
| 401 | Token yo'q, yaroqsiz yoki seans bekor qilingan |
| 404 | Seans topilmadi |

## Bog'liq hujjatlar

- [Autentifikatsiya](../../umumiy/autentifikatsiya.md)
- [Xato formati](../../umumiy/xato-formati.md)
- [Rollar va ruxsatlar](../../umumiy/rollar-va-ruxsatlar.md)
- [Modul indeksi](README.md)
