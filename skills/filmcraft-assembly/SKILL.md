---
name: filmcraft-assembly
description: Make the reel's music and sound effects, write one short script for what is decided in assembly (sounds, levels, transitions, grain), and run one command that lays the scenes, Rafat's voice and every sound on their timings in FilmCraft, checks where everything stands, exports with FilmCraft's own Shorts preset and checks the file; then write the publishing package. Holds the command recipes proven on FilmCraft 0.21.1. Stage 06 of WORKFLOW.md.
---

# التجميع والصوت والتصدير في FilmCraft

ما تضعه الأداة وحدها، وما يُكتب في `edit/reel.jsonl`، وأوامر البناء والتصدير وما يفشلها: شرح `tools/reel.py`. وهنا الأصوات، والوصفات التي ثبتت، وحزمة النشر.

## 1. الموسيقى والمؤثرات

- لكل ريل موسيقى تحته كله ومؤثرات على لحظاته.
- الموسيقى في `edit/music/`، والمؤثرات في `edit/sfx/`: مؤثر لكل لحظة لها «الصوت» في بطاقتها، بالاسم الذي يعطيه لها فتح المرحلة. الاسم هو المكان: مؤثر
  ذروته بعد بدايته يُسمّى أبكر بقدرها.
- **المستويات**: صوت رافت أعلى ما في الريل، والموسيقى تحته وترتفع بين الجمل، والمؤثرات فوق الموسيقى ولا تغطي كلمة. والعلوّ النهائي (−14 LUFS) يضبطه التصدير.

## 2. الوصفات

البداية بـ`"frame"` أو `"seconds"`، والمدة كائن منهما: `{"frame": 203}`، لأن الرقم وحده لا يُقرأ إطارًا ولا ثانية.

```json
{"id": "file.import", "params": {"paths": ["edit/music/bed.wav"]}, "as": "bed"}
{"id": "timeline.place", "params": {"item": "@bed", "track": "A2", "frame": 0, "duration": {"frame": <إطارات الريل>}}, "as": "music"}
{"id": "clip.audioGain", "params": {"clips": ["@music"], "mode": "set", "db": -12}}
{"id": "clip.audioGain", "params": {"clips": ["@S02-1.6"], "mode": "set", "db": -8}}
{"id": "sequence.applyAudioTransition", "params": {"clip": "@music", "edge": "out", "frames": 45}}
```

| المطلوب | الخطوات |
|---|---|
| الموسيقى تخفت تحت الصوت | `essentialSound.setType {"clips": ["@voice"], "type": "dialogue"}`، و`"music"` لـ`@music`؛ ثم `essentialSound.set {"clips": ["@music"], "values": {"ducking.reduceDb": -10, "ducking.fadeS": 0.3}}` (سالبة، والموجبة تلغي الخفوت)؛ ثم `essentialSound.generateDucking {"clips": ["@music"]}` |
| حبيبات تمنع تشرّط التدرجات بعد الضغط، على المشاهد كلها | `effects.apply {"clips": ["@scenes"], "effect": "noise"}`، ثم `effects.setParam {"clip": "@scenes", "effect": "noise", "param": "amount", "value": 3}`، ومثله `"param": "color", "value": false` |
| ذوبان بين مشهدين | `sequence.applyVideoTransition {"clip": "@S04", "edge": "in", "frames": 12, "effect": "cross_dissolve"}` |

القطع بين المشاهد هو الأصل، إلا وصلًا كُتب في البطاقة. والذوبان يأخذ من آخر السابق وأول التالي أنفسهما فيظهر نصاهما معًا، فلا يمر فوق سطر لم ينته نطقه، ويُنظر إلى منتصفه بـ`--look`.

وتجربة قيمة على ما بُني، قبل كتابتها:

```bash
python3 tools/mcp_call.py start <video> filmcraft
python3 tools/mcp_call.py call filmcraft command_run '{"id": "clip.audioGain", "params": {"clips": [12], "mode": "set", "db": -14}}'
python3 tools/mcp_call.py call filmcraft render_frame '{"seconds": 12.4, "max_side": 1920}'
```

## 3. حزمة النشر

`publish/package-v<k>.md`: ثلاثة عناوين والموصى به، كل منها 100 حرف على الأكثر؛ ووصف 5000 حرف على الأكثر؛ وثلاث لحظات للغلاف بأزمنتها.
