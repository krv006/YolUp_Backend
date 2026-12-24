# 2026-12-20: o'qituvchi o'quvchi ekranini so'raydi

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Ekranni ko'rish

**Endpoint:** `POST /api/v1/live/lesson/<lesson_id>/screen-access/`, `POST /api/v1/live/screen-access/<id>/accept|decline|stop/`

**Nima o'zgardi:** avval o'quvchi ekranini faqat o'zi ulasha olardi. Endi o'qituvchi so'raydi, o'quvchi rozi bo'lsa ruxsat o'zi ochiladi
(`allow-share/` kerak emas). Ikkalasi ham istalgan payt to'xtatadi.

**So'rov/javob farqi:** yangi endpointlar va `ws/board/<lesson_id>/` da yangi `screen_access` hodisasi. Eskilari o'zgarmagan.

**Frontend nima qiladi:** o'qituvchida o'quvchi menyusiga "Ekranini so'rash" tugmasi, o'quvchida rozilik oynasi.

## 2. Masofadan boshqarish

**Endpoint:** o'sha, `{"control": true}` bilan

**Nima o'zgardi:** boshqarish uchun so'rov, alohida rozilik va to'xtatish (`stop/ {"control_only": true}`).

**So'rov/javob farqi:** `access.control_requested`, `access.control`.

**Frontend nima qiladi:** brauzer kompyuterni boshqara olmaydi, o'quvchida desktop ilova kerak. U tayyor bo'lguncha boshqarish tugmasini
ko'rsatmang. Buyruqlar formati va majburiy xavfsizlik tekshiruvlari hujjatda.

## Tegishli hujjatlar

- [O'quvchi ekranini so'rash va masofadan boshqarish](../api/live/ekran-sorash.md)
- [Doska WebSocket hodisalari](../websocket/doska.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
