---
name: anicraft-animation
description: Animate the reel's scenes in AniCraft at 1080×1920 and 30 fps, each from a short script that says what is on the stage, when it enters and how it moves; one command gathers what scenes are built from and begins their scripts from their cards, another builds them, checks them and shows their moments, and another exports their frames and a preview with the voice. Holds what was proven by running AniCraft 0.3.0. Stages 04 and 05 of WORKFLOW.md, and whenever a scene's motion is changed later.
---

# تحريك المشاهد في AniCraft

ما يتحرك ولماذا: بطاقة المشهد و`rules/DESIGN.md` §4. وهنا كيف يُبنى. صيغة السكربت كلها في شرح `tools/scene.py`.

## 1. البناء

يأتي مع فتح المرحلة لكل مشهد لم يُبنَ بطاقته، وهي خطته، وما يُبنى منه، وسكربته وقد بدأ من بطاقته. تُضاف الحركة والخروج كلها تحت ما بدأ به، ثم `build`.

- فجوة عند مفصل تُصلح في سكربت الرسم، لا هنا. و`alpha` على جزء لا يشمل ما يتبعه.
- الجولة الأولى على `qa/look.png`، وما بعدها على اللحظات بالمقاس الكامل.

## 2. أوامر AniCraft المباشرة

في سطر `cmd`، ومما ثبت بالتشغيل:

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
