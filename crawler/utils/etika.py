"""Etika pobiranja: robots.txt i ograničenje učestalosti zahtjeva.

Poštuje se robots.txt (uključujući Crawl-delay ako je veći od našeg
najmanjeg razmaka) i najmanji razmak zahtjeva po hostu (zadano 2 s).
"""
import time
import urllib.request
import urllib.robotparser
from urllib.parse import urlparse

USER_AGENT = "PRAPROD/1.0 (+https://praprod.ffos.hr; istrazivacko pobiranje .hr domene)"


class EtikaPobiranja:
    def __init__(self, min_razmak_s: float = 2.0, user_agent: str = USER_AGENT,
                 robots_loader=None, timeout_s: float = 10.0):
        self.min_razmak_s = min_razmak_s
        self.user_agent = user_agent
        self.timeout_s = timeout_s
        self._robots_loader = robots_loader  # za testove: baza -> tekst robots.txt
        self._robots = {}
        self._razmak = {}   # host -> učinkoviti razmak (max od našeg i Crawl-delay)
        self._zadnji = {}   # host -> monotonic vrijeme zadnjeg zahtjeva

    def _ucitaj_robots(self, baza: str):
        if self._robots_loader is not None:
            tekst = self._robots_loader(baza)
        else:
            zahtjev = urllib.request.Request(
                baza + "/robots.txt", headers={"User-Agent": self.user_agent})
            try:
                with urllib.request.urlopen(zahtjev, timeout=self.timeout_s) as odg:
                    tekst = odg.read(512 * 1024).decode("utf-8", "replace")
            except Exception:
                tekst = None  # nema robots.txt ili nije dostupan: dopušteno
            # i dohvat robots.txt je zahtjev prema hostu
            self._zadnji[urlparse(baza).netloc] = time.monotonic()
        if tekst is None:
            return None
        rp = urllib.robotparser.RobotFileParser()
        rp.parse(tekst.splitlines())
        return rp

    def smije_pobirati(self, url: str) -> bool:
        p = urlparse(url)
        baza = f"{p.scheme}://{p.netloc}"
        if baza not in self._robots:
            rp = self._ucitaj_robots(baza)
            self._robots[baza] = rp
            razmak = self.min_razmak_s
            if rp is not None:
                try:
                    delay = rp.crawl_delay(self.user_agent)
                except Exception:
                    delay = None
                if delay:
                    razmak = max(razmak, float(delay))
            self._razmak[p.netloc] = razmak
        rp = self._robots[baza]
        if rp is None:
            return True
        return rp.can_fetch(self.user_agent, url)

    def cekaj_red(self, url: str) -> None:
        host = urlparse(url).netloc
        razmak = self._razmak.get(host, self.min_razmak_s)
        zadnji = self._zadnji.get(host)
        if zadnji is not None:
            cekanje = razmak - (time.monotonic() - zadnji)
            if cekanje > 0:
                time.sleep(cekanje)
        self._zadnji[host] = time.monotonic()
