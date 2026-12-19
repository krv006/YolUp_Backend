# EdTech — server buyruqlari (docker compose prod).
# Ishlatish: make <target>   (masalan: make fake)
COMPOSE = docker compose -f docker-compose.prod.yml

.PHONY: help deploy update remote up down build logs applog errlog ps fake seed-users reset-db wipe-data superuser migrate shell dbshell

help:  ## Buyruqlar ro'yxati
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

deploy:  ## To'liq deploy: nginx stop, .env, build, up (serverda ishlatiladi)
	bash scripts/deploy.sh

update:  ## Serverda bitta buyruqda yangilash (APP/MEDIA/bitta serverni o'zi aniqlaydi; aniq: SERVER=app|media|single)
	SERVER=$(SERVER) bash scripts/update.sh

remote:  ## Lokal kompyuterdan serverga deploy (ssh: pull + build + up)
	bash scripts/deploy-remote.sh

up:  ## Stack'ni ko'tarish (build bilan)
	$(COMPOSE) up -d --build

down:  ## Stack'ni to'xtatish
	$(COMPOSE) down

logs:  ## Barcha konteyner loglarini kuzatish
	$(COMPOSE) logs -f

applog:  ## Backend fayl logi (logs/app.log) — jonli kuzatish
	$(COMPOSE) exec backend tail -n 100 -f logs/app.log

errlog:  ## Faqat xatolar (logs/errors.log) — jonli kuzatish
	$(COMPOSE) exec backend tail -n 100 -f logs/errors.log

ps:  ## Servislar holati
	$(COMPOSE) ps

fake:  ## Fake data: teacher / perents / student (parol: 1)
	$(COMPOSE) exec backend sh -c "python manage.py migrate --noinput && python manage.py seed_fake"

seed-users:  ## Ikki serverli prod (APP): boshlang'ich hisoblar — 7 o'qituvchi, student1-3, parent1-3 (parol: 1, bog'lanmagan)
	cd deploy/app_server && docker compose exec -T web python manage.py seed_users

reset-db:  ## Ikki serverli prod: HAMMA ma'lumotni o'chirish (avval MEDIA RS 4000, keyin APP RS 2000; zaxira + seed_users)
	SERVER=$(SERVER) bash scripts/reset_db.sh

wipe-data:  ## Ikki serverli prod (APP): hisoblar (login/parol) qoladi, qolgan hamma ma'lumot o'chadi (zaxira bilan)
	bash scripts/wipe_keep_users.sh

superuser:  ## Django admin superuser yaratish
	$(COMPOSE) exec backend python manage.py createsuperuser

migrate:  ## Migratsiyalarni qo'lda ishga tushirish
	$(COMPOSE) exec backend python manage.py migrate

shell:  ## Django shell (backend konteyner ichida)
	$(COMPOSE) exec backend python manage.py shell

dbshell:  ## Postgres psql shell
	$(COMPOSE) exec db psql -U edtech -d edtech
