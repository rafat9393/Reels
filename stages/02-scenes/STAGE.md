# المرحلة 02: النظام البصري للريل، ثم المشاهد

من الاسكربت المعتمد: النظام البصري أولًا (`rules/DESIGN.md` §1)، ثم المشاهد على توقيت صوت رافت.

## 0. تعليق رافت الصوتي أولًا [ملزم]

وصل مع «التالي» على البوابة 1، والحالة `voice: supplied`؛ وإلا يطلبه المنفذ بسطر وينتظر.

1. ضع الملفين كما وصلا في `<video>/voice/`. الصوت لا يُعدَّل ولا يُقص ولا يُمد، هنا ولا بعد.
2. `python3 tools/voice_check.py --script <video>/script/script-v<k>.md --audio <video>/voice/<الملف> --timings <video>/voice/<ملف التوقيتات>
   --out <video>/voice`: يكتب `timings.json` بزمن كل سطر. الفشل يُعرض على رافت بسطر ويُنتظر ملف مصحح؛ لا يُخمَّن توقيت.
3. **المشاهد على توقيت الصوت**: يبدأ كل مشهد مع بداية نطق أول سطر فيه (الأول من 0)، وينتهي حيث يبدأ التالي، والأخير مع نهاية الصوت.
   وأزمنة «تسلسل الظهور» من أزمنة أسطره بطرح بداية المشهد.
4. **التحول يحدث أثناء الكلام** (رافت، 2026-12-22): الصوت نسخته النهائية بعد هندسته، بلا وقفات تُنتظر. إن ضاق مشهد على تحوله، يُصلح في
   المشهد (كيف تُجمع أسطره، أو تحول أبسط)، لا في الصوت.
5. **بعد كتابة المشاهد كلها، الفحصان معًا**: `voice_check.py` نفسه ومعه `--scenes`، فيكتب بداية كل مشهد وعدد إطاراته، ويفشل مشهدًا تختلف مدته عن مدته في الصوت
   بأكثر من 0.05 ثانية؛ و`script_check.py`:

   ```bash
   python3 tools/voice_check.py --script <video>/script/script-v<k>.md --audio <video>/voice/<الملف> --timings <video>/voice/<ملف التوقيتات> \
       --out <video>/voice --scenes <video>/script/scenes-v<k>.md
   python3 tools/script_check.py --source <video>/source/summary.txt --script <video>/script/script-v<k>.md \
       --scenes <video>/script/scenes-v<k>.md --out <video>/script/check-v<k>.md
   ```

## 1. البطاقة

- **المهارة (إلزامية):** `skills/script-and-scenes/SKILL.md` بأقسام المرحلة 02 في §0، ومعها `skills/illustration/SKILL.md` §1 و§2.
- **القالب:** `stages/02-scenes/scenes-template.md`.
- **الأدوات المطلوبة:** `tools/tools_check.py --stage 02`، وقراءة مجلد الفيديو على Drive والكتابة فيه.
- **الخطة والجولات** (`rules/ROUNDS.md`): في رأس `scenes-v<k>.md`؛ وتُراجع البطاقات متتالية كما سيراها المشاهد: هل يتغير ما يراه من مشهد إلى مشهد؟
- **معيار الإنجاز:** `voice_check.py --scenes` (§0) و`script_check.py --scenes` بلا فشل.
- **ملفات الإثبات:** `voice/` كما وصل، و`voice/timings.json` و`voice/voice-check.txt`، و`script/scenes-v<k>.md`، و`script/references/references.md`،
  و`script/check-v<k>.md`.
- **البوابة 2:** «التالي» من رافت يعتمد النظام البصري والمشاهد والمراجع وحاجات الرسوم بإصداراتها. التسليم في `skills/script-and-scenes/SKILL.md`
  §7. ملاحظة على نص سطر تعيد إلى المرحلة 01. إن رفض رافت النظام نفسه، يُعاد من §0 في القالب.
- رسم لم يمكن في المرحلة 04 يعود إلى هنا: يُغيَّر تكوينه أو معناه ويُعاد عرض المشهد في البوابة 2.
