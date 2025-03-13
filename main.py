# main.py
import os
import resource
import core2

def setup_resource_limits():
    """تنظیم محدودیت منابع برای جلوگیری از سربار سیستم"""
    resource.setrlimit(
        resource.RLIMIT_AS, 
        (512 * 1024 * 1024, 512 * 1024 * 1024)  # محدودیت حافظه 512MB
    )
    resource.setrlimit(
        resource.RLIMIT_CPU, 
        (60, 60)  # محدودیت زمان CPU به 60 ثانیه
    )

def manage_keys():
    """مدیریت تولید و بارگذاری کلیدها"""
    key_dir = "keys"
    os.makedirs(key_dir, exist_ok=True)
    
    priv_path = os.path.join(key_dir, "private.pem")
    pub_path = os.path.join(key_dir, "public.pem")

    if not all([os.path.exists(priv_path), os.path.exists(pub_path)]):
        print("🔄 تولید کلیدهای جدید...")
        priv, pub = P_RSA.generate_keys()
        P_RSA.save_key(priv, priv_path, True)
        P_RSA.save_key(pub, pub_path, False)
        print("✅ کلیدها با موفقیت تولید و ذخیره شدند!")

    try:
        with open(priv_path, "r") as f:
            priv_key = P_RSA.load_private_key(f.read())
        
        with open(pub_path, "r") as f:
            pub_key = P_RSA.load_public_key(f.read())
        
        print("\n🔑 کلیدها با موفقیت بارگذاری شدند!")
        return priv_key, pub_key
    
    except Exception as e:
        print(f"\n❌ خطا در بارگذاری کلیدها: {str(e)}")
        exit(1)

def main():
    setup_resource_limits()
    
    # مدیریت کلیدها
    private_key, public_key = manage_keys()
    
    # پیام نمونه برای تست
    test_messages = [
        "این یک پیام محرمانه است!",
        "1234567890",
        "!@#$%^&*()_+",
        "متن فارسی با کاراکترهای ویژه: ء-ی"
    ]
    
    p_encryption = P_ENCRYPTION()
    
    for idx, msg in enumerate(test_messages, 1):
        print(f"\n🔒 تست رمزنگاری #{idx}")
        print(f"📝 پیام اصلی: {msg}")
        
        try:
            # رمزنگاری
            encrypted = p_encryption.encrypt(msg, public_key)
            print(f"🔐 داده رمز شده (نیمه اول): {encrypted[:50]}...")
            
            # رمزگشایی
            decrypted = p_encryption.decrypt(encrypted, private_key)
            print(f"🔓 پیام رمزگشایی شده: {decrypted}")
            
            # اعتبارسنجی
            if decrypted == msg:
                print("✅ تطابق پیام تایید شد!")
            else:
                print("❌ خطا: پیام رمزگشایی شده تطابق ندارد!")
                
        except Exception as e:
            print(f"🔥 خطای بحرانی: {str(e)}")
            continue

if __name__ == "__main__":
    main()