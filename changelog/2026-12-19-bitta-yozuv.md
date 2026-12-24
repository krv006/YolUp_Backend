# 2026-12-19: bitta dars, bitta yozuv

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

## 1. Dars davomidagi `finalize` yozuvni yopmaydi

**Endpointlar:** `POST /api/v1/lessons/<id>/recording/video/finalize/`, `POST /api/v1/lessons/<id>/recording/audio/finalize/`

**Nima o'zgardi:** avval ekran ulashish dars o'rtasida to'xtab, ikkala `finalize` yuborilsa, yozuv o'sha zahoti yopilib guruhga
ketar, darsning qolgan qismi unga kirmas edi. Endi yozuv faqat dars tugagach birlashtiriladi va guruhga bir marta boradi.

**So'rov/javob farqi:** yo'q (`204`).

**Frontend nima qiladi:**

- Ekran ulashish yoki sahifa qayta ochilganda shu darsning o'ziga yangi `session` (`index` 0 dan) bilan yuklashda davom eting.
- Yozuv davom etsin deb yangi dars yaratmang: har bir darsning o'z yozuvi bo'ladi, ikki darsniki qo'shilmaydi.
- Darsni faqat o'qituvchi "Yakunlash" ni bosganda `finish` qiling. Sahifa yopilishi yoki ulanish uzilishida `finish` yubormang.
- Dars tugagach oxirgi bo'laklarni yuborib bo'lib, ikkala `finalize` ni yuboring.

## 2. "Chatga yuborish" takrorlanmaydi

**Endpoint:** `POST /api/v1/lessons/<id>/recording/share/`

**Nima o'zgardi:** yozuv guruhga avtomatik yoki qo'lda yuborilgan bo'lsa, ikkinchi xabar yaratilmaydi. Xabar o'chirilgan bo'lsa,
qayta yuboriladi.

**So'rov/javob farqi:** shakli o'zgarmagan (`201 {ok, message_id}`), lekin `message_id` avvalgi xabarniki bo'lishi mumkin.

**Frontend nima qiladi:** javobdan keyin chatga o'zingiz xabar qo'shmang, `message_id` bo'yicha mavjud xabarni oching.

## Tegishli hujjatlar

- [Dars yozuvini yuklash](../api/lessons/yozuv-yuklash.md)
- [Dars yozuvini ko'rish](../api/lessons/yozuvni-korish.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
