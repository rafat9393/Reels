---
name: anicraft-animation
description: Animate the reel's scenes in AniCraft at 1080×1920 and 30 fps, each from a short script that says what is on the stage, when it enters and how it moves; one command gathers what scenes are built from and begins their scripts from their cards, another builds them, checks them and shows their moments, and another exports their frames and a preview with the voice. Holds what was proven by running AniCraft 0.3.0. Stages 04 and 05 of WORKFLOW.md, and whenever a scene's motion is changed later.
---

# تحريك المشاهد في AniCraft

ما يتحرك ولماذا: بطاقة المشهد و`rules/DESIGN.md` §4. وهنا كيف يُبنى. صيغة السكربت كلها في `python3 tools/scene.py --help`. وكل أمر هنا يأخذ مشهدًا أو عدة مشاهد بترتيب الريل.

## 1. اجمع وخطّط

```bash
python3 tools/scene.py brief <video> S03 S04
```

لكل مشهد بطاقته، وهي خطته، وأسطره بأزمنتها، ورسومه بأجزائها وصورها، وكيف انتهى ما قبله. ويبدأ الأمر سكربت المشهد من بطاقته: ما يكمله، ودخول كل رسم وجزء في زمنه، وأسطر النص.
والمشهد النموذج يأتي بذلك كله مع فتح مرحلته.

## 2. السكربت

في `scenes/S03/scene.jsonl` تُضاف الحركة والخروج كلها مرة واحدة تحت ما بدأه الأمر، وكل سطر فيه للمنفذ يغيّره:

- **الرسم يدخل كما رُسم**: `{"add": "N03"}` يضع خلفيته وأجزاءه كلها في أماكنها، ولا خلفية أخرى تحته.
- **المشهد الباقي في مكان ما قبله يكمله**: `{"continue": "S02"}`.
- **رسم لعدة مشاهد** يُضاف في أولها، ويبقى بـ`continue`، وتدخله أجزاؤه متى قيل معناها.
- **الجزء** يدور ويكبر حول محوره ويتبع أباه. فجوة عند مفصل تُصلح في سكربت الرسم، لا هنا. و`alpha` على جزء لا يشمل ما يتبعه.
- **العمق** (`depth`) يجعل البعيد يتحرك أقل مع الكاميرا، ولا أثر له وهي ساكنة.

## 3. ابنِ وانظر

```bash
python3 tools/scene.py build <video> S03 S04               # لكل مشهد qa/look.png: آخر ما قبله، ثم لحظاته
python3 tools/scene.py build <video> S03 --look 1.2,3.4    # هذه اللحظات بالمقاس الكامل
python3 tools/scene.py build <video> S03 S04 --full        # الجولة الأخيرة: كل لحظة بالمقاس الكامل في renders/
```

- أخطاء السكربت كلها، ثم كل ما رفضه AniCraft، تُطبع دفعة واحدة: تُصلح معًا ثم يُعاد البناء.
- **في `look.png`**: هل يتصل المشهد بما قبله كما في بطاقته؟ وهل يُرى كل معنى لحظة نطقه؟ وهل يُرى التحول؟ وهل يبقى الإطار ممتلئًا في كل لحظة؟
- مشهد تغيرت نهايته يُبنى معه ما يكمله؛ والأداة تسمّيه.

## 4. صدّر

```bash
python3 tools/scene.py export <video> S03 S04         # إطاراتها، ومعاينتها بصوت رافت
python3 tools/scene.py export <video> --version 1     # الريل كله: renders/preview-v1.mp4
```

أبطأ ما في المرحلة، فهو لكل مشهد مرة بعد جولته الأخيرة، في الخلفية والعمل على الدفعة التالية.

## 5. أوامر AniCraft المباشرة

سطر `cmd` لما لا تغطيه الأسطر الأخرى. الأوامر ومعطياتها: `python3 tools/commands.py anicraft <كلمة>`. ومما ثبت بالتشغيل:

- الإطارات من 0، وتقريب الكاميرا نسبة مئوية.
- المؤثرات (`element.set_filters`) والمزج (`element.set_blend`) على رمز حُوّل بـ`symbol.set_kind {"kind": "movie_clip"}` وحده؛ وحقلا `filters` و`blend` في `add` يفعلان ذلك.
- شفافية جزء تتداخل أشكاله: `layer.set_opacity`، ولا مفاتيح لها.
- مؤثر لون على الكاميرا يلوّن النص أيضًا. وما تصل إليه الكاميرا أو تتجاوزه بتقريب شديد لا يُرسم.
- `timeline.create_tween` عند إطار بلا مفتاح يغيّر القطعة التي قبله.

وتجربة قيمة على ما بُني، قبل كتابتها:

```bash
python3 tools/mcp_call.py start <video> anicraft S03
python3 tools/mcp_call.py call anicraft anicraft_run '{"command": "camera.set", "params": {"frame": 30, "zoom": 140}}'
python3 tools/mcp_call.py call anicraft anicraft_render '{"frame": 30}'
```
