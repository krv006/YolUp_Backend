# Vazifa topshirilganda o'qituvchiga hodisa

O'quvchi vazifani topshirishi bilan o'qituvchining ochiq ekrani (masalan "0 / 1") jonli yangilanadi.

## Qachon yuboriladi

Topshiriq AI tekshiruviga yuborilganda (`status: checking`) o'qituvchiga darhol `homework_submitted` keladi. AI ishlamasa yoki o'chiq bo'lsa, avvalgidek faqat `homework_pending_review` ("baholashingiz kerak") keladi. AI natijasi tayyor bo'lgach `homework_pending_review` alohida keladi.

| `kind` | `description` (namuna) | `link_type` | `link_id` |
|---|---|---|---|
| `homework_submitted` | `«Algebra»: Ali Valiyev «Kasrlar» vazifasini topshirdi.` | `assignment` | vazifa id |

`data`: `{assignment_id, submission_id}`.

`homework_submitted` faqat ilova ichida keladi: push va email yuborilmaydi (2026-12-26).

## Frontend nima qiladi

`homework_submitted` kelganda topshiriqlar sanog'ini va topshiriqlar ro'yxatini qayta so'rang. Baholash tugmasini `homework_pending_review` yoki `can_review` bo'yicha yoqing ([baholash](baholash.md)).

## Bog'liq hujjatlar

- [Vazifani topshirish](topshirish.md)
- [AI tekshiruv](ai-tekshiruv.md)
- [Modul indeksi](README.md)
