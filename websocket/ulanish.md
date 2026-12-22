# Ulanish va yopilish kodlari

Uchta kanal bor. Hamma xabar JSON, turi `type` maydonida.

| Kanal | Manzil | Yo'nalish |
|---|---|---|
| Chat | `wss://<API_DOMENI>/ws/chat/<room_id>/?token=<access>` | ikki tomonlama |
| Doska | `wss://<API_DOMENI>/ws/board/<lesson_id>/?token=<access>` | ikki tomonlama |
| Bildirishnomalar | `wss://<API_DOMENI>/ws/notifications/?token=<access>` | faqat serverdan mijozga |

## Yopilish kodlari va qayta ulanish

| Kod | Ma'nosi | Mijoz nima qiladi |
|---|---|---|
| `4401` | Token yaroqsiz yoki seans bekor qilingan | Tokenni yangilab qayta ulaning; yangilash ham `401` bersa kirish sahifasiga |
| `4403` | A'zo emas (chat, doska) | Qayta ulanmang |
| `4409` | Dars hali boshlanmagan yoki bekor qilingan (doska, o'quvchi) | Dars jonli bo'lguncha ulanmang |

Server avval ulanishni qabul qiladi, keyin shu kod bilan yopadi: kodni `onclose` da o'qing.

Uzilib qayta ulanganda o'tkazib yuborilgan hodisalar qayta yuborilmaydi. Holatni REST orqali yangilang (chat: `messages/?after=`, doska: `GET /api/v1/board/<lesson_id>/`, bildirishnomalar: inbox).

REST orqali bajarilgan amallar ham shu kanallarga tarqatiladi.

## Bog'liq hujjatlar

- [Autentifikatsiya](../umumiy/autentifikatsiya.md)
- [WebSocket indeksi](README.md)
