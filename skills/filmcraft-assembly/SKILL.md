---
name: filmcraft-assembly
description: Assemble the reel in FilmCraft over MCP: a 1080×1920 30 fps sequence, every scene's PNG sequence back to back, cuts or short dissolves, licensed music under the picture, then export with FilmCraft's "YouTube Shorts 1080×1920" preset and check the file. Stage 05 of WORKFLOW.md, before gate 3.
---

# التجميع والموسيقى والتصدير في FilmCraft (المرحلة 05)

FilmCraft محرر فيديو غير خطي مفتوح المصدر من عائلة ArtCraft نفسها (AniCraft وEffectCraft وVectorCraft)، وكل ما فيه أمر يصل إليه الوكيل
عبر MCP. هنا يحل محل EffectCraft وRemotion في المشروع الأصلي: يجمع المشاهد، ويقطع بينها، ويضع الموسيقى، ويصدّر.

**الحالة**: كل أمر هنا **موثّق** في وثائق FilmCraft (`README.md` و`docs/agents.md` و`docs/architecture.md` في مستودع `storytold/filmcraft`،
الإصدار 0.21.1، قُرئت 2026-12-19)، و**لم يُشغَّل بعد في هذا المشروع**. أول ريل يعاير كل خطوة، وتُكتب النتيجة في `project/STATUS.md` §3.
قبل أول نداء: `command_list {"filter": "sequence"}` ثم `transition` ثم `export`، وما يعيده الإصدار المثبت يغلب ما هنا. لا تستدعِ
`command_list` بلا مرشح.

## 0. اقرأ قبل البدء (إلزامي)

- بطاقة المرحلة `stages/05-filmcraft/STAGE.md`، و`WORKFLOW.md` §3.1 و§3.2.
- `rules/REELS-FORMAT.md` كله، و`rules/LICENSES.md` §4 (الموسيقى).
- جدول المشاهد المعتمد (مدة كل مشهد وانتقاله)، وتقارير `media_check.py seq` لكل مشهد.

## 1. الخادم

```bash
filmcraft-cli mcp --headless
```

- بلا نافذة، بجلسة محرك خاصة به. **لا يحده مجلد بعد** (وثائقه تقول إن جذري القراءة والكتابة لم يُضافا)، فكل مسار يُعطى له مسار داخل
  مجلد الفيديو، ولا يُطلب منه قراءة أو كتابة خارجه.
- الأدوات: `command_list`، و`command_run` (أمر واحد `{id, params}`)، و`command_batch` (أوامر متتالية)، و`doc_inspect`، و`project_inspect`،
  و`sequence_inspect`، و`media_import`، و`render_frame` (إطار PNG عند ثانية).
- الوقت بالثواني في المعطيات (`seconds`)، أو بإطار (`frame`). الوحدة الداخلية tick: 254,016,000,000 في الثانية.
- إن لم يُربط الخادم في العميل: `tools/mcp_call.py start --name film ... --log <video>/edit/filmcraft-calls.jsonl --images <video>/edit/renders`.

## 2. التسلسل والمشاهد

1. `command_run {"id": "file.newSequence", "params": {"name": "<video-id>", "width": 1080, "height": 1920, "fps": 30}}`.
2. `media_import {"paths": ["<video>/scenes/S01/frames/frame_00001.png"], "image_sequence": true}` لكل مشهد: أول إطار من تسلسله، فيُستورد
   التسلسل كله مقطعًا واحدًا. ثم `project_inspect` لمعرفة معرّف كل مقطع ومدته (= إطاراته ÷ 30).
3. `timeline.place {"item": <id>, "track": "V1", "seconds": <بداية المشهد>, "duration": <مدته>}` للمشاهد بترتيبها، متلاصقة بلا فراغ.
   بداية كل مشهد = مجموع مدد ما قبله. والمقطع يقع على شبكة الإطارات.
4. `sequence_inspect`: عدد المقاطع = عدد المشاهد، ولا فراغ، والمدة الكلية = مجموع المدد (60–90 ثانية).
5. احفظ: `file.saveAs {"path": "<video>/edit/reel.fcproj"}`.

