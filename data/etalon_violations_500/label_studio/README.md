# Label Studio — разметка 100 PHOTO

Поля по `docs/label_spec_v1.md`.  
Цель: **30 surface / 70 hard**. Amazon-категория в карточке — только подсказка.

## 1. Поднять LS локально

```powershell
pip install label-studio "sentry-sdk<3"
$env:LABEL_STUDIO_LOCAL_FILES_SERVING_ENABLED = "true"
$env:LABEL_STUDIO_LOCAL_FILES_DOCUMENT_ROOT = (Resolve-Path .\data\etalon_violations_500\photos_local).Path
label-studio start
```

Если `TypeError: Unknown option 'send_default_pii'` — снова:

```powershell
pip install "sentry-sdk<3"
```

(LS 1.23.x не совместим с sentry-sdk 3.)

Откроется http://localhost:8080

## 2. Проект

1. Create Project → имя `photo_etalon_100`.
2. **Labeling Setup** → Code → вставить содержимое `label_config.xml` → Save.
3. **Import** → загрузить `photo_tasks.json`.
4. Разметить 100 кадров.

Критерии surface/hard: surface = запрет явно на кадре; hard = двусмысленно / STAGE / CROP / выглядит как разрешённое.

## 3. Экспорт

Export → JSON. Сохранить как  
`data/etalon_violations_500/label_studio/exports/photo_ls_export.json`

```powershell
python scripts/export_photo_labels_from_ls.py
```

→ `data/etalon_violations_500/photo_labels.json`

## 4. Счётчик 30/70

После экспорта скрипт печатает counts. Пока размечаете: roughly 1 surface на ~2–3 hard.

## Файлы

| файл | роль |
|---|---|
| `label_config.xml` | схема разметки |
| `photo_tasks.json` | 100 задач |
| `../photos_local/markup_*.png` | бинарники (gitignore) |
