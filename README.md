# CatsDestroyer

Сканер котов PW Classic: ищет арбитраж и дешёвые лоты на [dbase.pwclassic.net](https://dbase.pwclassic.net/cats),
обновляет [сайт](https://xepomond.github.io/CatsDestroyer/) и шлёт уведомления в Telegram.

## Запуск каждые 15 минут

Расписание GitHub (`schedule`) срабатывает раз в 3–8 часов и оставлено только как запасное.
Чтобы сканер работал каждые 15 минут, его должен запускать внешний планировщик:

1. Создайте на GitHub [fine-grained токен](https://github.com/settings/personal-access-tokens/new):
   доступ только к репозиторию `CatsDestroyer`, разрешение **Actions: Read and write**.
2. На [cron-job.org](https://cron-job.org) (или в другом планировщике) создайте задание на каждые 15 минут:
   - URL: `https://api.github.com/repos/Xepomond/CatsDestroyer/actions/workflows/main.yml/dispatches`
   - Метод: `POST`
   - Заголовки: `Authorization: Bearer <токен>`, `Accept: application/vnd.github+json`
   - Тело: `{"ref":"main"}`
3. Успешный ответ — любой код 2xx, после него в разделе Actions появится новый запуск.

У токена есть срок действия: когда он закончится, запуски прекратятся. Не сохраняйте токен в репозитории.

## Настройки

Секреты репозитория: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, необязательный `WEBAPP_URL`.

Пороги уведомлений задаются в `.github/workflows/main.yml`:

- `MIN_PROFIT_ALERT` — минимальная общая прибыль в монетах;
- `MIN_MARGIN_ALERT` — минимальная маржа в процентах, 0 — любая.

Если один и тот же кот продаёт предмет дешевле, чем сам его скупает, приходит отдельное уведомление
при любой прибыли. На сайте пороги не действуют: там видны все вилки.

Одна и та же сделка повторяется не чаще раза в 48 часов, если её прибыль не выросла в 1,5 раза.

## Локально

```
pip install -r requirements.txt
python scanner
python -m http.server -d site
python -m unittest discover tests
```
