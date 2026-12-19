# حالة المشروع

## 1. القرارات السارية

- **2026-12-19، رافت**: ريل عمودي من 60 إلى 90 ثانية لكل كتاب. الرسوم من مكتبات مفتوحة يُختار الأفضل منها بعد المعاينة، ثم AniCraft
  للمشاهد، ثم FilmCraft للتجميع والتصدير.
- **2026-12-19، رافت**: المستودع عام. المنفذ يستنسخه من رابطه ويعمل من `WORKFLOW.md`؛ لا زر استيراد ولا ربط حساب (`README.md`).
- **2026-12-19، رافت**: Reels مشروع مستقل بذاته.
- **2026-12-19، رافت**: تُضاف مكتبات Open Peeps وOpen Doodles وNoto Emoji وTwemoji وgame-icons.net، ويُسمح برخصة CC BY-SA (OpenMoji
  وما يشبهها) لأن الفيديوهات على يوتيوب بلا تحقيق دخل. الريل الذي فيه عنصر CC BY-SA يُنشر كله برخصة CC BY-SA 4.0 بسطر في الوصف
  (`rules/LICENSES.md` §1). NC وND وGPL والرخص المجهولة ما زالت ممنوعة.
- **النص العربي في Pillow وحده**: عناوين FilmCraft العربية معطوبة بحسب وثائقه (المشكلة #395 في مستودعه)، ونص AniCraft العربي لم يُجرَّب.

## 2. الإصدارات المثبتة

| الأداة | الإصدار | المصدر |
|---|---|---|
| AniCraft | 0.3.0 | `storytold/anicraft`، إصدار GitHub، `SHA256SUMS.txt` |
| FilmCraft | 0.21.1 | `storytold/filmcraft`، إصدار GitHub، `SHA256SUMS.txt` |
| Cairo وReadex Pro | `google/fonts` عند `ba5b6e5` | `rules/ARABIC-TEXT.md` §2 |
| Pillow، cairosvg | 13.0.0، 2.9.1 | PyPI |
| المكتبات المحلية الإحدى عشرة | الالتزامات في `tools/libraries.json` | GitHub |

## 3. ما لم يُجرَّب بعد

- [ ] تثبيت AniCraft وFilmCraft بـ`install_tools.sh` وبدء خادمي MCP وإجابتهما `tools_check.py` (نُزّل الأرشيفان وطابقا `SHA256SUMS.txt`
  في 2026-12-19، ولم يُشغَّلا).
- [ ] AniCraft: `file.import_to_library` لـSVG من Fluent Emoji وأيقونة خطية، و`library.place`، والتحريك بالمفاتيح والتخفيف، و`doc.set_stage`
  للسطح، وPNG بطاقة النص كـbitmap، و`file.export_png_sequence` بـ1080×1920 وزمنه على المعالج.
- [ ] AniCraft: تجزئة رسم إلى أجزاء متحركة (`skills/anicraft-reels/SKILL.md` §5).
- [ ] FilmCraft: `media_import` بـ`image_sequence`، و`timeline.place`، والذوبان، وخفوت الموسيقى، و`file.exportMedia` بإعداد YouTube Shorts،
  وأن الإعداد يضبط العلوّ عند −14 LUFS ويوسم bt709.
- [ ] `vectors.py search --online` على شبكة تصل إلى Iconify وOpenverse وWikimedia Commons.
- [ ] أرقام المنطقة الآمنة (`rules/REELS-FORMAT.md` §2) وأحجام النص (`rules/ARABIC-TEXT.md` §3) على هاتف حقيقي بعد أول نشر.
- [ ] اختبار نص AniCraft العربي (`rules/ARABIC-TEXT.md` §7).
- [ ] السلسلة كاملة على كتاب حقيقي.

## 4. خطوط الوصل في النص العربي

Pillow مع raqm يرسم السطر العربي قناعًا واحدًا (رسمه بـ`ImageDraw.text` وبـ`font.getmask` أعطى النتيجة نفسها)، ومع ذلك يترك عند المقاس
الفعلي خطوطًا رأسية رفيعة شبه شفافة حيث تتصل الحروف. القياس (2026-12-19، ثمانية أسطر بكل الرموز، عمود فيه بكسل أقل من 235 بين بكسلين
معتمين لثلاثة صفوف متتالية):

| الطريقة | Cairo 900 مقاس 96 | Cairo 700 مقاس 72 | Readex Pro (50–62) |
|---|---|---|---|
| المقاس الفعلي | 45 عمودًا، أشدها 132 | 40 عمودًا، أشدها 59 | 0 |
| أربعة أضعاف ثم تصغير | 1، أشدها 192 | 11، أشدها 225 | 0 |
| ثمانية أضعاف ومرشح أقصى 3 بكسل ثم تصغير (المعتمد) | 0 | 0 | 0 |

`tools/text_cards.py` يعمل بالطريقة الثالثة، ويفشل أي بطاقة فيها خط وصل.
