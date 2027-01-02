# أوصاف الصور

يقرؤها `tools/lib/asked.py` ويكمل منها وصف كل صورة: ما بين `{ }` من بطاقة المشهد وجدول العناصر. أول قسم لكل الصور، و`{own}` فيه قسم نوعها. وسطر لا جواب لما بين قوسيه يُحذف.

## every

```text
Scene: {scene}

Flat vector explainer illustration, vertical 9:16.
Smooth stylized shapes with natural silhouettes and crisp edges, neither plain geometry nor intricate detail. No outlines. 2 to 3 flat tones per object.
{faces}
{own}
Vivid, harmonious colors with strong contrast, chosen to suit the subject: {colors}.
No text, letters or numbers, and no floating icons or symbols. No texture, soft gradients, glow, blur or transparency.
```

## scene

```text
Drawn in the same style and colors as reference image {style}, not with what is in it.
{same}
One clear focal subject, few supporting elements.
Clear depth, each distance overlapping the one behind it, from near to far: {near}.
Whatever will bend, turn or move, {moving}, is fully visible, and as clear as its pose allows of what is behind it, the rest of the same subject included.
A calm plain area for text, {text}, in the band from {top}% to {bottom}% of the height of the picture, at least {wide}% of its width: no subject and no strong edge reaches into it.
Important elements away from the side edges and the bottom.
```

## place

```text
From the same view and in the same light as there. What was covered is drawn complete, and all the rest stays exactly as it is.
```

## things

```text
Each item in the pose, angle, light and proportions that it has there, complete as described, well apart from the others and from the edges.
What is to be clear of the rest of its item is seen whole, fused with nothing, its edge in a tone of its own, and the pose changes only as far as that needs.
One flat plain {ground} background, with no shadow on it.
```