## 3. الانتقالات

- **القطع هو الافتراضي** (`rules/REELS-FORMAT.md` §4): لا شيء يُضاف.
- ذوبان من 6 إلى 10 إطارات حيث يقول جدول المشاهد بسببه: الأمر يُعرف بـ`command_list {"filter": "transition"}` (الوثائق تذكر
  `sequence.setTransition` لتعديل انتقال قائم).
- لا انتقال يأكل من زمن قراءة سطر: الذوبان يقع بعد خروج آخر بطاقة في المشهد السابق وقبل دخول أول بطاقة في التالي. افحص ذلك بـ`render_frame`
  عند منتصف الانتقال.

## 4. الموسيقى

- اختيارية. مقطع واحد للريل غالبًا، من مكتبة مرخصة، غير مولّد، بلا كلمات (`rules/LICENSES.md` §4). يُحفظ ملفه وصفحة رخصته في `edit/music/`.
- `media_import {"paths": ["<video>/edit/music/<file>"]}` ثم `timeline.place` على `A1` من الثانية 0، ويُقص عند نهاية الريل.
- خفوت في آخر ثانية إلى ثانيتين (الأمر من `command_list {"filter": "fade"}`)، ولا يبدأ الصوت بقفزة عالية.
- العلوّ النهائي يضبطه إعداد التصدير (§5)، فلا يُرفع مستوى المقطع يدويًا حتى يقصّ.

## 5. التصدير

1. `export.resolve` بإعداد `"YouTube Shorts 1080×1920"` و`"range": "entire"`: يقول عدد الإطارات وما سيُكتب قبل الكتابة. عدد الإطارات = المدة × 30.
2. `command_run {"id": "file.exportMedia", "params": {"path": "<video>/renders/reel-v1.mp4", "preset": "YouTube Shorts 1080×1920", "range": "entire", "wait": true}}`.
   هذا الإعداد مبني في FilmCraft لـ1080×1920 مع ضبط العلوّ عند −14 LUFS (موثّق في `docs/architecture.md`).
   اقرأ `warnings` و`offlineMedia` في الرد: أي مقطع غائب يُرسم مكانه بديل، وهذا عيب يمنع التسليم.
3. `python3 tools/media_check.py video <video>/renders/reel-v1.mp4`: المقاس، و30 إطارًا، والمدة، وH.264 وyuv420p وbt709، والعلوّ والذروة،
   ولوحة لقطات كل 5 ثوانٍ عليها المنطقة الآمنة.

## 6. الجولات

- **الجولة الأولى**: التجميع والتصدير، ثم لوحة اللقطات، و`render_frame` عند كل قطع.
- **المراجعة**: شاهد الريل كاملًا مرتين، مرة والصوت مغلق. هل يُفهم؟ هل الخطاف في أول 3 ثوانٍ؟ هل قطع يقع وسط سطر؟ هل تتكرر فكرة بصرية في
  مشهدين متتاليين؟ هل الموسيقى تتبع الصورة ولا تقصّر سطرًا؟
- **الجولة الثانية** تبدأ بأضعف موضع. ما يحتاج تغيير حركة داخل مشهد يعود إلى المرحلة 04 لذلك المشهد، ثم يُعاد استيراده.
- السجل في `edit/notes.md`.

## 7. ما لا تفعله

- لا تكتب عنوانًا أو نصًا عربيًا بأداة النص في FilmCraft: عناوينه العربية معطوبة (`rules/ARABIC-TEXT.md` §1).
- لا تجمّع بـffmpeg إن تعذّر FilmCraft: توقف وقل أي أمر فشل (`WORKFLOW.md` §3.1). ffmpeg هنا للفحص وحده (`media_check.py`).
- لا تغيّر مدة مشهد في FilmCraft بالتسريع أو الإبطاء: المدة من جدول المشاهد المعتمد، وتغييرها يعود إلى مرحلته.
- لا ترفع الريل ولا تنشره.
