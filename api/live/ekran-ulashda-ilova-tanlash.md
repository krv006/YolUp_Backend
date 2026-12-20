# Ekran ulashishda ilova tanlash

Foydalanuvchi ekran ulashganda ochiq ilovalardan birini (masalan Telegram yoki Chrome) tanlaydi va faqat o'sha ko'rinadi. O'qituvchi va
o'quvchi uchun bir xil.

Tanlash oynasini brauzer yoki operatsion tizim chiqaradi. Web sahifa ochiq ilovalar ro'yxatini o'qiy olmaydi, shuning uchun uni o'zingiz
chizmang, tizim oynasini to'g'ri sozlama bilan oching. Backendda alohida endpoint yo'q: tanlangan oyna oddiy `screen_share` treki bo'lib
boradi.

| Qurilma | Bitta ilovani tanlash |
|---|---|
| Kompyuter: Chrome, Edge | Bor: tab, oyna yoki butun ekran |
| Kompyuter: Firefox, Safari | Bor: oyna yoki butun ekran (tab alohida chiqmasligi mumkin) |
| Android ilova | Android 14 va undan yangisida, qurilma qo'llasa. Eskisida faqat butun ekran |
| iPhone, iPad ilova | Yo'q, iOS faqat butun ekranni beradi |
| Telefon brauzeri | Ekran ulashishning o'zi ishlamaydi, ilova kerak |

## Web

```js
await room.localParticipant.setScreenShareEnabled(true, {
  video: { displaySurface: 'window' },  // oyna "Ilovalar" bo'limidan ochiladi, foydalanuvchi boshqasini ham tanlay oladi
  audio: true,
  surfaceSwitching: 'include',          // ulashib turib boshqa tabga almashtirish
  selfBrowserSurface: 'exclude',        // dars tabining o'zi ro'yxatda chiqmasin (cheksiz ko'zgu)
  systemAudio: 'include',
  contentHint: 'detail',                // matn tiniq bo'lsin; video ko'rsatilsa 'motion'
});
```

- `displaySurface` faqat tavsiya, tanlov foydalanuvchida qoladi. `preferCurrentTab: true` ni qo'ymang: u tanlovni bitta tabga toraytiradi.
- Kod tugma bosilganda ishga tushsin, oldidan uzoq so'rov kutilmasin. Aks holda brauzer oynani ochmaydi.
- Nima tanlanganini bilish: `track.mediaStreamTrack.getSettings().displaySurface` -> `window`, `browser` yoki `monitor`.
- Foydalanuvchi oynani bekor qilsa `NotAllowedError` keladi. Buni xato deb ko'rsatmang, tugma oddiy holatiga qaytsin.
- Ovoz odatda faqat tab (Windows'da butun ekran ham) ulashilganda boradi, ilova oynasi ovozsiz bo'lishi mumkin. Buni kichik yozuvda aytib
  qo'ying.
- macOS'da brauzerga bir marta tizim sozlamalaridan "Screen Recording" ruxsati kerak.

## Android ilova

Android 14+ da tizim oynasining o'zi "Bitta ilova" yoki "Butun ekran" ni so'raydi.

- `MediaProjectionManager.createScreenCaptureIntent()` ni **parametrsiz** chaqiring. `MediaProjectionConfig.createConfigForDefaultDisplay()`
  berilsa, bitta ilova varianti yo'qoladi. Ishlatayotgan LiveKit/WebRTC paketingiz qaysi birini chaqirishini tekshiring.
- `mediaProjection` turidagi foreground service shart.
- Ulashilayotgan ilova o'lchami o'zgarishi mumkin: `onCapturedContentResize` ni, ilova yashirilganda `onCapturedContentVisibilityChanged` ni
  qayta ishlang.

## iPhone va iPad

Apple bitta ilovani tanlashga ruxsat bermaydi. Broadcast Upload Extension (ReplayKit) butun ekranni ulashadi. Boshlashdan oldin
ogohlantiring: "Butun ekraningiz ko'rinadi, bildirishnomalarni o'chirib qo'ying".

## Ulashish paytida

- Doim ko'rinadigan chiziq: "Ekraningiz ulashilmoqda" va "Boshqa ilova", "To'xtatish" tugmalari.
- "Boshqa ilova": yangi oynani oching va tanlangandan keyin trekni almashtiring (`track.replaceTrack`), shunda ko'rish uzilmaydi. Bekor
  qilinsa eski ulashish davom etsin.
- Tanlangan ilova yopilsa trek `ended` bo'ladi: ulashishni to'xtating va `POST /api/v1/live/release-media/ {lesson_id, kind: "screen"}`
  (o'qituvchi so'ragan bo'lsa `screen-access/<id>/stop/`) ni chaqiring.
- Ilova kichraytirilsa (minimize) tasvir qotib qolishi mumkin. "Ilovani kichraytirmang" deb eslating.
- Ko'ruvchida video `object-fit: contain` bilan chiqsin, chunki oyna o'lchami har xil va o'zgarib turadi.

## Cheklovlar

- Masofadan boshqarish faqat butun ekran ulashilganda ishlaydi ([ekran-sorash.md](ekran-sorash.md)). Boshqarish so'ralgan bo'lsa
  `displaySurface: 'monitor'` bering.
- O'qituvchining dars yozuvi uchun olinadigan ekran tasviri alohida. Uning sozlamalariga tegmang, aks holda yozuvga dars o'rniga
  tanlangan ilova tushib qoladi.

## Bog'liq hujjatlar

- [O'quvchi ekranini so'rash](ekran-sorash.md)
- [Mikrofon, kamera va ekran ruxsati](media-sorovlari.md)
- [Modul indeksi](README.md)
