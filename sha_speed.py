import hashlib
import time

data = b'hello world!' * 1000000  # 12 MB of data

start_time = time.time()
hashlib.md5(data).hexdigest()
end_time = time.time()

print(f'SHA3-512 hash time: {end_time - start_time} seconds')
