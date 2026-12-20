# Onlayn holat va oxirgi faollik

Foydalanuvchi qachon "onlayn" va qachon "oxirgi marta ... da" ko'rinishi. Holat ochiq WebSocket ulanishlariga qarab hisoblanadi.

## Qoida

- Ochiq `ws/notifications/` yoki `ws/chat/<room_id>/` ulanishi **faol** sanaladi.
- Mijoz ulanish orqali `{"type": "presence", "state": "away"}` yuborsa, shu ulanish hisobdan chiqadi; `"active"` yuborsa qaytadi.
- Foydalanuvchining birorta ham faol ulanishi qolmasa (hammasi `away` yoki yopiq), u **oflayn** bo'ladi: `last_seen_at` shu daqiqaga yoziladi va 1:1 suhbatdoshlarga `presence` hodisasi boradi.
- Boshqa tab yoki boshqa qurilmada faol ulanish bo'lsa, foydalanuvchi onlayn qoladi.
- Ulanish yopilish xabarisiz uzilsa (tarmoq uzildi, telefon ilovani to'xtatdi, server ulanishni qayta o'rnatdi), u ko'pi bilan **75 soniyada** hisobdan o'z-o'zidan chiqadi. Foydalanuvchi soatlab "onlayn" qolib ketmaydi.
- Faol ulanish davomida `last_seen_at` taxminan 2 daqiqada bir yangilanadi. Ulanish uzilib qolsa ham "oxirgi faollik" haqiqiy vaqtga yaqin bo'ladi.
- Ulanishi yo'q, lekin API so'rov yuborayotgan foydalanuvchi onlayn sanalmaydi. Uning `last_seen_at` qiymati ham (taxminan 2 daqiqada bir) `presence` hodisasi bilan `is_online: false` holda keladi (2026-12-20).
- Mijoz hech qanday "ping" yuborishi shart emas: ulanish ochiq va `away` yuborilmagan bo'lsa, server uni o'zi faol deb uzaytiradi.

## Mijozdan serverga

Ikkala kanalda ham (`ws/notifications/`, `ws/chat/<room_id>/`) bir xil:

```json
{ "type": "presence", "state": "away" }
{ "type": "presence", "state": "active" }
```

Boshqa `state` qiymatlari e'tiborsiz qoldiriladi. Xabarni o'sha paytda ochiq **har bir** ulanishga yuboring.

### Web

`document.visibilitychange` da: `document.hidden` bo'lsa `away`, ko'rinsa `active`. Tab yopilganda ulanish o'zi yopiladi, alohida xabar kerak emas.

```js
document.addEventListener('visibilitychange', () => {
  const msg = JSON.stringify({ type: 'presence', state: document.hidden ? 'away' : 'active' });
  for (const ws of openSockets) if (ws.readyState === WebSocket.OPEN) ws.send(msg);
});
```

Qayta ulanishda: sahifa yashirin bo'lsa, ulangach darhol `away` yuboring.

### Mobil

Ilova holati (`AppState` / lifecycle) fonga o'tganda `away` yuboring yoki ulanishlarni yoping. Ilovaga qaytganda `active` yuboring yoki qayta ulaning. Tizim ilovani fonda to'xtatib qo'ysa, ulanish yopiladi va foydalanuvchi baribir oflayn bo'ladi, lekin bu kechikishi mumkin. Shuning uchun fonga o'tishda `away` ni darhol yuboring.

## Serverdan mijozga

1:1 suhbatdoshlarga (ochiq yoki kutilayotgan shaxsiy chat) va o'quvchini kuzatayotgan kuzatuvchilarga (2026-12-20, faqat `ws/notifications/`), ikki kanal orqali bir xil hodisa keladi:

- `ws/notifications/`: ilova bo'ylab (chat ro'yxati, kontaktlar);
- shu 1:1 xonaning `ws/chat/<room_id>/` ulanishi: chat sahifasi ochiq bo'lsa (2026-12-05 dan).


```json
{ "type": "presence", "user_id": "...", "is_online": false, "last_seen_at": "2026-12-05T14:03:11+05:00" }
```

`is_online: true` bo'lsa `last_seen_at` oldingi qiymat (bo'lishi mumkin `null`).

## REST'dagi qiymatlar

Xona va a'zolar ro'yxatidagi `other_user.is_online`, `other_user.last_seen_at`, a'zolardagi `is_online`, `last_seen_at` shu qoida bo'yicha hisoblanadi. Sahifa ochilganda REST'dan oling, keyin `presence` hodisasi bilan yangilang.

**Chat sarlavhasi sahifani yangilamasdan o'zgarishi kerak.** Sarlavha REST'dagi `other_user` ni faqat boshlang'ich qiymat sifatida ishlatadi. Keyin `presence` hodisasidagi `user_id` sarlavhadagi odamga teng bo'lsa, `is_online` va `last_seen_at` darhol almashtiriladi. Hodisa ikkala kanaldan ham kelishi mumkin, ikkinchisi shunchaki shu qiymatni qayta yozadi. "5 daqiqa oldin" kabi matn taymer bilan (masalan har 30 soniyada) qayta hisoblanadi.

Sarlavha qoidasi:

- `is_online: true` bo'lsa "Hozir onlayn" (yoki "onlayn").
- `is_online: false` bo'lsa `last_seen_at` dan: "hozirgina", "5 daqiqa oldin", "bugun 14:03", "kecha 21:10", "3-dek, 18:40". `null` bo'lsa "yaqinda faol edi".
- WebSocket qayta ulanganda (masalan uzilishdan keyin) ochiq suhbat xonasini REST'dan qayta oling: uzilish paytida kelgan `presence` hodisalari o'tkazib yuborilgan bo'lishi mumkin.

## Bog'liq hujjatlar

- [Bildirishnoma WebSocket](bildirishnomalar.md)
- [Chat WebSocket](chat.md)
- [Ulanish](ulanish.md)
- [WebSocket indeksi](README.md)
