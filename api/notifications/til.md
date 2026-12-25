# Bildirishnoma tili

Tizim yuborgan bildirishnomalarning `title`, `body` va `description` maydonlari **qabul qiluvchining tilida** (`uz`, `ru`, `en`) keladi.

| Kanal | Til qayerdan olinadi |
|---|---|
| `GET /api/v1/notifications/` | so'rovning `Accept-Language` i |
| WebSocket xabari | profildagi `preferred_language` |
| Web va mobil push | profildagi `preferred_language` |
| Email | profildagi `preferred_language` |

- `description` asl (o'zbekcha) holida saqlanadi, tarjimasi javobda avtomatik tanlanadi; mijoz hech narsa o'zgartirmaydi.
- O'qituvchi yoki admin o'zi yozgan xabar va e'lon yozilganidek keladi.
- Bu o'zgarishdan oldin yaratilgan bildirishnomalarning matni tarjima qilinmaydi (sarlavhasi tarjima qilinadi).
- Admin uchun texnik ogohlantirishlar (disk, CPU, yozuv xatosi) o'zbekcha qoladi.
