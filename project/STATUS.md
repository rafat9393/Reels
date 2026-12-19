# حالة المشروع

## 1. القرارات السارية

- **2026-12-19، رافت**: نسخة مبسطة من `book-summary-motion` لريل عمودي من 60 إلى 90 ثانية. الرسوم من مكتبات مفتوحة يُختار الأفضل منها
  بعد المعاينة، ثم AniCraft، ثم FilmCraft. الكتابة وتقسيم المشاهد والمراجع المصورة كما في المشروع الأصلي. المهارات وسلسلة العمل وكل شيء
  مكيّف للريلز وأدواته.
- **FilmCraft لا EffectCraft**: المشروع الأصلي يركّب في EffectCraft (`rules/PIPELINE.md` هناك). هنا FilmCraft، محرر الفيديو في عائلة ArtCraft
  نفسها، بطلب رافت، لأن الريل يحتاج تجميعًا وموسيقى وتصديرًا عموديًا لا تركيبًا 2.5D. وفيه إعداد «YouTube Shorts 1080×1920» جاهز.
- **النص العربي في Pillow وحده**: عناوين FilmCraft العربية معطوبة بحسب وثائقه (المشكلة #395)، ونص AniCraft العربي لم يُجرَّب.
  Remotion غير مستعمل هنا.
- **مأخوذ من المشروع الأصلي كما هو أو بتكييف**: قاعدة الجولات، وفحص الأدوات والتوقف بدل الاستبدال، والتحريك داخل الأداة بيد النموذج،
  وكتلة النهاية وملف الحالة، والخطان ببصمتيهما، ومنع التشكيل، وزمن القراءة، والألوان، وطريقة اختيار الأيقونات، و`script_check.py`
  و`image_candidates.py` و`mcp_call.py`.
- **مُسقط من المشروع الأصلي**: VectorCraft ومكتبة الرسوم المخصصة على Drive، وEffectCraft وRemotion، واتجاهات الأسلوب وإطاراته ولوحة القصة
  والأنيماتيك (يحل محلها وصف المشهد ومرجعه المصوّر ولوحة البوابة 2)، وخريطة الفيديو بقوالبها الـ24 (يحل محلها شرط ألا يتكرر التكوين في
  مشهدين متتاليين)، وColab للتصدير.

## 2. الإصدارات المثبتة

| الأداة | الإصدار | المصدر |
|---|---|---|
| AniCraft | 0.3.0 | `storytold/anicraft`، إصدار GitHub، `SHA256SUMS.txt` |
| FilmCraft | 0.21.1 | `storytold/filmcraft`، إصدار GitHub، `SHA256SUMS.txt` |
| Cairo وReadex Pro | `google/fonts` عند `ba5b6e5` | `rules/ARABIC-TEXT.md` §2 |
| Pillow، cairosvg | 13.0.0، 2.9.1 | PyPI |
| المكتبات المحلية الخمس | الالتزامات في `tools/libraries.json` | GitHub |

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

## 4. ملاحظة للمشروع الأصلي

Pillow يترك عند المقاس الفعلي خطوطًا رفيعة شبه شفافة في مواضع وصل الحروف العربية (قيست على Cairo 900 بمقاس 96: شفافية نحو 130 من 255،
2026-12-19). الرسم بأربعة أضعاف ثم التصغير يزيلها (`tools/text_cards.py`). قد يمس ذلك طبقات Pillow النصية في `book-summary-motion` أيضًا.
