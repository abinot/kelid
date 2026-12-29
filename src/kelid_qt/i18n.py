"""Persian/English interface strings taken from the web UI dictionary."""

from __future__ import annotations

import re
from typing import Any

from .phrases import PHRASES

PERSIAN_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
LATIN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")

# Strings used by the desktop shell or dynamic templates that are not exact
# entries in the web dictionary.
EXTRA_EN = {
    "نشست دسکتاپ": "Desktop session",
    "وضعیت سرویس: آنلاین": "Service status: online",
    "وضعیت سرویس: آفلاین": "Service status: offline",
    "وضعیت سرویس: نامشخص": "Service status: unknown",
    "ساخته‌شده توسط": "Made by",
    "سرویس محلی در دسترس است.": "The local service is available.",
    "سرویس محلی پاسخ نداد.": "The local service did not respond.",
    "در انتظار پاسخ سرویس": "Waiting for the service",
    "حساب فعال این نشست": "Active account in this session",
    "حسابی باز نیست": "No account is open",
    "خزانه در حافظهٔ همین نشست باز است.": "The vault is open in this session's memory.",
    "در انتظار گشودن حساب": "Waiting to unlock an account",
    "نشست‌های باز قابل‌شناسایی در این برگه": "Open sessions in this window",
    "رابط محلی سنجهٔ هشدار ارائه نمی‌دهد.": "The local interface does not expose alert metrics.",
    "نشست‌های این پنجره پس از {minutes} دقیقه بی‌کاری قفل می‌شوند. متن ذخیره‌نشده پاک می‌شود.": "Sessions in this window lock after {minutes} minutes of inactivity. Unsaved text is cleared.",
    "گام {step} از ۳": "Step {step} of 3",
    "حساب «{name}»": "Account «{name}»",
    "۱ بخش و فهرست آن‌ها ذخیره و بازخوانی شد. پوشهٔ {folder}": "{count} chunks and their list saved and read back. Folder {folder}",
    "پرونده ⁨{name}⁩ بازیابی و بازخوانی شد. {bytes} بایت": "File ⁨{name}⁩ restored and read back. {bytes} bytes",
    "⁨{name}⁩ · {bytes} بایت · {count} بخش": "⁨{name}⁩ · {bytes} bytes · {count} chunks",
    "امضای معتبر با اثرانگشت {fp} ـ هویت فرستنده را جداگانه بررسی کنید.": "Valid signature with fingerprint {fp} — verify the sender's identity separately.",
    "بدون امضا": "Unsigned",
    "بدون امضا · {count} بخش": "Unsigned · {count} chunks",
    "{count} انتخاب از فهرست": "{count} selected from the list",
    "{count} انتخاب از فهرست و این حساب": "{count} selected from the list and this account",
    "گیرندهٔ انتخابی شما همین حساب است.": "The selected recipient is this account.",
    "یک گیرنده یا همین حساب را انتخاب کنید.": "Select a recipient or this account.",
    "دست‌کم یک گیرنده یا همین حساب را انتخاب کنید.": "Select at least one recipient or this account.",
    "حداقل ۱۲ نویسه": "At least 12 characters",
    "قوی": "Strong",
    "متوسط": "Medium",
    "ضعیف": "Weak",
    "بسیار ضعیف": "Very weak",
    "پرونده‌ها در پوشهٔ «{name}» ذخیره شد.": "Files saved in folder «{name}».",
    "بستهٔ «{name}» ذخیره و تأیید شد: {path}": "Encrypted container «{name}» saved and verified: {path}",
    "کلید عمومی مخاطب ذخیره شد: {path}": "Contact public key saved: {path}",
    "کلید عمومی شما ذخیره شد: {path}": "Your public key saved: {path}",
    "پشتیبان رمزنگاری‌شده ذخیره و بازبینی شد: {path}": "Encrypted backup saved and verified: {path}",
    "دسته‌کلید رمزنگاری‌شده ذخیره و بازبینی شد: {path}": "Encrypted keyset saved and verified: {path}",
    "بیانیهٔ انتقال ذخیره و بازبینی شد: {path}": "Transition statement saved and verified: {path}",
    "پیام رمزنگاری‌شده ذخیره و تأیید شد: {path}": "Encrypted message saved and verified: {path}",
    "پیام رمزگشایی شد.": "Message decrypted.",
    "پرونده‌ها بازیابی و بازخوانی شدند.": "Files restored and verified.",
    "دادهٔ ورودی: {value} بایت": "Input data: {value} bytes",
    "ورودی: {inp} بایت · خروجی: {out} بایت": "Input: {inp} bytes · Output: {out} bytes",
    "زمان: {time} · اثرانگشت پیشین: {old} · اثرانگشت تازه: {new}": "Time: {time} · old fingerprint: {old} · new fingerprint: {new}",
    "دلیل گذار: {reason} · نسل {old} ← {new} · ساختار {ov} ← {nv}": "Migration reason: {reason} · generation {old} → {new} · structure {ov} → {nv}",
    "پاسخ برنامه قابل‌خواندن نیست.": "The application response could not be read.",
    "ارتباط با کلید قطع شد. اجرای برنامه را روی این دستگاه بررسی کنید.": "Connection to Kelid was lost. Check that the application is running on this device.",
    "عملیات انجام نشد. ورودی‌ها را بررسی کنید و دوباره تلاش کنید.": "Operation failed. Check the inputs and try again.",
    "نمایش": "Show",
    "پنهان": "Hide",
    "زبان تغییر کرد.": "Language changed.",
    "نشست به دلیل بی‌کاری قفل شد.": "Session locked due to inactivity.",
    "حساب «{name}» ساخته شد.": "Account «{name}» created.",
    "حساب از پشتیبان بازیابی شد.": "Account restored from backup.",
    "پروندهٔ بزرگ بازیابی و بازخوانی شد.": "Large file restored and verified.",
    "نام دسته‌کلید تغییر کرد.": "Keyset name changed.",
    "بایگانی بازیابی‌شده ذخیره و بازبینی شد: {path}": "Restored archive saved and verified: {path}",
    "پروندهٔ بازیابی‌شده ذخیره و بازبینی شد: {path}": "Restored file saved and verified: {path}",
    "نوشتهٔ پیام را بنویسید.": "Write the message text.",
    "ذخیره شد": "Saved",
    "پوشهٔ مقصد": "Destination folder",
    "بار پردازه": "Process load",
    "بار پردازه: در حال سنجش": "Process load: measuring",
    "زمان پردازنده": "CPU time",
    "میانگین دادهٔ ورودی": "Average input rate",
    "مِبی‌بایت بر ثانیه": "MiB/s",
    "{n} عضو": "{n} members",
    "گروه: {name}": "Group: {name}",
    "کلید {status}": "Key {status}",
    "{n} بخش پیدا شد.": "{n} sections found.",
    "برای ادامه باید تأیید کنید که گذرواژه را به خاطر سپرده‌اید.": "You must confirm that you remembered the password to continue.",
    "برای ادامه باید مطالعهٔ راهنمای نام یادآور را تأیید کنید.": "You must confirm that you read the reminder-name guide to continue.",
    "حداکثر {v} بایت": "Up to {v} bytes",
    "دست‌کم یک مجوز انتخاب کنید.": "Select at least one permission.",
    "پرونده .kelid یا نسخهٔ پشتیبان قدیمی": ".kelid file or legacy backup",
    "نسخهٔ {n}": "Version {n}",
    "نسخهٔ {v}": "Version {v}",
    "گام‌های این افزونه روی ورودی انتخابی شما اجرا می‌شوند.": "This plugin's steps run on the input you select.",
    "گذرواژه باید دست‌کم ۱۲ نویسه باشد.": "Password must be at least 12 characters.",
    "↑ ↓ جابه‌جایی · Enter بازکردن · Esc بستن": "↑ ↓ Move · Enter Open · Esc Close",
    "{count} بخش و فهرست آن‌ها ذخیره و بازخوانی شد. پوشهٔ {folder}": "{count} chunks and their list saved and read back. Folder {folder}",
    "هش پروندهٔ ذخیره‌شده نادرست است.": "The saved file hash is incorrect.",
    "هش پروندهٔ ذخیره‌شده پس از جابه‌جایی نادرست است.": "The saved file hash is incorrect after moving.",
    "پروندهٔ مقصد پیوند نمادین است و برای نوشتن پذیرفته نمی‌شود.": "The destination is a symbolic link and cannot be written.",
    "آخرین استفاده": "Last used",
    "اثر انگشت تازه": "New fingerprint",
    "اثر انگشت پیشین": "Previous fingerprint",
    "اثر انگشت در دسترس نیست": "Fingerprint unavailable",
    "اثر انگشت هویت ثبت‌شده": "Registered identity fingerprint",
    "اثر انگشت کلید امضا (Ed25519)": "Signing key fingerprint (Ed25519)",
    "اطلاعات گروه فقط در خزانهٔ همین دستگاه نگهداری می‌شود.": "Group information is stored only in this device's vault.",
    "به‌روزرسانی ساختار یا نسل کلید": "Key structure or generation update",
    "بیان نشده": "Not stated",
    "حساب": "Account",
    "در حال بازیابی بخش {n} از {total}": "Restoring chunk {n} of {total}",
    "در دسترس نیست": "Unavailable",
    "دلیل گذار": "Migration reason",
    "ذخیرهٔ بایگانی": "Save archive",
    "ذخیرهٔ پرونده": "Save file",
    "رمزنگاری چندگیرنده‌ای (MULTI-RECIPIENT ENCRYPTION)": "Multi-recipient encryption (MULTI-RECIPIENT ENCRYPTION)",
    "ساخت": "Created",
    "ساختار": "Structure",
    "پروندهٔ خروجی از پیش وجود دارد.": "Output file already exists.",
    "فرستندهٔ ثبت‌شده: {name}": "Registered sender: {name}",
    "مخاطب دفترچه": "Address book contact",
    "نام فهرست رمز‌شده باید manifest.kelid باشد.": "The encrypted manifest must be named manifest.kelid.",
    "نسخهٔ نرم‌افزار": "Application version",
    "وضعیت کلید": "Key status",
    "وضعیت کلید کنونی": "Current key status",
    "پوشهٔ حاوی manifest.kelid و همهٔ بخش‌ها را انتخاب کنید. اگر بسته گذرواژه دارد، ابتدا آن را در کادر بالا وارد کنید.": "Choose the folder containing manifest.kelid and all chunks. If the package has a password, enter it in the box above first.",
    "کلید عمومی امضاکننده": "Signer public key",
    "کلید همین حساب": "Key of this account",
    "یادداشت همگانی (پیش از رمزگشایی قابل‌خواندن بود)": "Public note (readable before decryption)",
    "یک دسته‌کلید را انتخاب کنید و پرونده .kelid را برای مخاطب بفرستید. این پرونده عمداً عمومی است و شامل کلید خصوصی یا نام یادآور نیست.": "Choose a keyset and send the .kelid file to the contact. This file is intentionally public and contains neither the private key nor the reminder name.",
    "برای ارتباط یک‌به‌یک یا گروهی، هر فرد پرونده .kelid خود را از راهی امن به دیگران می‌دهد. پرونده عمومی شامل نام، شناسهٔ یکتا یا یادآور نیست.": "For one-to-one or group communication, each person shares their .kelid file through a secure channel. The public file contains no name, unique ID or reminder.",
    "RSA-3072 · Ed25519 · نسل {g} · {s}": "RSA-3072 · Ed25519 · generation {g} · {s}",
    "{n} پرونده در یک بستهٔ رمزنگاری‌شده؛ اندازهٔ خروجی {size} مِبی‌بایت.": "{n} files in an encrypted container; output size {size} MiB.",
    "امضا با کلید Ed25519": "Signature with Ed25519 key",
    "گزینش پرونده‌ها": "Select files",
    "اندازهٔ بخش رمز‌شده از ۷۰ MiB بیشتر شد.": "Encrypted chunk size exceeded 70 MiB.",
    "بخش‌ها و فهرست رمزنگاری‌شده ذخیره و بازخوانی شد.": "Encrypted chunks and manifest saved and read back.",
    "بستن نوشتهٔ رمزشده": "Hide encrypted text",
    "بستن یادداشت‌ها": "Close notes",
    "حداکثر ۲۵۶ پرونده مجاز است.": "At most 256 files are allowed.",
    "در حال رمزنگاری بخش {n} از {total}": "Encrypting chunk {n} of {total}",
    "پروندهٔ ورودی هنگام رمزنگاری تغییر کرد.": "Input file changed during encryption.",
    "نسل‌های فعال: {a} از {b}": "Active generations: {a} of {b}",
    "نوشتن و بستن متن در بستهٔ .kelid": "Write and seal text in a .kelid container",
    "و {n} پرونده دیگر…": "and {n} more files…",
    "پس از نوشتن، اندازه و هش پرونده دوباره سنجیده می‌شود.": "After writing, the file size and hash are measured again.",
    "یک یا چند پرونده یا یک پوشه انتخاب کنید. نام پرونده‌ها و مسیر پوشه‌ها داخل بستهٔ .kelid رمز می‌شوند.": "Select one or more files or a folder. File names and folder paths are encrypted inside the .kelid container.",
    "افزونه در فهرست": "plugins listed",
    "زمان باقی‌مانده": "Time remaining",
    "مجوز فعال": "Active permissions",
    "نشست‌های این برگه پس از {minutes} دقیقه بی‌کاری جداگانه قفل می‌شوند. متن ذخیره‌نشده پاک می‌شود.": "Sessions in this window lock separately after {minutes} minutes of inactivity. Unsaved text is cleared.",
    "همهٔ دسته‌کلیدها، مخاطبان و گروه‌ها": "All keysets, contacts and groups",
    "بازکردن بسته": "Open container",
}

