"""Mjerenje fizičkog stanja poslužitelja (ffosai) u tablicu server_metric.

Za ekran Poslužitelj u informacijskom sustavu (korak 6): disk po
particijama i direktorijima pobiranja, CPU/RAM, obje GPU, učitani modeli
Ollama/vLLM, aktivni AI zahtjevi, servisi i cron, uptime, mreža.

Pokretanje (cron, npr. svakih 5 min):
  DATABASE_URL=... /opt/praprod/venv/bin/python scripts/mjerenje_servera.py
Okolina: OLLAMA_URL (zadano http://localhost:11434),
VLLM_URL (zadano http://localhost:8000), PRAPROD_DATA_DIR,
PRAPROD_SERVISI (zarezom odvojeni systemd servisi za provjeru).
Sve provjere su tolerantne: što se ne može izmjeriti, bilježi se kao
greška u JSON-u, mjerenje se i dalje sprema. Bez tajni u zapisu.
"""
import json
import os
import shutil
import socket
import subprocess
import time
import urllib.request


def _proc(putanja):
    try:
        with open(putanja, encoding="utf-8", errors="ignore") as f:
            return f.read()
    except OSError:
        return ""


def cpu_percent(uzorak_s=0.5):
    def citaj():
        for linija in _proc("/proc/stat").splitlines():
            if linija.startswith("cpu "):
                dijelovi = [int(x) for x in linija.split()[1:]]
                return sum(dijelovi), dijelovi[3] + dijelovi[4]  # idle+iowait
        return 0, 0
    ukupno1, idle1 = citaj()
    time.sleep(uzorak_s)
    ukupno2, idle2 = citaj()
    razlika = ukupno2 - ukupno1
    if razlika <= 0:
        return None
    return round(100.0 * (1 - (idle2 - idle1) / razlika), 2)


def memorija():
    podaci = {}
    for linija in _proc("/proc/meminfo").splitlines():
        if ":" in linija:
            kljuc, vrijednost = linija.split(":", 1)
            podaci[kljuc.strip()] = int(vrijednost.split()[0]) * 1024
    ram_total = podaci.get("MemTotal")
    ram_used = ram_total - podaci.get("MemAvailable", 0) if ram_total else None
    swap_total = podaci.get("SwapTotal")
    swap_used = swap_total - podaci.get("SwapFree", 0) if swap_total else None
    return ram_total, ram_used, swap_total, swap_used


def disk():
    particije, vidjeni = [], set()
    for linija in _proc("/proc/mounts").splitlines():
        dijelovi = linija.split()
        if len(dijelovi) < 3 or dijelovi[2] in ("proc", "sysfs", "tmpfs",
                                                "devtmpfs", "cgroup2", "overlay"):
            continue
        mount = dijelovi[1]
        if mount in vidjeni or mount.startswith(
                ("/sys", "/proc", "/dev", "/run")):
            continue
        vidjeni.add(mount)
        try:
            u = shutil.disk_usage(mount)
        except OSError:
            continue
        if u.total == 0:
            continue
        particije.append({
            "mount": mount, "total": u.total, "used": u.used, "free": u.free,
            "percent": round(100.0 * u.used / u.total, 2) if u.total else None})
    direktoriji = []
    data_dir = os.environ.get("PRAPROD_DATA_DIR", "/opt/praprod/podaci")
    for putanja in [data_dir, os.path.join(data_dir, "html"),
                    os.path.join(data_dir, "resursi"),
                    "/opt/praprod/repo", "/opt/praprod/snimke",
                    "/opt/praprod/backup"]:
        if not os.path.isdir(putanja):
            continue
        ukupno = datoteka = 0
        for korijen, _, datoteke in os.walk(putanja):
            for ime in datoteke:
                try:
                    ukupno += os.path.getsize(os.path.join(korijen, ime))
                    datoteka += 1
                except OSError:
                    pass
        direktoriji.append({"path": putanja, "bytes": ukupno, "files": datoteka})
    return {"particije": particije, "direktoriji": direktoriji}


