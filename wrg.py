import os
import time
import hashlib
import base58
import numpy as np
import matplotlib.pyplot as plt
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import rsa, padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.backends import default_backend

class CryptoBenchmark:
    def __init__(self, test_cases=None, num_runs=5):
        self.test_cases = test_cases or [
            ('Small (1KB)', lambda: os.urandom(1024)),
            ('Medium (1MB)', lambda: os.urandom(1024*1024)),
            ('Large (10MB)', lambda: os.urandom(10*1024*1024))
        ]
        self.num_runs = min(num_runs, 5)
        self.results = {case[0]: {'enc': [], 'dec': []} for case in self.test_cases}
        
    def _benchmark(self, data_gen):
        priv_key = rsa.generate_private_key(
            public_exponent=65537,
            key_size=1024,
            backend=default_backend()
        )
        pub_key = priv_key.public_key()
        aes_key = os.urandom(16)
        cipher = AESGCM(aes_key)
        nonce = os.urandom(12)
        
        data = data_gen()
        
        # Encryption
        enc_start = time.perf_counter()
        encrypted = cipher.encrypt(nonce, data, None)
        enc_time = time.perf_counter() - enc_start
        
        # Decryption
        dec_start = time.perf_counter()
        decrypted = cipher.decrypt(nonce, encrypted, None)
        dec_time = time.perf_counter() - dec_start
        
        if decrypted != data:
            raise ValueError("Decryption failed")
            
        return enc_time, dec_time
    
    def _clean_memory(self):
        import gc
        gc.collect()
        time.sleep(0.5)
    
    def run_benchmarks(self):
        for case_name, data_gen in self.test_cases:
            print(f"Running benchmarks for {case_name}...")
            for _ in range(self.num_runs):
                try:
                    enc_time, dec_time = self._benchmark(data_gen)
                    self.results[case_name]['enc'].append(enc_time)
                    self.results[case_name]['dec'].append(dec_time)
                    self._clean_memory()
                except Exception as e:
                    print(f"Error in {case_name}: {str(e)}")
                    continue
    
    def _calculate_stats(self, data):
        if not data:
            return {}
            
        arr = np.array(data)
        q1, q3 = np.percentile(arr, [25, 75])
        iqr = q3 - q1
        lower_bound = q1 - (1.5 * iqr)
        upper_bound = q3 + (1.5 * iqr)
        
        clean_data = arr[(arr >= lower_bound) & (arr <= upper_bound)]
        
        return {
            'min': np.min(arr),
            'max': np.max(arr),
            'mean': np.mean(arr),
            'median': np.median(arr),
            'q1': q1,
            'q3': q3,
            'outliers': len(arr) - len(clean_data),
            'clean_mean': np.mean(clean_data) if len(clean_data) > 0 else 0
        }
    
    def generate_report(self):
        plt.figure(figsize=(15, 10))
        
        # Time Comparison Plot
        plt.subplot(2, 2, 1)
        positions = np.arange(len(self.test_cases))
        enc_means = [self._calculate_stats(self.results[case[0]]['enc'])['clean_mean'] 
                   for case in self.test_cases]
        dec_means = [self._calculate_stats(self.results[case[0]]['dec'])['clean_mean'] 
                   for case in self.test_cases]
        
        plt.bar(positions - 0.2, enc_means, 0.4, label='Encryption')
        plt.bar(positions + 0.2, dec_means, 0.4, label='Decryption')
        plt.xticks(positions, [case[0] for case in self.test_cases])
        plt.ylabel('Time (seconds)')
        plt.title('Encryption/Decryption Time Comparison')
        plt.legend()
        
        # Boxplot
        plt.subplot(2, 2, 2)
        data = [self.results[case[0]]['enc'] + self.results[case[0]]['dec']
               for case in self.test_cases]
        plt.boxplot(data, labels=[f"{case[0]}\nEnc/Dec" for case in self.test_cases])
        plt.ylabel('Time (seconds)')
        plt.title('Performance Distribution')
        
        # Statistical Table
        plt.subplot(2, 1, 2)
        cell_text = []
        for case in self.test_cases:
            enc_stats = self._calculate_stats(self.results[case[0]]['enc'])
            dec_stats = self._calculate_stats(self.results[case[0]]['dec'])
            
            cell_text.append([
                f"{enc_stats['clean_mean']:.4f}",
                f"{enc_stats['median']:.4f}",
                f"{enc_stats['min']:.4f}",
                f"{enc_stats['max']:.4f}",
                f"{enc_stats['outliers']}"
            ])
            cell_text.append([
                f"{dec_stats['clean_mean']:.4f}",
                f"{dec_stats['median']:.4f}",
                f"{dec_stats['min']:.4f}",
                f"{dec_stats['max']:.4f}",
                f"{dec_stats['outliers']}"
            ])
        
        plt.table(
            cellText=cell_text,
            rowLabels=[f"{case[0]}\n{'Enc' if i%2==0 else 'Dec'}" 
                      for case in self.test_cases for i in range(2)],
            colLabels=['Mean (clean)', 'Median', 'Min', 'Max', 'Outliers'],
            loc='center'
        )
        plt.axis('off')
        plt.title('Detailed Statistics')
        
        plt.tight_layout()
        plt.show()

if __name__ == "__main__":
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (2*1024*1024*1024, 2*1024*1024*1024))  # 2GB memory limit
    resource.setrlimit(resource.RLIMIT_CPU, (180, 180))  # 3 minutes timeout
    
    benchmark = CryptoBenchmark(num_runs=10)
    benchmark.run_benchmarks()
    benchmark.generate_report()