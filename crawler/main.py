"""PRAPROD crawler: red poslova i worker.

Primjeri (DATABASE_URL iz okoline, npr. /etc/praprod/praprod.env):
  python main.py --enqueue ffos.hr --val "Pilot ffos.hr razina 2" --razine 2 \
      --kategorija obrazovanje --izvor pilot
  python main.py --worker --max-jobs 1
  python main.py --trajni --poll-seconds 10
  python main.py --crawling-domain-id 3
"""
import argparse
import json
import sys

from config.settings import Settings
from core.engine import _spoji, run_trajan_worker, run_worker, stavi_u_red


def main(argv=None):
    p = argparse.ArgumentParser(description="PRAPROD crawler")
    p.add_argument("--enqueue", metavar="DOMENA", help="stavi domenu u red")
    p.add_argument("--val", default="Pobiranje 2026", help="naziv vala pobiranja")
    p.add_argument("--razine", type=int, default=2, help="dubina pobiranja")
    p.add_argument("--kategorija", default="nepoznata")
    p.add_argument("--izvor", default="rucno")
    p.add_argument("--url", default=None, help="početni URL (zadano https://www.<domena>/)")
    p.add_argument("--prioritet", type=int, default=0)
    p.add_argument("--worker", action="store_true", help="obrađuj red poslova")
    p.add_argument("--trajni", action="store_true",
                   help="trajni worker: ceka poslove aktivnih pobiranja")
    p.add_argument("--poll-seconds", type=float, default=10,
                   help="razmak provjere praznog reda (trajni worker)")
    p.add_argument("--max-jobs", type=int, default=0, help="0 = dok ima posla")
    p.add_argument("--crawling-domain-id", type=int, default=None,
                   help="pobiri točno taj posao")
    p.add_argument("--val-id", type=int, default=None,
                   help="worker uzima poslove samo iz tog vala")
    p.add_argument("--bez-poddomena", action="store_true",
                   help="worker preskace poslove poddomena (cekaju u redu)")
    args = p.parse_args(argv)

    settings = Settings.from_env()
    if args.enqueue:
        with _spoji(settings) as conn:
            crawling_id, cd_id, novi = stavi_u_red(
                conn, args.enqueue, args.val, args.razine, args.kategorija,
                args.izvor, args.url, prioritet=args.prioritet)
        print(json.dumps({"crawling_id": crawling_id,
                          "crawling_domain_id": cd_id, "novi_posao": novi,
                          "domena": args.enqueue, "razine": args.razine}))
        return 0
    if args.trajni:
        try:
            run_trajan_worker(poll_s=args.poll_seconds, settings=settings)
        except KeyboardInterrupt:
            print("[+] Trajni worker zaustavljen.", flush=True)
        return 0
    if args.worker or args.crawling_domain_id:
        rezultati = run_worker(max_jobs=args.max_jobs,
                               crawling_domain_id=args.crawling_domain_id,
                               settings=settings, crawling_id=args.val_id,
                               bez_poddomena=args.bez_poddomena)
        print(json.dumps(rezultati, ensure_ascii=False))
        return 0 if all("greska" not in r for r in rezultati) else 1
    p.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