def parse_nvidia_smi(tekst):
    gpu = []
    for linija in (tekst or "").strip().splitlines():
        dijelovi = [d.strip() for d in linija.split(",")]
        if len(dijelovi) < 7:
            continue
        def broj(x):
            try:
                return float(x)
            except ValueError:
                return None
        gpu.append({
            "index": int(dijelovi[0]) if dijelovi[0].isdigit() else dijelovi[0],
            "name": dijelovi[1],
            "util_percent": broj(dijelovi[2]),
            "vram_total_mib": broj(dijelovi[3]),
            "vram_used_mib": broj(dijelovi[4]),
            "temp_c": broj(dijelovi[5]),
            "power_w": broj(dijelovi[6]),
        })
    return gpu


def _nvidia_smi(okolina=None):
    return subprocess.run(
        ["nvidia-smi",
         "--query-gpu=index,name,utilization.gpu,memory.total,"
         "memory.used,temperature.gpu,power.draw",
         "--format=csv,noheader,nounits"],
        capture_output=True, text=True, timeout=15, env=okolina)


def _nvml_pricuvni_direktoriji():
    """Direktoriji s NVML bibliotekom usklađenom s učitanim kernel
    modulom (ADR 0069). Nakon ažuriranja drivera bez restarta stroja
    instalirane korisničke biblioteke mogu biti novije od modula i
    nvidia-smi tada pada („Driver/library version mismatch“); pričuva
    izvan sustava (ops/preuzmi-nvml.sh) to premošćuje do restarta."""
    import glob
    zadani = os.environ.get("PRAPROD_NVML_DIR")
    if zadani:
        return [zadani]
    return sorted(glob.glob("/opt/praprod/nvml-*"), reverse=True)


def gpu():
    try:
        izlaz = _nvidia_smi()
        if izlaz.returncode == 0:
            return parse_nvidia_smi(izlaz.stdout)
        # Poruka o neusklađenosti NVML-a ide na stdout, ne stderr.
        greska = (izlaz.stdout + " " + izlaz.stderr).strip()
        for direktorij in _nvml_pricuvni_direktoriji():
            if not os.path.isdir(direktorij):
                continue
            okolina = dict(os.environ)
            okolina["LD_LIBRARY_PATH"] = direktorij + (
                ":" + okolina["LD_LIBRARY_PATH"]
                if okolina.get("LD_LIBRARY_PATH") else "")
            pricuvni = _nvidia_smi(okolina)
            if pricuvni.returncode == 0:
                return parse_nvidia_smi(pricuvni.stdout)
            greska = (pricuvni.stdout + " " + pricuvni.stderr).strip() \
                or greska
        return {"greska": (greska or
                            f"nvidia-smi izlazni kod {izlaz.returncode}"
                            )[:300]}
    except Exception as e:
        return {"greska": str(e)[:300]}


def _json_url(url, timeout=3):
    with urllib.request.urlopen(url, timeout=timeout) as odg:
        return json.loads(odg.read().decode("utf-8", "replace"))


def modeli_i_aktivnost():
    ollama_url = os.environ.get("OLLAMA_URL", "http://localhost:11434")
    vllm_kandidati = [os.environ["VLLM_URL"]] if os.environ.get("VLLM_URL") else ["http://localhost:8000", "http://172.17.0.1:8000"]
    modeli, aktivnost = {}, {}
    try:
        ps = _json_url(ollama_url + "/api/ps")
        ucitani = [{"name": m.get("name"), "size_vram": m.get("size_vram"),
                    "expires_at": m.get("expires_at")}
                   for m in ps.get("models", [])]
        modeli["ollama_ucitani"] = ucitani
        aktivnost["ollama_ucitanih_modela"] = len(ucitani)
    except Exception as e:
        modeli["ollama_greska"] = str(e)[:200]
    try:
        tags = _json_url(ollama_url + "/api/tags")
        modeli["ollama_dostupni"] = [m.get("name") for m in tags.get("models", [])]
    except Exception:
        pass
    vllm_url = None
    for kandidat in vllm_kandidati:
        try:
            vllm = _json_url(kandidat + "/v1/models")
            modeli["vllm"] = [m.get("id") for m in vllm.get("data", [])]
            vllm_url = kandidat
            break
        except Exception as e:
            modeli["vllm_greska"] = str(e)[:200]
    try:
        if not vllm_url:
            raise RuntimeError("vLLM nije dostupan")
        with urllib.request.urlopen(vllm_url + "/metrics", timeout=3) as odg:
            metrike = odg.read().decode("utf-8", "ignore")
        for linija in metrike.splitlines():
            if linija.startswith("vllm:num_requests_running"):
                aktivnost["vllm_zahtjevi_u_tijeku"] = float(linija.split()[-1])
            if linija.startswith("vllm:num_requests_waiting"):
                aktivnost["vllm_zahtjevi_u_redu"] = float(linija.split()[-1])
    except Exception:
        pass
    return modeli, aktivnost


