# WebSocket ulanishi: heartbeat va qayta ulanish

Hamma real vaqt ulanishlari uchun umumiy qoidalar:

- `ws/notifications/`
- `ws/chat/<room_id>/`
- `ws/board/<lesson_id>/`

## Ulanish

`wss://<backend>/ws/.../?token=<access>`. Token query-string orqali beriladi, chunki brauzer WebSocket'da header yubora
olmaydi.

## Yopilish kodlari

| Kod | Ma'nosi | Mijoz nima qiladi |
|---|---|---|
| `4401` | Token yaroqsiz, muddati o'tgan yoki seans yopilgan | Access tokenni refresh qiladi va yangi token bilan qayta ulanadi. Refresh ham rad etilsa, login sahifasiga o'tadi. |
| `4403` | Xona yoki darsga a'zo emas | Qayta ulanmaydi |
| `4409` | Dars hali boshlanmagan yoki bekor qilingan (doska) | Dars jonli bo'lguncha ulanmaydi |
| `1000` | Mijoz o'zi yopdi | — |
| boshqa (`1001`, `1006`, `1011`, `1012`) | Tarmoq uzildi yoki server yangilandi | Kutish oralig'i oshib boradigan qayta ulanish (pastda) |

## Heartbeat (2026-12-06)

Mijoz har **25 soniyada** quyidagini yuboradi:

```json
{"type": "ping", "ts": 1733470000000}
```

Server darhol javob beradi:

```json
{"type": "pong", "ts": 1733470000000}
```

`ts` ixtiyoriy va shu holicha qaytariladi. Undan kechikishni o'lchash mumkin.

`pong` **10 soniya** ichida kelmasa, ulanish o'lik hisoblanadi: `close()` qilinadi va darhol qayta ulaniladi. Bu holat
tarmoq almashganda (Wi-Fi va mobil internet o'rtasida) yoki qurilma uyqudan qaytganda bo'ladi: brauzer o'lik ulanishni
bir necha daqiqagacha sezmaydi va bu vaqtda hodisalar kelmaydi.

Oddiy `ping` matni ham qabul qilinadi. JSON bo'lmagan yoki noma'lum xabar endi ulanishni uzmaydi, e'tiborsiz qoldiriladi.

## Qayta ulanish

1. Kutish oralig'i oshib boradi: 1 s, 2 s, 4 s, 8 s, ... eng ko'pi 30 s. Har biriga 0–1 s tasodifiy qo'shimcha
   qo'shiladi, shunda server yangilanganda hamma bir vaqtda ulanmaydi. Muvaffaqiyatli ulanishdan keyin oraliq 1 s ga
   qaytadi.
2. Ulanishdan oldin access token muddatini tekshiring. 30 soniyadan kam qolgan bo'lsa, avval refresh qiling.
3. `online` hodisasida (internet qaytdi) va `visibilitychange` da (sahifa ko'rinadigan bo'ldi) ulanish yopiq bo'lsa,
   kutmasdan darhol qayta ulaning.
4. Qayta ulangandan keyin ochiq ekran ma'lumotini bir marta REST orqali yangilang. Uzilish paytidagi hodisalar qayta
   yuborilmaydi.

## Brauzer konsolidagi «WebSocket is closed before the connection is established»

Bu xabarni brauzer **mijoz o'zi** `close()` chaqirganda chiqaradi, agar ulanish hali `CONNECTING` holatida bo'lsa. Odatda
sabablari:

- token yangilanib, effekt (`useEffect`) qayta ishga tushadi;
- komponent qayta chiziladi;
- bitta ulanish ikki marta ochiladi.

Server bu holatda ulanishni yopmaydi. Tavsiyalar:

- Ulanishni bitta joyda (singleton yoki kontekst) saqlang. Har komponent o'zinikini ochmasin.
- Token yangilanishi ochiq ulanishni yopmasin. Yangi token faqat keyingi qayta ulanishda ishlatiladi; server ochiq
  ulanishni token muddati tugagani uchun uzmaydi.
- `CONNECTING` holatidagi soketni darhol yopmang: «keraksiz» deb belgilang va `onopen` da yoping.
- Yangi soket ochishdan oldin eskisining hodisa ishlovchilarini olib tashlang, aks holda eski `onclose` yana qayta
  ulanishni boshlaydi.

## Bog'liq hujjatlar

- [Autentifikatsiya](autentifikatsiya.md)
- [Real vaqt: murojaatlar](../api/support/real-vaqt.md)
- [Darsga ulanish](../api/live/darsga-ulanish.md)
