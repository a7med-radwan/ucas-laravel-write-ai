"""Render the Arabic report from the verified benchmark CSVs."""
import csv
from html import escape
from pathlib import Path

root = Path(__file__).resolve().parent


def summaries(variant):
    with (root / variant / "summary.csv").open() as file:
        return {row["route"]: row for row in csv.DictReader(file) if row["posts"] == "2000"}


def ltr(value):
    return f'<bdi dir="ltr">{escape(str(value))}</bdi>'


def table(headers, rows):
    head = "".join(f"<th scope='col'>{h}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{v}</td>" for v in row) + "</tr>" for row in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


before, after = (summaries(name) for name in ("before", "after"))
labels = {
    "home": "الصفحة الرئيسية", "tag": "فلترة الوسوم", "search": "البحث",
    "post": "قراءة مقال", "public-profile": "الملف العام", "login-form": "نموذج تسجيل الدخول",
    "dashboard-posts": "قائمة مقالات الحساب", "dashboard-edit-post": "نموذج تعديل مقال",
    "dashboard-profile": "إعدادات الحساب", "categories": "قائمة التصنيفات",
    "notifications": "قائمة الإشعارات", "mark-all-read": "تعليم كل الإشعارات كمقروءة",
    "admin-users": "إدارة المستخدمين", "admin-roles": "إدارة الأدوار",
    "api-list": "واجهة المقالات — القائمة", "api-detail": "واجهة المقالات — التفاصيل",
    "api-auth-required": "واجهة الحساب من دون اعتماد", "guest-dashboard": "لوحة التحكم للزائر",
    "ai-validation-only": "بوابة الذكاء الاصطناعي — طلب ناقص",
}


def stat(variant, route, field, digits):
    return ltr(f"{float(variant[route][field]):.{digits}f}")


key_rows = [
    [labels[route], field_ar, stat(before, route, field, digits), stat(after, route, field, digits)]
    for route, field_ar, field, digits in [
        ("mark-all-read", "عدد استعلامات قاعدة البيانات", "sql", 0),
        ("mark-all-read", "زمن الطلب داخل التطبيق (مللي ثانية)", "wall_ms", 1),
        ("mark-all-read", "وقت المعالج (مللي ثانية)", "cpu_ms", 1),
        ("mark-all-read", "ذروة ذاكرة PHP (ميبيبايت)", "peak_mib", 1),
        ("dashboard-profile", "عدد استعلامات قاعدة البيانات", "sql", 0),
    ]
]
rows = []
for name, label in labels.items():
    status = after[name]["status"]
    note = ("فارغ" if name == "public-profile" else "رفض متوقع" if status in ("401", "422") else
            "إعادة توجيه" if status == "302" else "استجابة ناجحة" if status == "200" else "خطأ")
    rows.append([label, ltr(before[name]["status"]), ltr(status), stat(after, name, "sql", 0),
                 stat(after, name, "wall_ms", 1), note])

