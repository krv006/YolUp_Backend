# 2026-12-24: noma'lum WebSocket manzili toza rad etiladi

**Holat: deploy qilingan (2026-12-24).**

## Nima o'zgardi

Mavjud bo'lmagan WebSocket manziliga ulanish (masalan id o'rnida `undefined`) server xatosi (`500`) emas, rad javobi oladi
(handshake `403`, server tomonida yopilish kodi `4404`).

## Endpointlar

`/ws/chat/<room_id>/`, `/ws/board/<lesson_id>/`, `/ws/notifications/` o'zgarmaydi.

## Frontend nima qiladi

Id hali ma'lum bo'lmasa (`undefined`) WebSocket ochmang va REST so'rovini ham yubormang.
