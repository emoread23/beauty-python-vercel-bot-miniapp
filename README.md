# BeautyBook Python Vercel Bot + Mini App

Это отдельная Python-версия демо, где один `server.py` отдает Mini App, админку, API и Telegram webhook.

Главная схема для Vercel:

- Mini App открывается по публичному URL Vercel: `/`;
- админка доступна по `/admin`;
- Telegram-бот работает через webhook: `/api/telegram/webhook`;
- endpoint для установки webhook: `/api/telegram/set-webhook?pin=2468`.

Важно: на Vercel нельзя держать постоянно запущенный polling-бот. Поэтому здесь используется правильный для Vercel вариант: Telegram сам присылает события на webhook.

## Структура

```text
beauty-python-vercel-bot-miniapp/
  server.py          # все приложение: Mini App, админка, API, Telegram webhook
  api/index.py       # entrypoint для Vercel Python Function
  requirements.txt
  vercel.json        # все пути переписываются на Python-приложение
  .env.example
```

## Локальный запуск

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python server.py
```

Открой:

- `http://localhost:8000` - Mini App;
- `http://localhost:8000/admin` - админка;
- PIN по умолчанию: `2468`.

## Деплой на Vercel

1. Загрузи папку `beauty-python-vercel-bot-miniapp` в GitHub.
2. Создай проект в Vercel из этой папки.
3. В Environment Variables добавь:
   - `TELEGRAM_BOT_TOKEN` - токен от BotFather;
   - `MINI_APP_URL` - URL проекта, например `https://beauty-demo.vercel.app`;
   - `ADMIN_PIN` - PIN для админки, например `2468`.
4. Нажми Deploy.
5. После деплоя открой:
   - `https://your-project.vercel.app`;
   - `https://your-project.vercel.app/admin`.

## Подключение Telegram-бота

1. Открой `@BotFather`.
2. Создай бота через `/newbot`.
3. Скопируй токен в `TELEGRAM_BOT_TOKEN` на Vercel.
4. В BotFather настрой кнопку Mini App:
   - `/mybots`;
   - выбери бота;
   - `Bot Settings`;
   - `Menu Button` или `Web App`;
   - URL: `https://your-project.vercel.app`.
5. Установи webhook одним из способов:

Через браузер:

```text
https://your-project.vercel.app/api/telegram/set-webhook?pin=2468
```

Через curl:

```bash
curl -X POST "https://your-project.vercel.app/api/telegram/set-webhook?pin=2468"
```

6. Напиши боту `/start`. Он должен прислать кнопку `Открыть онлайн-запись`.

## Хранение данных

Без KV демо работает, но на Vercel serverless-память может сбрасываться. Для показа салонам этого достаточно. Если хочешь, чтобы заявки и изменения админки сохранялись стабильно, подключи Upstash Redis / Vercel KV и добавь:

```env
KV_REST_API_URL=
KV_REST_API_TOKEN=
```

## Что уже работает

- Telegram webhook;
- кнопка открытия Mini App;
- выбор услуги;
- выбор мастера;
- выбор даты;
- расчет свободных слотов;
- имя и телефон клиента;
- создание заявки;
- админка;
- редактирование услуг;
- редактирование мастеров;
- настройка графика;
- закрытые даты;
- статусы заявок.
