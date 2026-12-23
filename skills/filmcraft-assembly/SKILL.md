---
name: filmcraft-assembly
description: Assemble the reel in FilmCraft from one script of commands run in a single command: a 1080×1920 30 fps sequence, every scene's PNG sequence back to back, cuts or short dissolves, music under the picture and sound effects on its moments; look closer and try fine edits over MCP, then export with FilmCraft's "YouTube Shorts 1080×1920" preset and check the file. Stage 08 of WORKFLOW.md, before gate 8.
---

# التجميع والموسيقى والتصدير في FilmCraft (المرحلة 08)

هنا تُجمع المشاهد ويُقطع بينها، وتوضع الموسيقى والمؤثرات، ويُصدَّر الريل. الأوامر من وثائق FilmCraft 0.21.1. قبل السكربت، من MCP (§6):
`command_list {"filter": "sequence"}` ثم `transition` ثم `export` (لا تستدعه بلا مرشح)، وما خالف ما هنا يُكتب (`WORKFLOW.md` §3.2).

## 0. اقرأ قبل البدء (إلزامي)

- `stages/08-filmcraft/STAGE.md`، و`WORKFLOW.md` §3.1 و§3.2، و`rules/REELS-FORMAT.md` كله.
- المشاهد المعتمدة (`script/scenes-v<k>.md`)، و`voice/timings.json`، وتقارير `media_check.py seq` لكل مشهد.

## 1. سكربت التجميع

`edit/reel.jsonl`، في كل سطر أمر `{"id": "<الأمر>", "params": {...}}`، يبني المشروع من أوله في كل تشغيل:

```bash
python3 tools/craft_run.py --show 3-4 <video>/edit/reel-run.jsonl -- filmcraft-cli --save-as <video>/edit/reel.fcproj run <video>/edit/reel.jsonl
```

- يقف عند أول خطأ ويسمّي سطره، ولا يحفظ. والأوامر لا يحدها مجلد، فكل مسار داخل مجلد الفيديو.
- الوقت بإطار (`frame`) أو بالثواني (`seconds`)؛ والمدة كائن: `{"frame": 203}` أو `{"seconds": 6.76}`، لأن الرقم وحده يُقرأ tick (254,016,000,000 في الثانية).

## 2. التسلسل والمشاهد

1. `file.newSequence {"name": "<video-id>", "width": 1080, "height": 1920, "fps": 30}`، ثم
   `prefs.set {"key": "media.indeterminateTimebase", "value": "30"}` قبل أول استيراد (الافتراضي 29.97).
2. `file.import {"paths": ["<video>/scenes/S01/frames/frame_00001.png", ...], "imageSequence": true}`: أول إطار من تسلسل كل مشهد بترتيبها، فيُستورد
   كل تسلسل مقطعًا واحدًا. ثم `file.import {"paths": [...]}` للصوت والموسيقى والمؤثرات. شغّل السكربت بهذه الأسطر وحدها أول مرة: الرد فيه
   معرّفات المقاطع بترتيب المسارات وعدد إطارات كل تسلسل، وإعادة البناء تعيدها نفسها.
3. `timeline.place {"item": <id>, "track": "V1", "frame": <start_frame>, "duration": {"frame": <frames>}}` للمشاهد بترتيبها، والرقمان من
   `voice/timings.json`، فتتلاصق بلا فراغ. لا تُسرَّع ولا تُبطَّأ.
4. بعد البناء `sequence_inspect` (§6): عدد المقاطع = عدد المشاهد، **وترتيبها ترتيب المشاهد** (مصدر كل مقطع `scenes/S<nn>/frames` بالترتيب)، وبداية
   كل مقطع = `start_frame` مشهده، ولا فراغ. `media_check.py video` لا يرى ترتيب المقاطع، فهذا الفحص هنا.

## 3. الانتقالات

- القطع افتراضي (`rules/REELS-FORMAT.md` §3). الذوبان بـ`command_list {"filter": "transition"}` (و`sequence.setTransition` لتعديل انتقال قائم).
- FilmCraft لا يتحقق من إطارات زائدة خلف القطع، والمشاهد مصدّرة بطولها بالضبط: فالذوبان يأخذ من آخر
  إطارات السابق وأول إطارات التالي أنفسها، ولا يغيّر مدة مشهد. افحصه بـ`render_frame` عند منتصفه.

## 4. الموسيقى والمؤثرات الصوتية [ملزم]

للريل موسيقى ومؤثرات صوتية، ومصدرها يقرره المنفذ لكل صوت (رافت، 2026-12-20).

- الموسيقى في `edit/music/`، والمؤثرات في `edit/sfx/` باسم المشهد واللحظة (`S02-1.6-in.wav`)، لكل لحظة لها «الصوت» في «تسلسل الظهور».
- `edit/sound.md` جدول واحد: الملف، ومن أين جاء، والمشهد واللحظة وزمنها في الريل، والمستوى.

**الوضع في FilmCraft** (الأوامر من `command_list {"filter": "audio"}` و`"gain"` و`"fade"`):

1. **التعليق الصوتي** على مسار وحده من الثانية 0 كما سلّمه رافت، بلا قص ولا تسريع.
2. الموسيقى على `A1` من الثانية 0، تُقص عند نهاية الريل.
3. المؤثرات على `A2` (و`A3` إن تداخلت)، كل مؤثر عند بداية المشهد (`start` في `timings.json`) + زمن اللحظة في تسلسل الظهور.
4. المستويات (`rules/REELS-FORMAT.md` §1). العلوّ النهائي يضبطه إعداد التصدير (§5)، فلا يُرفع مستوى مقطع يدويًا حتى يقصّ.

## 5. التصدير

من المشروع الذي حفظه السكربت:

```bash
python3 tools/craft_run.py <video>/edit/export-run.json -- filmcraft-cli --project <video>/edit/reel.fcproj \
    exec file.exportMedia '{"path": "<video>/renders/reel-v1.mp4", "preset": "YouTube Shorts 1080×1920", "range": "entire"}'
```

1. قبله `export.resolve` بالمعطيات نفسها: يقول عدد الإطارات قبل الكتابة (= مجموع `frames`).
2. الإعداد يضبط العلوّ عند −14 LUFS. و`FAIL` مع `offlineMedia`: مقطع غائب رُسم مكانه بديل، وهذا يمنع التسليم.
3. `python3 tools/media_check.py video <video>/renders/reel-v1.mp4 --timings <video>/voice/timings.json`.

## 6. MCP: النظر من قرب والتعديل الدقيق

```bash
filmcraft-cli mcp
```

- بلا نافذة افتراضيًا، **ويرفض راية `--headless`**.
- بعد كل بناء يُفتح المشروع من جديد، لأن الجلسة تعمل على نسختها: `command_run {"id": "file.open", "params": {"path": "<video>/edit/reel.fcproj"}}`.
- الأدوات: `command_list`، و`command_run` (أمر واحد `{id, params}`)، و`project_inspect`، و`sequence_inspect`، و`render_frame` (إطار PNG عند ثانية).
- إن لم يُربط الخادم في العميل: `tools/mcp_call.py start --name film ... --log <video>/edit/filmcraft-calls.jsonl --images <video>/edit/renders`.
