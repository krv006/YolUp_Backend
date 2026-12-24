# Ovozli xonada gapirish tartibi: hamma gapiradi yoki qo'l ko'tarib

**Sana:** 2026-12-24
**Holat:** main

## Nima o'zgardi

Xona egasi gapirish tartibini tanlaydi (`speak_mode`):

- `open` (standart, avvalgi xulq): hamma mikrofonini o'zi ochib gapiradi.
- `raise_hand`: o'quvchi tinglovchi bo'lib kiradi; qo'l ko'taradi, xona egasi ruxsat bergachgina gapiradi.

## Mijozda nima qilinadi

1. Xona ochish oynasiga tanlov qo'shing: "Hamma gapiradi" / "Qo'l ko'tarib". `POST /api/v1/voice-rooms/` ga `speak_mode` yuboring.
2. `join` javobidagi `can_speak: false` bo'lsa mikrofonni yoqishga urinmang, "Qo'l ko'tarish" tugmasini ko'rsating.
3. Ruxsat berilganda yoki olinganda LiveKit `ParticipantPermissionsChanged` hodisasini beradi: mikrofon tugmasini shunga qarab yoqing yoki o'chiring.
4. Ruxsat berilganda mikrofon o'zi yonmasin: foydalanuvchi bosib (yoki bosib turib) gapirsin.
5. Tavsiya (ikkala tartibda): xonaga mikrofoni o'chiq holda kiring. "Bosib turib gapirish" yoki "bosib qo'yib gapirish" faqat mijozda qilinadi, server so'rovi kerak emas (`setMicrophoneEnabled`).
6. Suhbat davomida tartibni almashtirish: `POST /api/v1/voice-rooms/<id>/speak-mode/`.

Batafsil: [gapirish tartibi](../api/voice-rooms/gapirish-tartibi.md).