def servisi():
    popis = os.environ.get(
        "PRAPROD_SERVISI",
        "praprod-tvrdnje,praprod-certstream,praprod-ct-sakupljac,"
        "postgresql,ollama").split(",")
    rez = {}
    for ime in [s.strip() for s in popis if s.strip()]:
        try:
            izlaz = subprocess.run(["systemctl", "is-active", ime],
                                   capture_output=True, text=True, timeout=10)
            rez[ime] = izlaz.stdout.strip() or "nepoznato"
        except Exception as e:
            rez[ime] = f"greska: {str(e)[:100]}"
    return rez


def cron_poslovi():
    poslovi = []
    try:
        izlaz = subprocess.run(["crontab", "-l"], capture_output=True,
                               text=True, timeout=10)
        for linija in izlaz.stdout.splitlines():
            linija = linija.strip()
            if linija and not linija.startswith("#"):
                # bez vrijednosti varijabli okoline (mogu biti tajne)
                poslovi.append({"izvor": "crontab",
                                "linija": linija.split("=")[0] + " …"
                                if "=" in linija.split(" ")[0] else linija[:200]})
    except Exception:
        pass
    for mapa in ("/etc/cron.d",):
        try:
            for ime in sorted(os.listdir(mapa)):
                if "praprod" in ime:
                    poslovi.append({"izvor": mapa, "linija": ime})
        except OSError:
            pass
    return poslovi


def mreza():
    sucelja = []
    for linija in _proc("/proc/net/dev").splitlines()[2:]:
        if ":" not in linija:
            continue
        ime, ostalo = linija.split(":", 1)
        brojevi = ostalo.split()
        if len(brojevi) >= 9 and ime.strip() != "lo":
            sucelja.append({"name": ime.strip(),
                            "rx_bytes": int(brojevi[0]),
                            "tx_bytes": int(brojevi[8])})
    return {"sucelja": sucelja, "hostname": socket.gethostname()}


def izmjeri():
    load = [float(x) for x in _proc("/proc/loadavg").split()[:3]] or [None] * 3
    uptime = _proc("/proc/uptime").split()
    ram_total, ram_used, swap_total, swap_used = memorija()
    modeli, aktivnost = modeli_i_aktivnost()
    return {
        "hostname": socket.gethostname(),
        "uptime_s": int(float(uptime[0])) if uptime else None,
        "cpu_percent": cpu_percent(),
        "load1": load[0], "load5": load[1], "load15": load[2],
        "ram_total_bytes": ram_total, "ram_used_bytes": ram_used,
        "swap_total_bytes": swap_total, "swap_used_bytes": swap_used,
        "disk": disk(), "gpu": gpu(), "models": modeli,
        "ai_activity": aktivnost, "services": servisi(),
        "cron": cron_poslovi(), "network": mreza(),
    }


def main():
    mjerenje = izmjeri()
    url = os.environ.get("DATABASE_URL")
    if url:
        import psycopg
        import sys
        # cron pokreće skriptu iz korijena repozitorija, ali sys.path[0]
        # je scripts/; API sloj je u korijenu (isti upis kao gumb u UI-ju)
        korijen = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if korijen not in sys.path:
            sys.path.insert(0, korijen)
        from api.upravljanje import spremi_mjerenje_servera
        with psycopg.connect(url) as conn:
            spremljeno = spremi_mjerenje_servera(conn, mjerenje, actor="cron")
        mjerenje["id"] = spremljeno["id"]
        mjerenje["measured_at"] = str(spremljeno["measured_at"])
    print(json.dumps(mjerenje, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
