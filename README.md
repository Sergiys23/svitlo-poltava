# Світло Полтава

Android-застосунок і віджет графіків електропостачання для Полтави.

## Архітектура 4.0

- **Kotlin** — нативна точка входу Android, WebView та інтеграція з Android API.
- **Java / AndroidX WorkManager** — фонове отримання графіка та оновлення віджета (поступова міграція на Kotlin).
- **TypeScript** — типізована логіка нормалізації інтервалів і розрахунку наступного перемикання; збирається в JS bundle через esbuild.
- **Python** — серверний збирач графіків у GitHub Actions.
- **JSON** — контракт обміну між збирачем і застосунком.
- **SQLite** — запланований наступний етап для локальної історії; наразі застосунок використовує кеш SharedPreferences/localStorage.

## Потік даних

1. GitHub Actions запускає Python-збирач.
2. Збирач перевіряє доступні публічні джерела та формує `app/src/main/assets/schedule.json`.
3. Android WorkManager отримує JSON, перевіряє дату, чергу та інтервали.
4. Kotlin запускає WebView з інтерфейсом.
5. TypeScript обробляє часові інтервали та таймер, а віджет Android показує наступну подію.

## Розробка

Збірка APK виконується GitHub Actions. TypeScript bundle генерується командою:

```bash
npx --yes esbuild app/src/main/ts/schedule-engine.ts --bundle --format=iife --target=es2017 --outfile=app/src/main/assets/schedule-engine.js
```

Графік є довідковим: публічні агрегатори не гарантують відображення аварійних відключень. Для критичних рішень перевіряйте офіційні повідомлення Полтаваобленерго.