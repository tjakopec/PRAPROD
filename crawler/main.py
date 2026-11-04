import sys
from core.engine import run_page_crawler

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Upotreba: python main.py <crawling_domain_id>")
        sys.exit(1)
        
    try:
        domain_id = int(sys.argv[1])
        run_page_crawler(domain_id)
    except ValueError:
        print("Greška: crawling_domain_id mora biti cijeli broj.")
        sys.exit(1)