_DYNAMIC_RULES: list[tuple[re.Pattern[str], Any]] = [
    (re.compile(r"^حساب «(.+)»$"), lambda m: f"Account «{m.group(1)}»"),
    (re.compile(r"^(\d+) انتخاب از فهرست و این حساب$"), lambda m: f"{m.group(1)} selected from the list and this account"),
    (re.compile(r"^(\d+) انتخاب از فهرست$"), lambda m: f"{m.group(1)} selected from the list"),
    (re.compile(r"^(\d+) بخش$"), lambda m: f"{m.group(1)} chunks"),
    (re.compile(r"^(\d+) بخش و فهرست آن‌ها ذخیره و بازخوانی شد\. پوشهٔ (.+)$"),
     lambda m: f"{m.group(1)} chunks and their list saved and read back. Folder {m.group(2)}"),
    (re.compile(r"^پرونده ⁨(.+)⁩ بازیابی و بازخوانی شد\. (.+) بایت$"),
     lambda m: f"File ⁨{m.group(1)}⁩ restored and read back. {m.group(2)} bytes"),
    (re.compile(r"^⁨(.+)⁩ · (.+) بایت · (.+) بخش$"),
     lambda m: f"⁨{m.group(1)}⁩ · {m.group(2)} bytes · {m.group(3)} chunks"),
    (re.compile(r"^امضای معتبر با اثرانگشت (.+) ـ هویت فرستنده را جداگانه بررسی کنید\.$"),
     lambda m: f"Valid signature with fingerprint {m.group(1)} — verify the sender's identity separately."),
    (re.compile(r"^بدون امضا · (.+) بخش$"), lambda m: f"Unsigned · {m.group(1)} chunks"),
    (re.compile(r"^نسل‌های فعال: (.+) از (.+)$"), lambda m: f"Active generations: {m.group(1)} of {m.group(2)}"),
    (re.compile(r"^(\d+) نصب‌شده · (\d+) فعال$"), lambda m: f"{m.group(1)} installed · {m.group(2)} enabled"),
    (re.compile(r"^نسخهٔ (.+)$"), lambda m: f"Version {m.group(1)}"),
    (re.compile(r"^حساب «(.+)» ساخته شد\.$"), lambda m: f"Account «{m.group(1)}» created."),
    (re.compile(r"^حساب «(.+)» باز شد\.$"), lambda m: f"Account «{m.group(1)}» unlocked."),
]


