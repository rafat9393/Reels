# المرحلة 07: بقية المشاهد في AniCraft

مدخلها ومخرجها ومعيار إنجازها وبوابتها في جدول `WORKFLOW.md` §3. مشهد بعد مشهد بترتيب الريل، يبدأ كل منها من حالة آخر الذي قبله، ويبني
على `scenes/model.md`، ومدده وأسطره من `voice/timings.json`. لكل مشهد مشروع AniCraft واحد وتسلسل PNG واحد.

- **المهارة (إلزامية):** `skills/anicraft-reels/SKILL.md`، ومنها «اقرأ قبل البدء»، و`skills/anicraft-parts/SKILL.md` إن تحرك جزء من رسم.
- **الأدوات المطلوبة** (`tools/tools_check.py --stage 07`): AniCraft بخادم MCP يجيب، وPillow، ومُصيِّر SVG، وnumpy، وffmpeg.
- **مجلد العمل:** `<video>/scenes/S<nn>/` لكل مشهد، وخادم AniCraft يكتب في مجلد المشهد وحده.
- **الخطة والجولات** (`rules/ROUNDS.md` §1): لكل مشهد «خطة التحريك» وسجل جولاته في `scenes/S<nn>/notes.md`؛ ثم جولة على معاينة الريل كله.
- **معيار الإنجاز لكل مشهد:** كمعيار المرحلة 06.
- **معيار الريل:** `media_check.py preview <video> --out <video>/renders/preview-v<k>.mp4 --audio <video>/voice/<الملف>`: معاينة بنصف المقاس.
  الريل نفسه يُجمَّع ويُصدَّر في FilmCraft وحده (المرحلة 08).
- **ملفات الإثبات:** لكل مشهد `notes.md`، وتقرير `text_contrast.py`، و`scene.anicraft`، و`anicraft-calls.jsonl`، و`renders/`، و`qa/seq-check.txt`
  و`qa/contact.png`؛ وللريل `renders/preview-v<k>.mp4` وسطر كل مشهد في «تقدم المشاهد» في الحالة.
- **إن فشل AniCraft** في أمر: توقف في ذلك المشهد، واكتب الأمر ورسالة الخطأ وما جرّبته (`WORKFLOW.md` §3.1).
- **البوابة 7:** «التالي» من رافت يعتمد حركة المشاهد كلها. التسليم: المعاينة بالصوت، ولوحة لقطات كل مشهد. ملاحظة على مشهد تعيده وحده،
  ثم تُعاد المعاينة.
