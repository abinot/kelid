# راهنمای SDK پایتون اَبینوت کلید

Abinot × FenroSys

با `kelid.sdk` می‌توان بدون ساخت حساب، باز کردن مخزن یا اجرای سرور، پیام و پروندهٔ سازگار با پیش‌نویس KLP 1.0 ساخت و خواند. این رابط مسیرهای رمزنگاری و قالب‌های خود برنامه را فراخوانی می‌کند.

## اجرای نخستین نمونه

از ریشهٔ پروژه با پایتون ۳٫۱۱ یا جدیدتر در یک محیط مجازی اجرا کنید.

```sh
python -m pip install .
python examples/klp_sdk.py
```

[نمونهٔ قابل اجرا](../examples/klp_sdk.py) با گذرواژه‌ای تصادفی یک پیام فارسی و دو پرونده را در حافظه رمز می‌کند و برابری دادهٔ بازیابی‌شده را می‌سنجد. فقط نتیجهٔ آزمون چاپ می‌شود.

## دریافت و فرستادن با گذرواژه

```python
from getpass import getpass
from kelid import sdk

password = getpass("گذرواژهٔ بسته را وارد کنید ")
packet = sdk.encrypt_message(
    "درود", password=password, public_note="نمونه", private_notes=["پانوشت محرمانه"]
)
armor = sdk.to_armor(packet)
opened = sdk.decrypt(armor, password=password, max_payload_size=1_048_576)
assert opened.message == "درود"
assert opened.private_notes == ("پانوشت محرمانه",)

files = {"گزارش/نمونه.bin": bytes(range(256))}
packet = sdk.encrypt_files(files, password=password)
opened = sdk.decrypt(packet, password=password, max_payload_size=1_048_576)
assert {item.name: item.data for item in opened.files} == files
```

- خروجی رمزنگاری بایت‌های یک پروندهٔ `.kelid` است. برای جابه‌جایی متنی، `to_armor` محفظهٔ داخلی را با Base64 قاب می‌گیرد. فرادادهٔ بیرونی پرونده در متن قاب‌دار نمی‌آید. `decrypt` هر دو قالب را می‌خواند.
- هنگام ساخت بسته، گذرواژه باید سیاست مشترک برنامه را بگذراند. خواندن بسته‌های پیشین به سیاست تازهٔ ساخت گذرواژه وابسته نیست.
- یادداشت عمومی، اندازهٔ محفظه، شیوهٔ رمزنگاری و اطلاعات امضا پیش از رمزگشایی دیده می‌شوند. دادهٔ حساس را در `public_note` ننویسید.
- `encrypt_files` از ۱ تا ۲۵۶ نام نسبی و محتوای باینری می‌پذیرد. نوع پیش‌فرض پرونده‌ها `application/octet-stream` است. شیء `File` نام، داده، اندازه، هش SHA-256، نوع، نقش و زمان تغییر را در اختیار برنامه می‌گذارد.

## امضا و گیرندگان

ابتدا با برنامهٔ کلید از کلید خصوصی خود خروجی رمزدار بگیرید. کلید عمومی گیرنده را از او بگیرید و مقدار `sdk.identity_fingerprint(recipient)` را در یک مسیر ارتباطی مستقل با او تطبیق دهید. در نمونهٔ زیر فرض شده این تطبیق انجام شده است.

```python
from getpass import getpass
from pathlib import Path
from kelid import sdk

recipient = Path("recipient-public.kelid").read_bytes()
exported = Path("sender-private.kelid").read_bytes()
with sdk.PrivateKey(exported, password=getpass("گذرواژهٔ خروجی کلید ")) as sender:
    packet = sdk.encrypt_message("درود", recipients=[recipient], signer=sender)
```

گیرنده `packet` را از فرستنده می‌گیرد. او از خروجی خصوصی خودش و کلید عمومی فرستنده که قبلاً تأیید کرده استفاده می‌کند.

