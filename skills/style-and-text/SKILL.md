---
name: style-and-text
description: Before any animation, put four genuinely different looks for the reel on one board, made from its own drawings and lines, and choose one; then turn every line of the script into a transparent Arabic text card, in its colours and its place on its scene's own drawing. Stage 05 of WORKFLOW.md, and whenever a line, its colour or its place changes later.
---

# لوحة الأنماط، ثم بطاقات النص

## 1. أربعة أنماط

أربعة تنفيذات مختلفة فعلًا للنظام البصري المعتمد: في الضوء، والألوان، والملمس، والعمق، وقرب الكاميرا. على لحظة واحدة من المشهد الذي يختاره المنفذ نموذجًا للمرحلة 06، وهو أول
مشاهد رسمه. من رسوم الريل نفسها وأسطره: كل نمط رسم المشهد كله بخلفيته ولون نصه معه، بخريطة ألوان (`recolour`) أو بنسخة من سكربت الرسم بضوء أو ملمس آخر.

```bash
python3 tools/style_board.py draw <video>      # من style/board-v1.json؛ صيغته في --help
python3 tools/style_board.py pick <video> --choose 3 --why "..." --rejected "1: ...; 2: ...; 4: ..."
```

المنفذ يختار ويكتب لماذا. وإن خالف المختار الرسوم المعتمدة، تُعاد به كلها قبل البطاقات (المرحلة 04): خريطة ألوانه في آخر سكربت كل رسم، `select.all` ثم `recolor.apply {"map": {...}}`،
أو ضوؤه وملمسه في خطواته. وتُعتمد مع النمط في البوابة 5.

## 2. بطاقات النص

`text/cards-v1.json` للريل كله، يقرر فيه المنفذ وصورة كل رسم (`drawing*.png`) أمامه: لون نصه وكلمته المفتاحية، ومكان كل سطر حيث يهدأ الرسم (`rules/DESIGN.md` §3).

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
