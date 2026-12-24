# 2026-12-24: o'quvchi va ota-ona bir xil test o'rtachasini ko'radi

**Holat: main.**

## Nima o'zgardi

O'quvchining o'z statistikasida test o'rtachasi endi har testning **eng so'nggi urinishidan** hisoblanadi. Avval hamma
urinishlar qo'shilardi, shuning uchun o'quvchi va ota-ona bitta farzand uchun har xil son ko'rardi.

## Endpointlar

| Method | Yo'l (o'quvchi) | Qiymati o'zgargan maydonlar |
|---|---|---|
| GET | `/api/v1/analytics/me/` | `avg_percentage`, `courses[].test_avg` |
| GET | `/api/v1/analytics/me/trends/?period=` | `quiz_avg_score` |

Maydon nomlari va turlari o'zgarmadi. `attempt_count` va `recent_attempts[]` avvalgidek hamma urinishlarni ko'rsatadi.

## Frontend nima qiladi

Kod o'zgarishi shart emas. O'rtacha yonida izoh bo'lsa: "har testning oxirgi natijasi bo'yicha".