```python
from getpass import getpass
from pathlib import Path
from kelid import sdk

trusted = Path("sender-public.kelid").read_bytes()
exported = Path("recipient-private.kelid").read_bytes()
with sdk.PrivateKey(exported, password=getpass("گذرواژهٔ خروجی کلید ")) as key:
    opened = sdk.decrypt(packet, private_key=key, expected_signer=trusted,
                         max_payload_size=1_048_576)
```

- هنگام رمزنگاری یکی از دو گزینهٔ گذرواژه یا ۱ تا ۷ کلید عمومی متمایز را بدهید. برای دسترسی خودتان به بستهٔ گیرندگان، کلید عمومی خود را هم در فهرست قرار دهید. امضا در هر دو شیوه اختیاری است.
- `sdk.inspect(packet)` فرادادهٔ عمومی و نتیجهٔ وارسی امضا را برمی‌گرداند. امضای درست به‌تنهایی نام واقعی فرستنده را ثابت نمی‌کند. برای الزام امضای یک فرستندهٔ مشخص، `expected_signer` را به `decrypt` بدهید. بستهٔ بی‌امضا یا دارای کلید امضای متفاوت رد می‌شود.
- `signer_fingerprint` اثرانگشت کلید امضای Ed25519 است و برای بستهٔ بی‌امضا مقدار `None` دارد. `identity_fingerprint` هر دو کلید عمومی RSA و Ed25519 را پوشش می‌دهد. این دو مقدار را با هم مقایسه نکنید.
- `sdk.verify_key_transition(statement_bytes)` بیانیهٔ گذار را می‌سنجد. پیش از پذیرش کلید جدید، `old_fingerprint` را با هویت مورد اعتماد قبلی و `new_fingerprint` را با اثرانگشت کلید عمومی جدید تطبیق دهید. SDK هیچ مخاطبی را خودکار به‌روز نمی‌کند.
- وضعیت کلید خصوصی از زمان خروجی گرفتن خوانده می‌شود. کلید پیشین با وضعیت `historical` برای خواندن بسته‌های قبلی قابل استفاده است و برای امضای تازه پذیرفته نمی‌شود. ابطال بعدی به نسخه‌های قبلی خروجی منتقل نمی‌شود. برنامهٔ فراخوان باید اعتبار کنونی کلیدهای عمومی و خصوصی را پیگیری کند.
- خروج از `with` ارجاع داخلی به کلید را آزاد می‌کند. پاک شدن کامل حافظه در پایتون تضمین نمی‌شود. گذرواژه، کلید و محتوای بازشده را ثبت نکنید.

## محدودیت‌ها و خطاها

همهٔ پردازش در حافظه انجام می‌شود. قطعه‌بندی داخلی ۷۰ MiB مصرف حافظه را به همین اندازه محدود نمی‌کند. پیش از خواندن ورودی، اندازهٔ آن را محدود کنید. `max_payload_size` بر حسب بایت روی مجموع محتوای بازشدهٔ ZIP همراه با `manifest.json` اعمال می‌شود و پیش‌فرض آن ۴ GiB است. این مقدار سقف کل حافظهٔ فرایند نیست.

SDK پرونده‌ای روی دیسک نمی‌نویسد. هنگام ذخیره، نام‌ها را در مقصدی جدا بررسی کنید و از جایگزینی ناخواسته یا دنبال کردن پیوندهای نمادین بپرهیزید. برای گذرواژهٔ نادرست، امضای نامعتبر یا دادهٔ ناسازگار، خطای `ValueError` را مدیریت کنید. برای نوع نادرست آرگومان، `TypeError` را بررسی کنید.

[آزمون‌های SDK](../tests/test_sdk.py) سازگاری با [نمونه‌های ثابت KLP](../protocol/klp-1.0/vectors/index.json)، تبادل با برنامهٔ محلی، کنترل امضای مورد انتظار و چرخهٔ استفاده از کلید را بررسی می‌کنند.

```sh
python -m pip install '.[test]'
python -m pytest tests/test_sdk.py
```
