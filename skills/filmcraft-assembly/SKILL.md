---
name: filmcraft-assembly
description: Assemble the reel in FilmCraft. Make its music and sound effects, write one short script for what is decided here (transitions, grain, music, sounds, levels), and run tools/reel.py, which lays the scenes and the voice on their timings, runs the script, checks where everything stands, then exports with FilmCraft's "YouTube Shorts 1080×1920" preset and checks the file, in one command. Stage 08 of WORKFLOW.md, before gate 8.
---

# التجميع والموسيقى والتصدير في FilmCraft (المرحلة 08)

الموسيقى والمؤثرات أولًا (§2)، ثم سكربت قصير وأمر واحد يجمع الريل ويفحصه ويصدّره. الأوامر من وثائق FilmCraft 0.21.1، ومعطيات أي أمر:
`python3 tools/craft_run.py --params filmcraft-cli sequence. transition`.

## 0. اقرأ قبل البدء (إلزامي)

- `stages/08-filmcraft/STAGE.md`، و`WORKFLOW.md` §3.1 و§3.2، و`rules/REELS-FORMAT.md` كله.
- المشاهد المعتمدة (`script/scenes-v<k>.md`)، و`voice/timings.json`، و`learned.md`.

## 1. الأمر

```bash
python3 tools/reel.py <video> [--look 12.4,30]
python3 tools/reel.py <video> --out <video>/renders/reel-v1.mp4
```

كلاهما يبني المشروع من أوله، والثاني يصدّره بعده ويفحص الملف:

1. **ما تحسمه توقيتات الصوت تضعه الأداة**: التسلسل، وكل مشهد في مكانه على `V1`، وصوت رافت كاملًا على `A1` من الثانية 0.
2. **ما يقرره المنفذ في `edit/reel.jsonl`**: الانتقالات والحبيبات (§3)، والموسيقى والمؤثرات ومستوياتها (§2). الصيغة والأسماء في `--help`.
3. **قبل التصدير** تقف الأداة ولا تصدّر إن خالف مشهد ترتيب الصوت أو بدايته أو طوله، أو نُقل صوت رافت أو قُص، أو تجاوز شيء آخر مشهد، أو غاب ملف.
4. **الملف**: `media_check.py`، بأرقامه ولوحة لقطاته في `renders/qa/`.

- الأمر المرفوض يُطبع بسطره ومعطياته. والإصلاح في السكربت، ثم التشغيل من جديد.
- `--look` يرسم إطارات من قرب قبل التصدير، في `edit/renders/`.
- الوقت بإطار (`frame`) أو بالثواني (`seconds`)؛ والمدة كائن: `{"frame": 203}` أو `{"seconds": 6.76}`، لأن الرقم وحده يُقرأ tick (254,016,000,000 في الثانية).

## 2. الموسيقى والمؤثرات الصوتية [ملزم]

للريل موسيقى ومؤثرات صوتية، ومصدرها يقرره المنفذ لكل صوت (رافت، 2026-12-20).

- الموسيقى في `edit/music/`، والمؤثرات في `edit/sfx/` باسم المشهد واللحظة (`S02-1.6-in.wav`)، لكل لحظة لها «الصوت» في «تسلسل الظهور».
- `edit/sound.md` جدول واحد: الملف، ومن أين جاء، والمشهد واللحظة وزمنها في الريل، والمستوى.
- في السكربت (`--params filmcraft-cli audio gain fade`): الموسيقى على `A2` من الثانية 0، وتُقص عند نهاية الريل. والمؤثرات على `A3` (و`A4` إن تداخلت)، كل مؤثر
  عند بداية المشهد (`start` في `timings.json`) + زمن اللحظة في تسلسل الظهور.
- المستويات (`rules/REELS-FORMAT.md` §1). العلوّ النهائي يضبطه إعداد التصدير عند −14 LUFS، فلا يُرفع مستوى مقطع يدويًا حتى يقصّ.

## 3. الانتقالات والحبيبات

- القطع افتراضي (`rules/REELS-FORMAT.md` §3). الذوبان من أوامر `transition` (و`sequence.setTransition` لتعديل انتقال قائم).
- FilmCraft لا يتحقق من إطارات زائدة خلف القطع، والمشاهد مصدّرة بطولها بالضبط: فالذوبان يأخذ من آخر
  إطارات السابق وأول إطارات التالي أنفسها، ولا يغيّر مدة مشهد. يُنظر إلى منتصفه بـ`--look`.
- **حبيبات خفيفة على المشاهد كلها** تمنع تشرّط التدرجات بعد الضغط: `effects.apply {"clips": ["@scenes"], "effect": "noise"}`، ثم
  `effects.setParam {"clip": "@scenes", "effect": "noise", "param": "amount", "value": 3}`، ومثله `"param": "color", "value": false`.

## 4. MCP: تجربة قيمة قبل كتابتها

```bash
python3 tools/mcp_call.py start --name film --server "filmcraft-cli mcp" --log <video>/edit/filmcraft-calls.jsonl --images <video>/edit/renders
python3 tools/mcp_call.py call --name film command_run '{"id": "file.open", "params": {"path": "<video>/edit/reel.fcproj"}}'
```

- بلا نافذة افتراضيًا، **ويرفض راية `--headless`**. وبعد كل بناء يُفتح المشروع من جديد، لأن الجلسة تعمل على نسختها.
- الأدوات: `command_list`، و`command_run` (أمر واحد `{id, params}`)، و`project_inspect`، و`sequence_inspect`، و`render_frame` (إطار PNG عند ثانية).
