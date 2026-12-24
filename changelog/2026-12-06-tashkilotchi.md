# 2026-12-06: jonli darsda boshqaruvni o'quvchiga topshirish (tashkilotchi)

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Boshqaruvni topshirish va qaytarib olish

**Endpointlar:** yangi `POST /api/v1/live/host/transfer/` va `POST /api/v1/live/host/reclaim/`; `POST /api/v1/live/token/`
javobi; `ws/board/<lesson_id>/`.

**Nima o'zgardi:** o'qituvchi jonli darsdan chiqib ketayotganda boshqaruvni guruhdagi o'quvchiga topshira oladi. O'quvchi
xonada o'qituvchi huquqlarini oladi: media ruxsatlari, ovozsiz qilish, chetlatish va doska. Darsni yakunlash faqat
o'qituvchida qoladi. O'qituvchi qaytib kirganda huquqlarni qaytarib oladi.

**So'rov/javob farqi:**

- Ikki yangi endpoint.
- Token javobida yangi `host` (`{id, name}` yoki `null`) va `is_host` maydonlari.
- Yangi WS hodisasi `{"type": "host_changed", "host": ...}`.
- Xona boshqaruv endpointlari (`allow-share`, `mute-all`, `mute`, `camera-off-all`, `grant-*`, `deny-*`, `invite`, `ban`,
  `unban`, `signals`, `media-mode` PATCH, doska `sheet`, `grant`, `revoke`) endi tashkilotchiga ham ochiq. Boshqa
  o'quvchilarga avvalgidek 403.

**Frontend nima qiladi:**

- Chiqish oynasiga "Boshqaruvni topshirib chiqish" qo'shiladi, unda o'quvchi tanlanadi va tasdiqlash so'raladi.
- `host_changed` kelganda boshqaruv tugmalari `is_host` bo'yicha ko'rsatiladi yoki yashiriladi.
- O'qituvchi qaytib kirganda `host` bo'lsa, «Huquqlarni qaytarib olasizmi?» oynasi chiqadi.

Batafsil: [Tashkilotchi](../api/live/tashkilotchi.md).

## Tegishli hujjatlar

- [Tashkilotchi](../api/live/tashkilotchi.md)
- [Darsga ulanish](../api/live/darsga-ulanish.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
