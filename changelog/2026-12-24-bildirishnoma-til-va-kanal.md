# 2026-12-24: chat bildirishnomalari, kirishdagi til, bitta kanal

**Holat: deploy qilingan (2026-12-24).**

## 1. Chat bildirishnomasi ilova ochiq bo'lsa ham keladi

**Nima o'zgardi:** xabar telefonga shu chatni hozir ochib turmagan hamma a'zoga boradi (avval ilova yoki brauzer istalgan sahifada ochiq bo'lsa push yuborilmasdi). Telefonga cheklov 30 soniyadan 3 soniyaga tushdi; bir suhbatning push'lari bitta `tag` (`chat:<xona_id>`) ostida keladi. O'qituvchi qo'lda yuborgan vazifa kartasi ham push beradi.

**Mobil nima qiladi:**
- ochiq turgan chat uchun `ws/chat/<xona_id>/` ulanishini ushlab turing, ilova fonga o'tganda darhol `{"type":"presence","state":"away"}`, qaytganda `"active"` yuboring (aks holda o'sha chatdan push kelmaydi);
- ilova ochiq paytda kelgan push'ni ko'rsatish yoki ko'rsatmaslikni o'zingiz hal qiling.

**Web:** brauzer push'i o'zgarmadi (faqat oflayn foydalanuvchiga).

## 2. Kirish ekranida tanlangan til saqlanadi

**Nima o'zgardi:** login, ro'yxatdan o'tish, Google/Apple, 2FA va akkaunt almashtirishda so'rovning `Accept-Language` sarlavhasi (`uz`, `ru`, `en`) `preferred_language` ga yoziladi.

**Frontend/mobil nima qiladi:** `Accept-Language` da ekranda ko'rinayotgan tilni yuboring. Foydalanuvchi tilni sozlamada almashtirsa `PATCH /auth/me/` `{preferred_language}` yuboring.

## 3. Bitta o'qituvchida bitta kanal

**Endpoint:** `POST /api/v1/chat/channels/`

**Nima o'zgardi:** kanali bor o'qituvchi ikkinchisini ochsa `400` (`details.detail`). Kanal o'chirilgach yana bitta ochish mumkin. Avval ochilgan ortiqcha kanallar o'chirilmaydi.

**Frontend/mobil nima qiladi:** kanali bor o'qituvchida "Kanal ochish" tugmasini yashiring yoki xato matnini ko'rsating.

## 4. Kanal materiallar ro'yxatida chiqmaydi

**Endpoint:** `GET /api/v1/materials/channels/`

**Nima o'zgardi:** doim `[]`. Kanal fayllari kanal chatida va `materials/channels/<id>/` da ochiladi.

**Frontend/mobil nima qiladi:** materiallar sahifasidan kanal bo'limini olib tashlash mumkin.
