---
name: filmcraft-assembly
description: Assemble the reel in FilmCraft over MCP: a 1080×1920 30 fps sequence, every scene's PNG sequence back to back, cuts or short dissolves, music under the picture and sound effects on its moments, then export with FilmCraft's "YouTube Shorts 1080×1920" preset and check the file. Stage 08 of WORKFLOW.md, before gate 8.
---

# التجميع والموسيقى والتصدير في FilmCraft (المرحلة 08)

FilmCraft محرر فيديو، وكل ما فيه أمر يصل إليه الوكيل عبر MCP. هنا تُجمع المشاهد ويُقطع بينها، وتوضع الموسيقى والمؤثرات، ويُصدَّر الريل.

الأوامر من وثائق FilmCraft 0.21.1 (`README.md` و`docs/agents.md` و`docs/architecture.md`)، ولم تُشغَّل بعد في هذا المشروع. قبل أول نداء:
`command_list {"filter": "sequence"}` ثم `transition` ثم `export` (لا تستدعه بلا مرشح)، وما يعيده الإصدار المثبت يغلب ما هنا، وما خالفه
يُكتب في ملف الحالة، قسم «ما خالف المهارات».

## 0. اقرأ قبل البدء (إلزامي)

- `stages/08-filmcraft/STAGE.md`، و`WORKFLOW.md` §3.1 و§3.2، و`rules/REELS-FORMAT.md` كله.
- جدول المشاهد المعتمد، وتقارير `media_check.py seq` لكل مشهد.

## 1. الخادم

```bash
filmcraft-cli mcp
```

- بلا نافذة افتراضيًا، **ويرفض راية `--headless`**. **لا يحده مجلد بعد**، فكل مسار يُعطى له داخل مجلد الفيديو.
- الأدوات: `command_list`، و`command_run` (أمر واحد `{id, params}`)، و`command_batch` (أوامر متتالية)، و`doc_inspect`، و`project_inspect`،
  و`sequence_inspect`، و`media_import`، و`render_frame` (إطار PNG عند ثانية).
- الوقت بإطار (`frame`) أو بالثواني (`seconds`)؛ والمدة كائن: `{"frame": 203}` أو `{"seconds": 6.76}`، لأن الرقم وحده يُقرأ tick (254,016,000,000 في الثانية).
- إن لم يُربط الخادم في العميل: `tools/mcp_call.py start --name film ... --log <video>/edit/filmcraft-calls.jsonl --images <video>/edit/renders`.
  (`WORKFLOW.md` §3.2).

## 2. التسلسل والمشاهد

1. `command_run {"id": "file.newSequence", "params": {"name": "<video-id>", "width": 1080, "height": 1920, "fps": 30}}`.
2. `command_run {"id": "prefs.set", "params": {"key": "media.indeterminateTimebase", "value": "30"}}` قبل أول استيراد (الافتراضي 29.97)، ثم
   `media_import {"paths": ["<video>/scenes/S01/frames/frame_00001.png"], "image_sequence": true}` لكل مشهد: أول إطار من تسلسله، فيُستورد
   التسلسل كله مقطعًا واحدًا. ثم `project_inspect` لمعرفة معرّف كل مقطع ومدته (= إطاراته ÷ 30).
3. `timeline.place {"item": <id>, "track": "V1", "frame": <start_frame>, "duration": {"frame": <frames>}}` للمشاهد بترتيبها، والرقمان من
   `voice/timings.json`، فتتلاصق بلا فراغ.
4. `sequence_inspect`: عدد المقاطع = عدد المشاهد، **وترتيبها ترتيب المشاهد** (مصدر كل مقطع `scenes/S<nn>/frames` بالترتيب)، وبداية كل
   مقطع = `start_frame` مشهده، ولا فراغ. `media_check.py video` لا يرى ترتيب المقاطع، فهذا الفحص هنا.
5. احفظ: `file.saveAs {"path": "<video>/edit/reel.fcproj"}`.

## 3. الانتقالات

- القطع افتراضي (`rules/REELS-FORMAT.md` §3). الذوبان بـ`command_list {"filter": "transition"}` (و`sequence.setTransition` لتعديل انتقال قائم).
- FilmCraft لا يتحقق من إطارات زائدة خلف القطع (`crates/edit/src/transitions.rs`)، والمشاهد مصدّرة بطولها بالضبط: فالذوبان يأخذ من آخر
  إطارات السابق وأول إطارات التالي أنفسها، ولا يغيّر مدة مشهد. افحصه بـ`render_frame` عند منتصفه.

## 4. الموسيقى والمؤثرات الصوتية [ملزم]

قرار رافت (2026-12-20): للريل موسيقى ومؤثرات صوتية، ومصدرها يقرره المنفذ لكل صوت، بلا مصدر محدد. وكل ريل بتعليق رافت الصوتي (`voice/`).

- الموسيقى في `edit/music/`، والمؤثرات في `edit/sfx/` باسم المشهد واللحظة (`S02-1.6-in.wav`)، لكل لحظة لها «الصوت» في «تسلسل الظهور».
- `edit/sound.md` جدول واحد: الملف، ومن أين جاء، والمشهد واللحظة وزمنها في الريل، والمستوى.

**الوضع في FilmCraft** (الأوامر من `command_list {"filter": "audio"}` و`"gain"` و`"fade"`؛ لم تُجرَّب بعد):

0. **التعليق الصوتي** على مسار وحده من الثانية 0 كما سلّمه رافت، بلا قص ولا تسريع.
1. الموسيقى على `A1` من الثانية 0، تُقص عند نهاية الريل.
2. المؤثرات على `A2` (و`A3` إن تداخلت)، كل مؤثر عند بداية المشهد (`start` في `timings.json`) + زمن اللحظة في تسلسل الظهور.
3. المستويات (`rules/REELS-FORMAT.md` §1). العلوّ النهائي يضبطه إعداد التصدير (§5)، فلا يُرفع مستوى مقطع يدويًا حتى يقصّ.

## 5. التصدير

1. `export.resolve` بإعداد `"YouTube Shorts 1080×1920"` و`"range": "entire"`: يقول عدد الإطارات قبل الكتابة (= مجموع `frames`).
2. `command_run {"id": "file.exportMedia", "params": {"path": "<video>/renders/reel-v1.mp4", "preset": "YouTube Shorts 1080×1920", "range": "entire", "wait": true}}`.
   الإعداد يضبط العلوّ عند −14 LUFS. `warnings` و`offlineMedia` في الرد: أي مقطع غائب يُرسم مكانه بديل، وهذا يمنع التسليم.
3. `python3 tools/media_check.py video <video>/renders/reel-v1.mp4 --scenes <video>/script/scenes-v<k>.md --timings <video>/voice/timings.json`.

## 7. ما لا تفعله

- لا تكتب نصًا عربيًا بأداة النص في FilmCraft: عناوينه العربية معطوبة (`rules/ARABIC-TEXT.md` §1).
- لا تجمّع بـffmpeg إن تعذّر FilmCraft (`WORKFLOW.md` §3.1). ffmpeg هنا للفحص وحده.
- لا تغيّر مدة مشهد بالتسريع أو الإبطاء.
