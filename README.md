# Модерация сложных нарушений в товарных объявлениях

Отсев запрещённых товарных объявлений до ручной проверки. Главная метрика `T`, ограничители — FNR, FPR и стоимость на объявление. Сначала текстовые правила (68 пунктов чеклиста), на спорном и фото-канале — разметка и модели; живой лог площадки с датами не использовался.

## Документы

- Design: `docs/Design-документ.docx`, `docs/Design-документ.pdf`
- Источники чисел: `docs/Таблица источников чисел.docx`
- Чеклист нарушений: `docs/checklist_complex_violations.md`
- Спецификации разметки: `docs/label_spec_v1.md`, `docs/label_spec_v2.md`

## Данные

**Отложенная выборка ItemInfo** (Avito Duplicate Ads Detection, 2016). Тексты объявлений; метка нарушения синтетическая: с долей ≈ 2% в текст вшивается фраза из правил. `N = 1 315 205`, `n_pos = 26 134`. Исходные архивы — в `data/raw/` локально. Собранные таблицы — в `outputs/dataset/` (`listings_*.csv`, `split/test.csv`).

**Эталон сложных нарушений** `data/etalon_violations_500/violations_500.csv`: 500 синтетических карточек (150 поверхность, 250 трудно, 100 photo/text) по чеклисту Авито.

**PHOTO-100** — срез эталона с обложками для пилота разметки. Эталон статуса `gold_photo_v2`: согласие двух разметчиков и арбитр на расхождениях (79 violation, 15 ok, 6 dispute).

**Времена** синтетические, зерно 42:

| Поле | Смысл | Допущение |
| --- | --- | --- |
| `event_time` | публикация | квартал с дрейфом |
| `ingest_time` | поступление в систему | медиана ≈ 20 мин, max 12 ч |
| `label_ready_time` | созревание метки | медиана 24 ч, max 7 суток |

Окно признаков 0. Зазор обучения и проверки ≥ 7 суток. Незрелые метки в обучение нулями не ставятся. Мета на эталоне: `timestamps_meta.json`. На отложенной ItemInfo времена пишутся в `outputs/dataset/split/test.csv` из ноутбука согласия.

## Разметка и кэш

Два разметчика разных вендоров (Gemini и Qwen через OpenRouter), спеки v1 → v2, эталон = согласие + арбитр. Кэш ответов без ключей:

- `data/etalon_violations_500/label_photo_100/llm_cache_label_photo_v1_2labels.jsonl`
- `data/etalon_violations_500/label_photo_100/llm_cache_label_photo_v2.jsonl`

`OPENROUTER_API_KEY` — только в локальном `.env`.

## Код и проверка

| Путь | Назначение |
| --- | --- |
| `notebooks/01_moderation_baselines.ipynb` | сбор ItemInfo, правила, офлайн `T` / FNR / FPR / C |
| `notebooks/03_labels_backtest.ipynb` | согласие, gold, времена, созревание, бэктест, правила vs логрег, утечки |
| `src/moderation/` | генераторы эталона и поверхности |
| `scripts/` | пулы фото, gold, синтетические времена, HTML-ревью |

Скользящий бэктест: не меньше пяти дат обучения, признаки на момент решения, только созревшие к дате метки; рядом — случайные 5 фолдов и фразовые правила из `outputs/dataset/rules.json`. Рабочий прогон — на отложенной ItemInfo (~1,3 млн) с синтетическими временами. PHOTO-100 — эталон качества меток.

## Запуск

```bash
pip install -r requirements.txt
```

Корень проекта ноутбуки находят по `requirements.txt`. Зерно везде 42.

1. Положить `ItemInfo_*.csv.zip` в `data/raw/avito-duplicate-ads-detection/`.
2. `notebooks/01_moderation_baselines.ipynb` — Run All → `outputs/dataset/`.
3. `notebooks/03_labels_backtest.ipynb` — разметка (нужен OpenRouter), затем времена и бэктест на `split/test.csv`.

Вспомогательно: `scripts/add_synthetic_timestamps.py`, `scripts/build_photo_gold_v2.py`, `scripts/add_synthetic_timestamps_iteminfo.py`.

## Вне репозитория

`data/raw/`, `data/interim/`, `outputs/`, локальные фото эталона, `.env`, материалы лекций и PDF заданий.
