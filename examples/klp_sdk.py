"""Round-trip synthetic data locally. No account, writes or external services."""

import secrets

from kelid import sdk


def main() -> None:
    password = secrets.token_urlsafe(32)
    message = "درود از اَبینوت کلید! 🔑"
    packet = sdk.encrypt_message(
        message, password=password, public_note="آزمایش", private_notes=["پانوشت خصوصی"],
    )
    armor = sdk.to_armor(packet)
    opened = sdk.decrypt(armor, password=password, max_payload_size=65536)
    if opened.message != message or opened.private_notes != ("پانوشت خصوصی",):
        raise RuntimeError("متن یا پانوشت تغییر کرده است.")

    original = {"نمونه/data.bin": bytes(range(256)), "یادداشت.txt": message.encode("utf-8")}
    packet = sdk.encrypt_files(original, password=password)
    result = sdk.decrypt(packet, password=password, max_payload_size=65536)
    if {item.name: item.data for item in result.files} != original:
        raise RuntimeError("پرونده‌ها با دادهٔ اولیه یکسان نیستند.")
    print("پیام فارسی و دو پرونده با موفقیت بازیابی شدند.")


if __name__ == "__main__":
    main()
