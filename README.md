# FraudGuard AI

نسخة مستقلة للتجربة المحلية. الفولدر فيه الواجهة، سيرفر Python، كود تدريب المودلز، ونسخة من نوتبوك Colab بدون مخرجات الخلايا.

## التشغيل على Windows

1. فك الضغط عن المشروع وافتح الفولدر `FraudGuard-AI`.
2. شغّل `Start-FraudGuard.cmd`. لو Python مطلوب، استخدم Python 3.11 أو 3.12 مع تفعيل **Add Python to PATH**. أول تشغيل يحتاج اتصالًا بالإنترنت لو مكتبات المشروع مش متثبتة.
3. افتح [http://127.0.0.1:8765](http://127.0.0.1:8765) في Edge أو Chrome وسيب نافذة السيرفر مفتوحة.
4. افتح **Upload Dataset** واختار الملفات الثلاثة. ممكن تختارهم مرة واحدة أو واحد واحد.
5. اضغط **Run Validation** وبعدها **Start Analysis**. الواجهة بتعرض مرحلة التدريب أثناء التشغيل. بدّل بين المودلز والـ Feature Sets بعد ما التحليل يخلص.

لو هتشغّله يدويًا من التيرمنال داخل الفولدر

```powershell
python -m pip install -r requirements.txt
python run.py
```

## الملفات المطلوبة

| الملف | المحتوى |
|---|---|
| `elliptic_txs_features.csv` | Transaction ID، Time Step، و165 Feature. ملف Elliptic الأصلي من غير Header. |
| `elliptic_txs_edgelist.csv` | روابط المعاملات `txId1,txId2` |
| `elliptic_txs_classes.csv` | التصنيف `txId,class` |

الداتا الأصلية متاحة في [Elliptic Data Set](https://www.kaggle.com/datasets/ellipticco/elliptic-data-set). لو عندك الأرشيف متحمّل، فك ضغطه واستعمل ملفات CSV اللي جواه. ملف الـ Features الأصلي حجمه حوالي 690 MB. حد الرفع **1 GiB لكل ملف**. الزر **×** جنب اسم أي ملف بيشيله من جلسة المشروع وبيخلّيك ترفعي بديل. احتفظي بكل الملفات في نفس تبويب المتصفح أثناء الرفع والتحليل. السيرفر بيحفظ ملفات الرفع مؤقتًا على الجهاز أثناء التشغيل. اعملي **Export Results** أو **Export Network** للاحتفاظ بالنتائج اللي عايزاها.

## طريقة التحليل

- Logistic Regression وRandom Forest وXGBoost بيتدرّبوا على الداتا المرفوعة. كل موديل له Baseline باستخدام 93 Local Feature وGraph-Enhanced باستخدام 93 Local Feature و8 Graph Features. Random Forest فيه تجربة مرجعية باستخدام 165 Feature.
- التدريب على Time Steps من 1 إلى 29، والـ Validation من 30 إلى 34 لاختيار الـ Threshold، والـ Test من 35 إلى 49.
- الـ Unknown Labels تدخل في بناء شبكة المعاملات. المقاييس والتدريب بيستخدموا الـ Known Labels، والـ Results تعرض توقعات معاملات الفترة 35–49 بما فيها معاملات تصنيفها الحقيقي Unknown.
- **Performance** تعرض مقاييس الاختبار والـ Confusion Matrix والـ PR والـ ROC. **Network** تعرض معاملات مرتبطة، واتجاه الروابط، وعضوية Louvain. الأصفر في الشبكة يعني إن المعاملة خارج فترة التنبؤ.
