# 2026-12-20: ekran ulashishda bitta ilovani tanlash

**Holat: backend o'zgarmagan, ish frontend va mobil tomonda.**

## 1. Ilova tanlash

**Endpoint:** yo'q, tanlash oynasini brauzer yoki operatsion tizim chiqaradi.

**Nima o'zgardi:** yangi talab. Foydalanuvchi butun ekran o'rniga ochiq ilovalardan birini (Telegram, Chrome) tanlab ulasha olishi kerak.

**So'rov/javob farqi:** yo'q.

**Frontend nima qiladi:**

- Web: `setScreenShareEnabled(true, { video: { displaySurface: 'window' }, ... })`, to'liq sozlamalar hujjatda.
- Android: Android 14+ da "Bitta ilova" varianti chiqishi uchun konfiguratsiyani butun ekranga majburlamang.
- iOS: faqat butun ekran, foydalanuvchini oldindan ogohlantiring.
- Hammasida: "Boshqa ilova" va "To'xtatish" tugmalari.

## Tegishli hujjatlar

- [Ekran ulashishda ilova tanlash](../api/live/ekran-ulashda-ilova-tanlash.md)
- [O'quvchi ekranini so'rash](../api/live/ekran-sorash.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
