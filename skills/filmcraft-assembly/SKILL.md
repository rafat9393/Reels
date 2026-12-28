---
name: filmcraft-assembly
description: Assemble the reel in FilmCraft with its music and sounds, export it, and write its publishing package. Stage 06.
---

# التجميع في FilmCraft

## 1. الموسيقى والمؤثرات

- يختار المنفذ الموسيقى والمؤثرات ويأتي بها: موسيقى تحت الريل كله في `edit/music/`، ومؤثر في `edit/sfx/` لكل سطر `sound` في سكربتات المشاهد، بالاسم الذي يعطيه له الفتح. الاسم هو المكان: مؤثر ذروته بعد بدايته يُسمّى أبكر بقدرها.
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
| ذوبان بين مشهدين | `sequence.applyVideoTransition {"clip": "@S04", "edge": "in", "frames": 12, "effect": "cross_dissolve"}` |

القطع بين المشاهد هو الأصل، إلا وصلًا كُتب في «التحول». والذوبان يأخذ من آخر السابق وأول التالي أنفسهما فيظهر نصاهما معًا، فلا يمر فوق سطر لم ينته نطقه، ويُنظر إلى منتصفه بـ`--look`.

## 3. حزمة النشر

`publish/package-v<k>.md`: ثلاثة عناوين والموصى به، كل منها 100 حرف على الأكثر؛ ووصف؛ وثلاث لحظات للغلاف بأزمنتها.
