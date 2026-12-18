# Світло Полтава для iPhone

## Архітектура

Android, iOS та PWA використовують один контракт даних: `app/src/main/assets/schedule.json`.
Python-збирач `scripts/update_schedule.py` публікує цей файл у головну гілку. iOS та PWA читають його з raw GitHub URL; Android продовжує отримувати той самий файл у своїй збірці/фоновому оновленні.

```
Публічні джерела Полтаваобленерго / агрегатор
                  |
           Python collector
                  |
 app/src/main/assets/schedule.json  (єдиний JSON контракт)
          /            |            \
 Android app      iOS app + Widget   iPhone PWA
 Java/Kotlin      SwiftUI/WidgetKit  HTML/CSS/JS
```

## Дані та безпека

- Черги 1.1–6.2 читаються з `queues[queue].outages`.
- Інтервали задані хвилинами від початку доби; `end: 1440` означає 24:00.
- Непідтверджені черги не перетворюються на вигаданий статус.
- Клієнти відхиляють дані старші за 3 години та дані з майбутнім часом отримання.
- Джерело є публічним агрегатором; Telegram-повідомлення використовується як додаткова звірка, а не як доказ офіційного підтвердження кожного інтервалу.

## Налаштування iOS

1. Потрібен Mac з Xcode 15+ та XcodeGen.
2. Відкрий термінал у корені репозиторію.
3. Виконай:
   `brew install xcodegen`
   `cd ios && xcodegen generate`
   `open SvitloPoltava.xcodeproj`
4. У Xcode вибери свій Apple Developer Team для двох targets.
5. Переконайся, що App Groups capability містить `group.ua.svitlopoltava.shared` для app і widget extension.
6. Запусти scheme `SvitloPoltava` на iPhone або симуляторі.

Bundle IDs:
- App: `ua.svitlopoltava.ios`
- Widget extension: `ua.svitlopoltava.ios.widget`

Для публікації в App Store потрібні Apple Developer Program, підписання та перевірка Apple. CI збирає лише unsigned simulator build і не може замінити підписаний реліз.

## Віджет iOS

WidgetKit віддає medium family. Час до наступної події показує системний `Text(date, style: .timer)`, тому цифри змінюються без перезавантаження віджета. WidgetKit сам вирішує, коли оновити timeline; 15 хвилин у коді є бажаною частотою, а не гарантією iOS.

## PWA

Після увімкнення GitHub Pages з GitHub Actions сторінка буде доступна за адресою:
`https://sergiys23.github.io/svitlo-poltava/`

На iPhone відкрий її в Safari → Поділитися → На початковий екран. PWA кешує оболонку та останній графік, але на iOS це не створює WidgetKit-віджет. Для нативного віджета встановлюється iOS app.
