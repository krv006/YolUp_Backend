# 2026-11-27: Hamma kurslar vazifalari, materiallar sanog'i, email bilan kirish

**Holat: deploy qilingan (2026-12-24 da tasdiqlandi).**

- `GET /api/v1/homework/assignments/` `course` siz ham ishlaydi: hamma kurslar vazifalari bitta so'rovda.
- Materiallar: guruh va dars papkasidagi `file_count` video yozuv va doskani ham sanaydi; dars qatorida yangi `upload_count` (faqat yuklangan fayllar).
- Email bilan kirish: parol to'g'ri, lekin email tasdiqlanmagan bo'lsa buni bildiruvchi aniq xabar keladi. Frontend `error.message` ni ko'rsatsin.

## Tegishli hujjatlar

- [Vazifalar](../api/homework/vazifalar.md)
- [Material papkalari](../api/materials/papkalar.md)
- [Kirish](../api/auth/kirish.md)
- [CHANGELOG indeksi](../CHANGELOG.md)