html = f'''<!doctype html>
<html lang="ar" dir="rtl">
<head><meta charset="utf-8"><title>تقرير أداء مشروع Write AI</title>
<style>
@page {{ size: A4; margin: 14mm 17mm; }}
* {{ box-sizing: border-box; }}
html {{ direction: rtl; }}
body {{ margin: 0; font: 11pt/1.65 "Noto Sans Arabic", sans-serif; color: #18232e; }}
h1,h2,h3 {{ color:#153e53; line-height: 1.35; margin: 8pt 0 7pt; }}
h1 {{ font-size: 25pt; }} h2 {{ font-size: 17pt; }} h3 {{ font-size: 12pt; }}
p {{ margin: 5pt 0 9pt; }} ul {{ margin: 4pt 0 9pt; padding-inline-start: 19pt; }}
li {{ margin-bottom: 4pt; }}
a {{ color: #1e5e76; }}
bdi {{ unicode-bidi: isolate; white-space: nowrap; font-family: "DejaVu Sans", sans-serif; font-size: 0.90em; }}
table {{ direction: rtl; width: 100%; border-collapse: collapse; font-size: 9.2pt; margin: 7pt 0; }}
th,td {{ padding: 3pt 5pt; text-align: right; border-bottom: 1px solid #cedce3; }}
th {{ color: #153e53; background: #e6f0f3; }}
tr {{ break-inside: avoid; }}
.compact td {{ padding: 2pt 5pt; }}
.page + .page {{ break-before: page; }}
.lead {{ font-size: 11.5pt; color: #334b59; }}
.note {{ color: #425667; font-size: 9.5pt; }}
</style></head>
<body>
<section class="page">
<h1>تحليل أداء مشروع {ltr("Write AI")}</h1>
<p class="lead">تدقيق لمسارات المشروع الرئيسية ونتائج الإصلاحات قبل وبعد</p>
<h2>شو فحصت؟</h2>
<p>بدأت من قائمة المسارات في تطبيق {ltr("Laravel")}. فحصت التصفح والبحث وقراءة المقالات وعرض تسجيل الدخول ولوحة الحساب والإدارة والإشعارات وواجهة المقالات. استخدمت {ltr("Helmet")} وسكيل التدقيق المركّز، وراجع وكيل مستقل شيفرة لوحة التحكم والإشعارات قبل اختيار التعديلات.</p>
<p>شغّلت 19 حالة على مجموعتين، كل واحدة فيها 100 أو 2,000 مقال وإشعار تجريبي. أخذت وسيط 10 طلبات بعد طلب تمهيدي لكل حالة. القياس تم داخل نواة التطبيق على {ltr("SQLite")}، لذلك الزمن يشمل تنفيذ التطبيق ويستثني نقل الشبكة. استخدمت حسابات اختبار معزولة ومسار تحقق للذكاء الاصطناعي من دون استدعاء المزود الخارجي.</p>
<h2>أهم النتائج الجديدة عند 2,000 سجل</h2>
{table(["المسار", "المقياس", "قبل", "بعد"], key_rows)}
<p>تعليم الإشعارات كمقروءة صار بتحديث واحد لنطاق المستخدم. الاختبار تأكد إن إشعارات المستخدم الثاني ما تغيرت وإن الإشعار المقروء مسبقًا احتفظ بتاريخه. شارة التنبيهات تستخدم العدد نفسه للعرض على الهاتف وسطح المكتب. عدد استعلامات صفحة الحساب انخفض، لكن زمنها ما تحسّن في هالعينة.</p>
<h3>من قياس المتصفح السابق</h3>
<p>الصفحة الرئيسية تحسّنت من {ltr("263.5")} إلى {ltr("147.9")} مللي ثانية مع كاش بارد عبر طلب {ltr("HTTP")} محلي. ظهور أكبر عنصر في المتصفح {ltr("LCP")} تحسّن من {ltr("464")} إلى {ltr("376")} مللي ثانية. تجربة التحميل الكسول أبقت حجم الصور عند {ltr("419,136")} بايت، فتراجعت عنها.</p>
</section>
<section class="page compact">
<h2>نتائج المسارات عند 2,000 مقال وإشعار</h2>
<p class="note">الجدول يجمع رموز الاستجابة قبل وبعد، ويعرض عدد الاستعلامات والوسيط الزمني بعد التغيير. الطلب الفارغ أو المرفوض يُذكر حسب النتيجة الفعلية.</p>
{table(["المسار", "قبل", "بعد", "الاستعلامات", "الزمن (مللي ثانية)", "النتيجة"], rows)}
<p class="note">إدارة المستخدمين كانت تفشل في القياس الأول لأن أحد السجلات التجريبية ما كان له تاريخ إنشاء. بعد إصلاح بيانات الاختبار رجعت الصفحة بنجاح. الفرق لهالمسار يُعرض كتحقق وظيفي فقط.</p>
</section>
<section class="page">
<h2>شو غيّرت في المشروع؟</h2>
<ul>
<li><strong>الصفحة الرئيسية والوسوم.</strong> الإصلاح السابق أزال تحميل المقالات المرتبطة بالوسوم من القائمة وفصل الطلبات المفلترة عن كاش الصفحة العامة. كل حالات الفلترة الـ12 نجحت في القياس السابق.</li>
<li><strong>تشغيل الواجهات على لينكس.</strong> وحّدت حالة الأحرف في مجلدات قوالب المقالات ولوحة التحكم وملف إشعار المتابعة. بعدها اشتغل عرض المقال والتصنيفات والتنبيهات في الاختبار.</li>
<li><strong>الإشعارات والواجهة المشتركة.</strong> استبدلت تحديث كل إشعار على حدة بتحديث جماعي لنطاق المستخدم، وأعدت استخدام نتيجة العدّ في الشارتين.</li>
<li><strong>قائمة مقالات الحساب.</strong> جمعت استعلامات عدّ الحالات الثلاثة في استعلام واحد مع الإبقاء على نفس نطاق النتائج والقيم المعروضة.</li>
</ul>
<h2>شو بقي يحتاج شغل؟</h2>
<ul>
<li><strong>البحث.</strong> استعلام البحث المباشر لكلمة شائعة في {ltr("SQLite")} ارتفع من {ltr("0.15")} إلى {ltr("3.06")} مللي ثانية مع كبر البيانات. أقترح اختبار فهرس نصّي مع كلمات عربية والتأكد من تطابق النتائج.</li>
<li><strong>صفحة المقال والتفاعل.</strong> نجحت اختبارات إضافة وحذف المحفوظات، وإضافة تعليق، والمتابعة وإلغائها. سُجّل إشعار المتابعة محليًا. قالب المقال يحمّل التعليقات كاملة، والملف العام يرجع صفحة فارغة. ترقيم التعليقات واختبار البث الحي خطوة لاحقة.</li>
<li><strong>الذكاء الاصطناعي والطوابير.</strong> راجعت تسلسل تجهيز النص والصورة وإرسال التنبيهات. قياس وقت انتظار الطابور واستجابة المزود الحقيقي يحتاج بيئة اختبار مستقلة. القياس الحالي يغطي رفض الطلب الناقص فقط.</li>
<li><strong>المصادقة وواجهة البرمجة.</strong> تم قياس نموذج الدخول ورفض طلب غير مصرح به وقراءة المقالات. تسجيل الدخول الكامل والتعديلات والبث والحمل المتزامن خارج هذه العينة.</li>
</ul>
<h2>التحقق وإعادة القياس</h2>
<p>مجموعة الاختبارات الحالية فيها ثلاثة اختبارات ناجحة وثلاثة فاشلة تتعلّق بواجهة المقالات والتحقق من بياناتها. ملفات القياس الخام وملخصاته وأداة إعادة القياس موجودة مع التقرير في فرع التسليم.</p>
<p><a href="https://github.com/a7med-radwan/ucas-laravel-write-ai/tree/codex/write-ai-performance-audit/docs/performance/project-audit">ملفات التدقيق على منصة غيت هب</a></p>
</section>
</body></html>'''
print(html)
