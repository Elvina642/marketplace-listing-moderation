# Арбитр: 39 расхождений PHOTO v2

Папка с фото: `arbiter_39_photos/`  
Таблица с текстом и ответами A/B: `arbiter_39_manifest.csv`  
Конфиг LS (две метки): `label_config_arbiter_39.xml`

## 1. Собрать папку (если ещё нет)

```powershell
cd C:\Users\elvin\Yandex.Disk\проекты\course_moderation
python scripts\prepare_arbiter_39_photos.py
```

## 2. Поднять Label Studio

```powershell
cd C:\Users\elvin\Yandex.Disk\проекты\course_moderation
.\.venv\Scripts\Activate.ps1
pip install label-studio "sentry-sdk<3"
label-studio start
```

Откроется http://localhost:8080

## 3. Новый проект

1. **Create Project** → имя `arbiter_photo_39_v2`
2. **Labeling Setup** → Code → вставить **только** `label_config_arbiter_39.xml` → Save  
   Не бери `label_config.xml` (там `$image` + `$hint_text` → Import jpg падает).
3. **Import** — один из вариантов:
   - **jpg:** все файлы из `arbiter_39_photos\` (нужен конфиг только с `$image`)
   - **или JSON:** `arbiter_39_import.json` (надёжнее; путь к фото внутри)
4. Рядом держите открытым `arbiter_39_manifest.csv` — там title, description и что сказали A/B  
   Имя файла = `NN_photo_...` → колонка `file` / `item_id` в CSV

## 4. Что ставить

Только две метки, как в пилоте:

| label_status | смысл |
|---|---|
| violation | отклонить |
| ok | принять |
| dispute | всё ещё спорно / себе на потом |
| unknown | фото/текст не читаются |

`rule_point` — номер из списка; при `ok` / `unknown` выберите пустой пункт `""`.

## 5. Экспорт

Export → JSON → сохранить в  
`data\etalon_violations_500\label_studio\exports\arbiter_39_export.json`
