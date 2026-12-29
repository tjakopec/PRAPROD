"""Etika pobiranja: robots.txt i ograničenje učestalosti zahtjeva."""
import time
import urllib.robotparser
from urllib.parse import urlparse

USER_AGENT = "PRAPROD/1.0 (+https://praprod.ffos.hr; istrazivacko pobiranje .hr domene)"

class EtikaPobiranja:
    def __init__(self, min_razmak_s: float = 2.0, user_agent: str = USER_AGENT):
        self.min_razmak_s = min_razmak_s
        self.user_agent = user_agent
        self._robots: dict[str, urllib.robotparser.RobotFileParser] = {}
        self._zadnji: dict[str, float] = {}

    def smije_pobirati(self, url: str) -> bool:
        p = urlparse(url)
        baza = f"{p.scheme}://{p.netloc}"
        if baza not in self._robots:
            rp = urllib.robotparser.RobotFileParser()
            rp.set_url(baza + "/robots.txt")
            try:
                rp.read()
            except Exception:
                rp = None
            self._robots[baza] = rp
        rp = self._robots[baza]
        if rp is None:
            return True
        return rp.can_fetch(self.user_agent, url)

    def cekaj_red(self, url: str) -> None:
        host = urlparse(url).netloc
        sada = time.monotonic()
        zadnji = self._zadnji.get(host)
        if zadnji is not None:
            cekanje = self.min_razmak_s - (sada - zadnji)
            if cekanje > 0:
                time.sleep(cekanje)
        self._zadnji[host] = time.monotonic()
