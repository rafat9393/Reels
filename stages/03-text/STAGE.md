# المرحلة 03: بطاقات النص

كل سطر في الاسكربت المعتمد صورة PNG شفافة، مشكّلة في Pillow مع libraqm، تدخل AniCraft في المرحلة 04.

- **اقرأ قبل البدء:** `rules/ARABIC-TEXT.md` كله، و`rules/DESIGN.md` §2، و`rules/REELS-FORMAT.md` §2.
- **الأدوات المطلوبة** (`tools/tools_check.py --stage 03`): Pillow مع libraqm، والخطان ببصمتيهما.
- **الأمر**، لكل سطح في الريل مرة (بألوان النص والتمييز لذلك السطح، و`--only` لأسطر مشاهده):

```bash
python3 tools/text_cards.py --script <video>/script/script-v2.md --fonts ~/reels/tools/fonts --out <video>/text/v1/dark \
    --surface "#0F071C" --ink "#FFFDF9" --accent "#F6C927" --only L00-01,L01-01
python3 tools/text_cards.py --script <video>/script/script-v2.md --fonts ~/reels/tools/fonts --out <video>/text/v1/cream \
    --surface "#F2DEC8" --ink "#1C1421" --accent "#6E35AE" --only L01-02,L99-01,L99-02
```

- **معيار الإنجاز:** الأداة بلا فشل، وكل تنبيه كسر آلي نُظر فيه (حد عبارة، أو `//` في الاسكربت)، و`sheet.png` منظور: الوصل سليم، والكلمة
  المفتاحية ملونة كلها وحدها، والأرقام و% في مواضعها.
- **الجولات:** جولتان، الثانية تبدأ بأضعف بطاقة (كسر سطر غريب، أو بطاقة عريضة تكاد تلمس حد المنطقة الآمنة).
- **ملفات الإثبات:** `cards.json` و`report.txt` و`sheet.png`.
- **لا بوابة**: تتصل بالمرحلة 04. تعديل نص بطاقة يعني تعديل الاسكربت: يعود إلى المرحلة 01 وبوابتها، لا يُصلح في البطاقة.