class Translator:
    def __init__(self, language: str = "fa") -> None:
        self.language = "en" if language == "en" else "fa"

    @property
    def is_rtl(self) -> bool:
        return self.language == "fa"

    def set_language(self, language: str) -> None:
        self.language = "en" if language == "en" else "fa"

    def toggle(self) -> str:
        self.language = "en" if self.language == "fa" else "fa"
        return self.language

    def __call__(self, text: str, **values: Any) -> str:
        return self.tr(text, **values)

    def tr(self, text: str, **values: Any) -> str:
        if self.language == "fa":
            return text.format(**values) if values else text
        translated = PHRASES.get(text) or EXTRA_EN.get(text)
        if translated is None:
            for pattern, fn in _DYNAMIC_RULES:
                match = pattern.match(text)
                if match:
                    translated = fn(match)
                    break
        if translated is None:
            translated = text
        if values:
            try:
                return translated.format(**values)
            except (KeyError, IndexError):
                return translated
        return translated

    def number(self, value: int | float, precision: int = 0) -> str:
        if isinstance(value, float) and precision:
            text = f"{value:.{precision}f}"
        elif isinstance(value, float):
            text = f"{int(value):,}"
        else:
            text = f"{value:,}"
        if self.language == "fa":
            return self.to_persian_digits(text).replace(",", "٬").replace(".", "٫")
        return text

    @staticmethod
    def to_persian_digits(text: str) -> str:
        return text.translate(PERSIAN_DIGITS)

    @staticmethod
    def to_latin_digits(text: str) -> str:
        return text.translate(LATIN_DIGITS)

    def digits(self, text: str) -> str:
        return self.to_persian_digits(text) if self.language == "fa" else text

    def locale(self) -> str:
        return "fa_IR" if self.language == "fa" else "en_US"
