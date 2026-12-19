# المرحلة 03: بطاقات النص

كل سطر في الاسكربت المعتمد صورة PNG شفافة، مشكّلة في Pillow مع libraqm، تدخل AniCraft في المرحلة 04.

- **اقرأ قبل البدء:** `rules/ARABIC-TEXT.md` كله، و`rules/DESIGN.md` §2، و`rules/REELS-FORMAT.md` §2.
- **الأدوات المطلوبة** (`tools/tools_check.py --stage 03`): Pillow مع libraqm، والخطان ببصمتيهما.
- **الأمر**، لكل مجموعة أسطح في الريل مرة (`rules/DESIGN.md` §1: سطح النص للمجموعة، وألوان النص والتمييز لها، و`--only` لأسطر مشاهدها):

```bash
python3 tools/text_cards.py --script <video>/script/script-v2.md --fonts ~/reels/tools/fonts --out <video>/text/v1/hub \
    --surface "#4E2D8B" --ink "#FFFDF9" --accent "#F6C927" --only L00-01,L01-01
python3 tools/text_cards.py --script <video>/script/script-v2.md --fonts ~/reels/tools/fonts --out <video>/text/v1/daylight \
    --surface "#EDDDC8" --ink "#1C1421" --accent "#6E35AE" --only L01-02,L99-01,L99-02
```

  (`metaphor`: `--surface "#20578B"` بألوان `hub`، و`alert`: `--surface "#852938"` بألوان `hub`.)

- **معيار الإنجاز:** الأداة بلا فشل، وكل تنبيه كسر آلي نُظر فيه (حد عبارة، أو `//` في الاسكربت)، و`sheet.png` منظور: الوصل سليم، والكلمة
  المفتاحية ملونة كلها وحدها، والأرقام و% في مواضعها.
- **الجولات:** جولتان، الثانية تبدأ بأضعف بطاقة (كسر سطر غريب، أو بطاقة عريضة تكاد تلمس حد المنطقة الآمنة).
- **ملفات الإثبات:** `cards.json` و`report.txt` و`sheet.png`.
- **لا بوابة**: تتصل بالمرحلة 04. تعديل نص بطاقة يعني تعديل الاسكربت: يعود إلى المرحلة 01 وبوابتها، لا يُصلح في البطاقة.
