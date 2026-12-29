# Работа с репозиторием

## Открыть копию

В готовой папке уже есть Git. Если вы получили отдельный файл с историей, выполните из папки с ним следующую команду, указав свободное имя каталога.

```sh
git clone story-studio.bundle story-studio-local
cd story-studio-local
git tag --list 'story-v*'
git diff story-v04 story-v05 -- episodes/znakomy-golos/voice.txt
```

ZIP содержит дерево готовых файлов без истории Git. Для HTML достаточно распаковать и открыть страницу локально. Все команды ниже исполняются из корня проекта.

Проверки текста работают на Python 3.9+ со стандартной библиотекой. Для работы со звуком нужны ffmpeg и ffprobe в PATH. Для первого запуска с готовым примером сеть и ключи не нужны.

```sh
python3 -B -m unittest discover -s tests -v
K=skills/audio-story-ru
E=episodes/znakomy-golos
python3 "$K/scripts/story.py" release "$E/v07"
python3 tools/handoff.py "$E/v07" build/v07-handoff.json
python3 tools/reader.py "$E/v07" build/read.html --label "Седьмая редакция" --breaks R6 R8 R19 R11 R39 R55 R70
```

У новой истории можно опустить --label и --breaks. По умолчанию на странице указан идентификатор редакции. Если нужны разделители абзацев, укажите ID реплик, перед которыми они появятся.

Повторный выпуск сверяет архив с сохранёнными проверками. Повторный экспорт разрешён при совпадении содержимого. Программа не придумывает недостающие отзывы. Команды не запускают речевую модель.

## Новая тема или новая редакция

Для новой темы укажите свободную папку. Вызов init создаст бриф. Параметр --minutes нужен только по заданию автора. Используйте --mode script явно, так как старый интерфейс init по умолчанию пишет в бриф режим audio.

```sh
K=skills/audio-story-ru
P=work/longitude/v01
python3 "$K/scripts/story.py" init "$P" "Как определяли долготу в море" --mode script
```

При работе над уже принятым текстом вместо init начните с копии шести входов. Эта команда не переносит готовую запись и рецензии, отказывается перезаписывать существующую папку.

```sh
K=skills/audio-story-ru
P=work/znakomy-golos/v08
python3 tools/new_revision.py episodes/znakomy-golos/v07 "$P"
```

Папка work/ предназначена для работы и не попадает в Git. Когда выпуск готов, сохраните проверенный комплект в новой папке episodes/<тема>/<версия>/ и добавьте в индекс контрольные суммы. При изменении основной версии обновите копию voice.txt в папке выпуска и ссылки в документации. Сначала проверьте git status и список добавленных файлов.

## Когда запускать команды

Это последовательность редакторских действий. Между командами работают агенты по [инструкции](../skills/audio-story-ru/SKILL.md). Сначала назначьте координатора. Передайте ему путь к P и объём задания. В колонке «Результат» приведены имена относительно соответствующей папки.

| Когда | Команда или инструкция | Результат |
|---|---|---|
| Задание согласовано | [Исследователь](../skills/audio-story-ru/references/research.md), [эмоциональная идея](../skills/audio-story-ru/references/emotion.md) | P/brief.json, P/research.json |
| Известны пределы фактов | [Два независимых варианта](../skills/audio-story-ru/references/pitch.md) | P/pitch-a.json, P/pitch-b.json |
| Выбран ход, спланированы линии и концовка | Координатор, драматург, редактор финала и [автор](../skills/audio-story-ru/references/writer.md) | P/choice.json, P/draft.json |
| Заполнены все шесть файлов | `python3 "$K/scripts/story.py" freeze "$P"` | R = P/reviews/идентификатор, внутри blind/ |
| [Драматург](../skills/audio-story-ru/references/continuity.md) подготовил R/structure.json | `python3 "$K/scripts/story.py" map "$P"` | M = R/maps/идентификатор карты |
| Карта построена | `python3 "$K/scripts/story.py" ending "$P"` | M/ending-template.json. [Редактор финала](../skills/audio-story-ru/references/ending.md) создаёт рядом ending.json. Повторите команду для проверки. |
| [Ассистент](../skills/audio-story-ru/references/trimmer.md) подготовил M/cuts.json | `python3 "$K/scripts/story.py" cuts "$P"` | Предложения отдельно в M/proposals/ при наличии сокращений |
| Текст после правок не менялся с момента freeze | [Слушатель](../skills/audio-story-ru/references/listener.md) получает лишь R/blind. [Фактчекер](../skills/audio-story-ru/references/checker.md) получает снимок и источники. | R/blind/first-reaction.txt, R/blind/listener.json, R/checker.json |
| Оба первых заключения положительны | [Редактор удержания](attention.md) читает текст, запускает plan и apply. Перейдите к новой P, указанной при apply. | Новый снимок R и R/queue.json |
| После прохода удержания | Повторите map, ending, cuts, слепое чтение и фактчекинг для новых R и M. Отдельно поручите проверку хука и связности трёх слоёв. | R/hook.json и M/layers.json вместе с новыми рецензиями |
| Проверки пройдены, редактор согласен | `python3 "$K/scripts/story.py" release "$P"` | P/ready/идентификатор с текстом, картой, ремарками, решениями и досье |
| Текст принят и есть карта с проверенным финалом | `python3 tools/handoff.py "$P" build/scene-lines.json` | Упорядоченные сцены и реплики. Время неизвестно до записи. |

Исправления вносите в P. Повторяйте проверки по [правилам возврата](process.md#что-повторять-после-правки). Отсутствие независимых проверок обозначайте явно. Для черновика используйте `python3 "$K/scripts/story.py" preview "$P"`. Положительные заключения заполняют проверяющие.

## Если поручена запись

Для принятого текста следуйте [инструкции по голосу](../skills/audio-story-ru/references/voice.md). При отдельном поручении записать уже принятый текст сохраняйте тот же снимок. Для производства возьмите рабочую копию с reviews/ и ready/. Дальше AUDIO означает полный файл конкретного монтажа.

```sh
AUDIO="$P/audio.mp3"
python3 "$K/scripts/audio_check.py" "$AUDIO" --compare "$P/audio.wav"
python3 "$K/scripts/story.py" take "$P" "$AUDIO"
```

Команда take печатает каталог T. Драматург прослушивает файл и пишет T/performance.json. Редактор финала независимо слушает и пишет T/ending.json. Только затем выполните `python3 "$K/scripts/story.py" finish "$P" "$AUDIO"`. Заменили звуковой файл — пройдите take, обе проверки и finish повторно.

Чтобы собрать плеер на имеющемся примере, используйте команду ниже. Разметка times.json принадлежит этой записи.

```sh
mkdir -p build
P=episodes/znakomy-golos/v05
python3 skills/audio-story-ru/scripts/listen.py "$P/ready/d0a0fbe6514edb8c" "$P/audio.mp3" build/v05.html --times "$P/times.json"
```

## Как повторить монтаж

```sh
python3 tools/remix.py all
python3 tools/remix.py v05 --save
```

Программы [монтажа](../production/) привязаны к конкретным дублям. Обёртка воссоздаёт их рабочие пути во временной папке, монтирует из сохранённых исходников и сравнивает формат и отсчёты PCM с архивным WAV. Для v03 требуется готовое начало v02. Ключ --save сохраняет результат в build/v05-preview.wav. При сборке архива на FFmpeg 8.0.1 совпали все пять записей. Другая сборка фильтров или декодера может дать отличия. Требуются libmp3lame и процессор с порядком байтов little-endian.
