---
name: text-cards
description: Turn every line of the script into a transparent Arabic text card, in its colours and its place on its scene's own drawing, with its typing steps. Stage 05 of WORKFLOW.md, and whenever a line, its colour or its place changes later.
---

# بطاقات النص

`text/cards-v1.json` للريل كله، يقرر فيه المنفذ وصورة كل رسم (`drawing*.png`) أمامه: لون نصه وكلمته المفتاحية، ومكان كل سطر (`rules/ARABIC-TEXT.md` §3).

```json
{"S01": {"drawing": "N01", "ink": "<لون النص>", "accent": "<لون الكلمة المفتاحية>",
         "lines": {"L01-01": {"x": <وسط السطر>, "y": <وسط السطر>}, "L01-02": {...}}}, "S02": {...}}
```

```bash
python3 tools/text_cards.py <video>                  # أو بعض المشاهد: --scenes S04,S07
```

- الأداة تقيس التباين والمنطقة الآمنة على ما خلف الحروف، وتصنع خطوات الكتابة، وتعرض المشاهد بنصوصها في `sheet.png` وصفحاته، وتُفتح كلها.
- المكان نفسه يأخذه المشهد في AniCraft، ويُقاس التباين هناك من جديد على ما يتحرك خلف النص.
- في الورقة: هل يزاحم سطر بؤرة الرسم؟ وهل كسر السطر عند حد العبارة؟ وهل الرقم وعلامة `%` في موضعهما من السطر العربي؟
